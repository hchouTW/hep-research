#!/bin/bash
# The user's own steps for the held-out suites, typed in a terminal of the login node. Passphrases are asked by gpg, and are never written,
# passed as an argument or cached. SUITE: er2 or g4.
#   custody.sh build SUITE        starts the build in the background; the same command again goes on after a stop
#   custody.sh progress SUITE     its last lines
#   custody.sh finish SUITE       after the sheets are answered: final build, commitments
#   custody.sh encrypt SUITE      two archives, each with a passphrase of its own; each is read back, then the plaintext is deleted
#   custody.sh open SUITE public|private      decrypts one part: public before the reviews, private after their digests are committed
#   custody.sh discard g4         after a confirmed mistake in a correct instance
set -euo pipefail
INFRA=$(cd "$(dirname "$0")" && pwd -P); WR=${WR:-$HOME/.local/state/hep-research/review-precision}; source "$WR/env.sh"; umask 077
case ${2:-} in er2) NAME=manuscript-review-2 ;; g4) NAME=statistics-multi-step-g4 ;; *) sed -n 2,10p "$0"; exit 2 ;; esac
ROOT=$WR/author; WORK=$WR/author-work; SEALED=$WR/sealed/$NAME; LOG=$WORK/$2-console.txt
CFG=${CFG:-$INFRA/../manuscript-review-2/build.json}
GPG=(gpg --pinentry-mode loopback --no-symkey-cache)
driver() { "$PY" -B "$INFRA/author_build.py" "$@" --config "$CFG" --root "$ROOT" --work "$WORK" --wr "$WR"; }
mkdir -p "$ROOT" "$WORK"; chmod 700 "$ROOT" "$WORK"
case $1 in
build)
  if [ -f "$WORK/$2.pid" ]; then
    read -r on pid < "$WORK/$2.pid"
    [ "$on" = "$(hostname)" ] || { echo "the build was started on $on and has not ended there: use this command on $on"; exit 2; }
    if kill -0 "$pid" 2>/dev/null; then echo "the build is still running"; exit 0; fi
  fi
  nohup bash -c '"$@"; rm -f -- "$0"' "$WORK/$2.pid" "$PY" -B "$INFRA/author_build.py" "$2-draft" --config "$CFG" --root "$ROOT" --work "$WORK" --wr "$WR" >> "$LOG" 2>&1 < /dev/null &
  echo "$(hostname) $!" > "$WORK/$2.pid"; echo "started; see: custody.sh progress $2" ;;
progress) tail -n 6 "$LOG" ;;
finish) driver "$2-final" | tee -a "$LOG" ;;
discard) driver "$2-final" --discard ;;
encrypt)
  [ -d "$SEALED/to-commit" ] || { echo "finish the build first"; exit 2; }
  for part in public private; do
    f=$SEALED/$part.tar.gpg; n=$(find "$ROOT/$NAME/$part" -type f | wc -l)
    if [ ! -f "$f" ]; then
      echo "== New passphrase for the $part part (keep it off this computer; use another one for the other part)"
      tar -C "$ROOT/$NAME" -cf - "$part" | "${GPG[@]}" --symmetric --cipher-algo AES256 -o "$f.new"; mv "$f.new" "$f"
    fi
    echo "== The same passphrase again, to check the $part archive"
    m=$("${GPG[@]}" -d "$f" 2>/dev/null | tar -tvf - | grep -c '^-' || true)
    [ "$m" = "$n" ] || { echo "$part archive holds $m of $n files: nothing deleted. Remove $f and try again."; exit 1; }
    echo "$part archive ok ($n files)"
  done
  read -r -p "Both archives can be read. Type DELETE to remove the unencrypted copies: " x
  [ "$x" = DELETE ] || { echo "nothing deleted"; exit 3; }
  rm -rf -- "$ROOT/$NAME" "$WORK/$2" "$LOG" "$WORK/$2.pid"; echo "done: $NAME is sealed" ;;
open)
  case ${3:-} in public|private) ;; *) echo "public or private?"; exit 2 ;; esac
  [ ! -e "$SEALED/$3" ] || { echo "$3 is open already"; exit 0; }
  t=$(mktemp -d "$SEALED/.open-XXXX"); trap 'rm -rf -- "$t"' EXIT
  "${GPG[@]}" -d "$SEALED/$3.tar.gpg" | tar -C "$t" -xf -
  mv "$t/$3" "$SEALED/$3"; echo "$3 part of $NAME is open" ;;
*) sed -n 2,10p "$0"; exit 2 ;;
esac
