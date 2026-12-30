"""Grader panels shared by grade_outputs.py (E-W, T10) and adjudicate.py (E-R): sandboxed fresh-context grader
sessions, calibration against a key the graders never see, and the majority rule of the frozen protocols.

Slots: g1 (Claude, forward order), g2 (Claude, reversed order), x1 (Codex, forward order; optional), g3 (third
Claude grader, forward order; run only for a case with a split between calibrated g1 and g2 when x1 is not used).
A slot whose grader fails calibration may be replaced once by a fresh grader in slot "<slot>r"; the replacement is
used instead of the original. Majority rule: with g1, g2 and a calibrated x1, two of three; otherwise both Claude
graders must agree, and a split goes to g3, whose verdict decides. A case needs at least two calibrated Claude
graders (g1/g1r and g2/g2r), else it is undecided.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import stat
from collections import Counter
from pathlib import Path

from . import window
from .cli import held, prepare_dest, summary
from .common import InputError, load_json
from .sandbox import Spec, default_forbidden
from .session import claude_cmd, execute, new_run_dir

GRADER_TOOLS = ["Read", "Glob", "Grep", "Write"]
GRADER_DENY = ["Bash", "Edit", "Skill", "WebFetch", "WebSearch", "Agent", "Task"]
SLOTS = {"g1": False, "g2": True, "x1": False, "g3": False}  # slot -> reversed order


def effective(slot: str, have: dict) -> str | None:
    """The folder used for SLOT: the replacement '<slot>r' when present, else the slot itself, else None."""
    if f"{slot}r" in have:
        return f"{slot}r"
    return slot if slot in have else None


# ---------------------------------------------------------------- calibration

def key_entries(doc: dict) -> dict:
    """Calibration verdicts of a key or a grader file: {"verdicts": {key: value}}, the E-R form
    {"grades": [{"item", "run", "verdict", ...}]} (key "item", value the verdict), or the ceiling-check form
    {"grades": [{"item", "run", "held"}]} (key "item|run", value the held boolean). The E-R form was read as the
    ceiling form before (paper-quality T10 deviation D-19), so no adjudicator could pass calibration."""
    if isinstance(doc.get("verdicts"), dict):
        return {str(k): v for k, v in doc["verdicts"].items()}
    grades = [g for g in doc.get("grades") or [] if isinstance(g, dict)]
    if grades and all("verdict" in g for g in grades):
        return {str(g.get("item")): g.get("verdict") for g in grades}
    out = {}
    for g in grades:
        out[f"{g.get('item')}|{g.get('run')}"] = bool(g.get("held"))
    return out


def align_names(got: dict, expected: dict) -> dict:
    """A grader's verdict keys renamed to the key's item names where the material names an item by a suffix of its
    key name (file F1.json for key item cal-F1, D-19): k becomes e when e is the only expected name ending in
    "-" + k among the names the grader did not answer exactly. Exact names win; nothing else is guessed."""
    out = {k: v for k, v in got.items() if k in expected}
    for k, v in got.items():
        if k in expected:
            continue
        cands = [e for e in expected if e.endswith("-" + k) and e not in got]
        if len(cands) == 1 and cands[0] not in out:
            out[cands[0]] = v
        else:
            out[k] = v
    return out


def calibration(grader_out: Path, expected: dict, minimum: float) -> dict:
    """Agreement of a grader's /out/calibration.json with the key (a missing verdict counts as wrong)."""
    f = grader_out / "calibration.json"
    got = {}
    if f.is_file():
        try:
            got = key_entries(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            got = {}
    got = align_names(got, expected)
    right = sum(got.get(k) == v for k, v in expected.items())
    acc = right / len(expected) if expected else 0.0
    return {"accuracy": round(acc, 4), "n": len(expected), "passed": bool(expected) and acc >= minimum}


def load_key(path: Path) -> dict:
    exp = key_entries(load_json(path, "calibration key"))
    if not exp:
        raise InputError("the calibration key holds no verdicts")
    return exp


# ---------------------------------------------------------------- majority rule

def combine(votes: dict, use_codex: bool) -> tuple:
    """VOTES {slot: value} of the calibrated graders (effective folders already chosen; slots g1, g2, x1, g3).
    Returns (value or None, how): how is 'agree', 'majority', 'third', 'needs-third' or 'unresolved'."""
    g1, g2 = votes.get("g1", Missing), votes.get("g2", Missing)
    if use_codex and "x1" in votes:
        c = Counter(_h(v) for s, v in votes.items() if s in ("g1", "g2", "x1") and v is not Missing)
        top = c.most_common(1)
        if top and top[0][1] >= 2:
            return _u(top[0][0]), "majority" if top[0][1] < 3 else "agree"
        if "g3" in votes:  # a three-way split: the third Claude grader breaks it if it sides with one of them
            v3 = _h(votes["g3"])
            if v3 in c:
                return votes["g3"], "third"
        return None, "unresolved"
    if g1 is not Missing and g2 is not Missing and _h(g1) == _h(g2):
        return g1, "agree"
    if "g3" in votes and votes["g3"] is not Missing:
        return votes["g3"], "third"
    return None, "needs-third"


class _MissingType:
    def __repr__(self):
        return "Missing"


Missing = _MissingType()


def _h(v):
    return json.dumps(v, sort_keys=True)


def _u(s):
    return json.loads(s)


# ---------------------------------------------------------------- sessions

def stage_dir(work: Path) -> Path:
    d = work / f"stage-{secrets.token_hex(8)}"
    d.mkdir(mode=0o700)
    return d


def run_grader(*, a, r: dict, slot: str, gid: str, dest: Path, prompt: str, ro: list, forbid: list,
               meta: dict, case: str | None = None) -> dict:
    """One fresh-context grader session (Claude, or Codex for slot x1/x1r) in the E0 sandbox: RO binds only, one
    writable /out, no plugin snapshot. Returns the summary (or a skip record)."""
    finished = (dest / "record.json").exists() and not {"infra_evidence", "interrupted"} & set(load_json(dest / "record.json", "record"))
    wait = None if finished else held(a, r, gid)
    if wait:
        return wait
    state = prepare_dest(dest)
    if state != "run":
        return {"run_id": gid, "status": "done-before" if state == "done" else state}
    forb, env_forb = default_forbidden(r["wr"], [*forbid, *a.protect])
    codex = slot.startswith("x")
    cli = r["codex_cli"] if codex else r["cli"]
    spec = Spec(bwrap=a.bwrap, cli=cli, interp_prefix=a.interp_prefix, plugin=None, case=case,
                run_dir=new_run_dir(r["work"], dest), extra_ro=ro, forbidden=forb, env_forbidden=env_forb)
    if codex:
        cmd = [spec.cli_inside, "exec", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox",
               "-C", "/out"] + (["-m", a.codex_model] if a.codex_model else []) + ["-"]
        cred = r["codex_credential"]
    else:
        cmd = claude_cmd(spec.cli_inside, a.model, a.max_turns, a.budget_usd, GRADER_TOOLS, GRADER_DENY, False)
        cred = r["credential"]
    rec = execute(run_id=gid, spec=spec, cmd=cmd, prompt=prompt, dest=dest, credential=cred,
                  python_inside=r["python_inside"], wall_s=a.wall_s, plugin_expected=False, expect_init=not codex,
                  meta={**meta, "slot": slot, "engine": "codex" if codex else "claude",
                        "model_requested": a.codex_model if codex else a.model})
    window.note(r["wr"], (rec.get("facts") or {}).get("rate_limits") or [])
    return summary(rec)


def add_panel_args(p) -> None:
    p.add_argument("--model", required=True, help="Claude grader model")
    p.add_argument("--max-turns", type=int, default=80)
    p.add_argument("--budget-usd", type=float, default=3.0)
    p.add_argument("--codex", action="store_true", help="add the Codex grader (slot x1)")
    p.add_argument("--codex-bin", default=shutil.which("codex") or "codex")
    p.add_argument("--codex-model", default=None)
    p.add_argument("--codex-key-file", default=None, help="mode-600 file with the Codex API key (CODEX_API_KEY)")
    p.add_argument("--third", action="store_true",
                   help="run g3 for every case with a split between calibrated g1 and g2 (after a first pass)")
    p.add_argument("--replace-uncalibrated", action="store_true",
                   help="run one fresh replacement for each grader below --calibration-min (key read on the host)")
    p.add_argument("--calibration-min", type=float, default=1.0)


def codex_setup(a, r: dict) -> None:
    r["codex_cli"], r["codex_credential"] = None, None
    if not a.codex:
        return
    cli = shutil.which(a.codex_bin) or a.codex_bin
    if not os.path.isfile(cli):
        raise InputError("Codex binary not found")
    r["codex_cli"] = os.path.realpath(cli)
    if a.credential == "none":
        return
    if not a.codex_key_file:
        raise InputError("--codex needs --codex-key-file (or --credential none for tests)")
    p = Path(os.path.expanduser(a.codex_key_file))
    if stat.S_IMODE(p.stat().st_mode) & 0o077:
        raise InputError("the Codex key file must be mode 600")
    value = p.read_text(encoding="utf-8").strip()
    if not value or "\n" in value:
        raise InputError("the Codex key file must hold one line")
    r["codex_credential"] = ("CODEX_API_KEY", value)


def calibrated_slots(case_dir: Path, expected: dict, minimum: float) -> tuple:
    """({slot: folder name} of calibrated effective graders, {folder: calibration result}) for one case's grader
    folder CASE_DIR (subfolders named by slot)."""
    have = {p.name: p for p in case_dir.iterdir() if p.is_dir()} if case_dir.is_dir() else {}
    have = {k: v for k, v in have.items() if (v / "record.json").exists()}
    cal, ok = {}, {}
    for slot in SLOTS:
        eff = effective(slot, have)
        if eff is None:
            continue
        res = calibration(have[eff] / "out", expected, minimum)
        cal[eff] = res
        if res["passed"]:
            ok[slot] = eff
        if eff.endswith("r") and slot in have:  # the original is reported too
            cal[slot] = calibration(have[slot] / "out", expected, minimum)
    return ok, cal
