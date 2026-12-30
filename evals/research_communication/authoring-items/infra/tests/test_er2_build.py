"""EV4: judged types, pairs, the only-difference check, Chinese Markdown, the draw and the audit sheets. No network, no model."""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INFRA))

import er2_build as E  # noqa: E402
import mc_judged as J  # noqa: E402
import mutate as M  # noqa: E402
from tests.fixtures import Tmp, write  # noqa: E402

TEX = r"""\documentclass{article}
\begin{document}
\begin{abstract}
We measure a cross section of 48.3 pb for resonance production at the collider.
\end{abstract}
\section{Results}
The measured cross section for resonance production is 48.3 pb at the collider. We assume isotropic emission of the photons in every bin.
The spectrum rises to a maximum near 271 GeV, as shown in Fig.~\ref{fig:a}.
We validated the unfolding by varying the regularisation strength in small steps of the parameter.
The yields are corrected for the trigger inefficiency measured in data with electrons. The isotropic acceptance is then applied.
The earlier experiment~\cite{a} measured the resonance production rate at 13 TeV, and our result agrees with it.
\begin{figure}\includegraphics{spec.pdf}\caption{Spectrum}\label{fig:a}\end{figure}
\begin{table}\caption{Corrected yields}\begin{tabular}{lc} A & 1 \\ \end{tabular}\end{table}
\section{Conclusions}
The cross section for resonance production is 48.3 pb at the collider.
\begin{thebibliography}{9}
\bibitem{a} A. Author, arXiv:2001.00001
\end{thebibliography}
\end{document}
"""
ZH = """# 稀有衰變的搜尋

## 摘要

我們以 13 TeV 對撞資料搜尋稀有衰變，測得的分支比上限在 95% 信賴水準下為 4.7 nb，局部顯著性為 2.1 個標準差。

## 結果

稀有衰變的分支比上限在 95% 信賴水準下為 4.7 nb。資料中最大超出的局部顯著性為 2.1 個標準差。

系統不確定度來源（%）：

| 來源 | 大小 |
|---|---|
| 亮度 | 1.7 |
| 能量刻度 | 4.0 |
| 觸發 | 0.5 |
| 背景 | 2.2 |
| 總計 | 4.9 |

## 結論

稀有衰變的分支比上限為 4.7 nb。

## 參考文獻

1. 甲
"""


class Base(Tmp):
    def paper(self, name="p1", tex=TEX, main="main.tex", words=3000, primary="hep-ex"):
        d = self.tmp / "papers" / name
        write(d / "src" / main, tex)
        write(d / "meta.json", json.dumps({"id": name, "version": "v1", "license": "by", "primary": primary, "words": words, "main": main}))
        return M.source_of(d / "src", main)

    def cfg(self, **kw):
        return str(write(self.tmp / "cfg.json", json.dumps(kw)))


class Judged(Base):
    def test_each_rule_finds_its_place(self):
        recs = [{"key": "a", "title": "Resonance production rate measured", "abstract": "The earlier experiment measured resonance production"},
                {"key": "b", "title": "Lattice gluon spin", "abstract": "nucleon structure"}]
        c = J.candidates_j(self.paper(), recs)
        self.assertEqual({x["type"] for x in c}, set(J.NATURE))
        self.assertTrue(all(x["mc"] == "MC-J" and x["check"] for x in c))
        self.assertEqual(next(x["new"] for x in c if x["type"] == "citation-swapped"), "b")

    def test_a_number_given_elsewhere_is_not_figure_only(self):
        s = self.paper(tex=TEX.replace("We assume isotropic", "The peak is at 271 GeV. We assume isotropic"))
        self.assertNotIn("figure-only", {x["type"] for x in J.candidates_j(s)})

    def test_echo_pair_leaves_only_the_body(self):
        s = self.paper()
        (p, q), = J.pairs(s, M.candidates(s))
        self.assertEqual((p["where"], q["where"], p["new"]), ("abstract", "conclusions", q["new"]))
        _, (d,) = M.apply(s, [p, q], "r1")  # one wrong number in two places is one defect
        self.assertEqual(([x["section"] for x in d["locations"] if x["role"] == "root"], d["picks"]), (["abstract", "conclusions"], [0, 1]))


class Difference(Base):
    def test_extra_changes_are_seen(self):
        s = self.paper()
        x = M.candidates(s)[:1]
        files, _ = M.apply(s, x, "r1")
        self.assertEqual(M.only_difference(s, x, files.get), "")
        for t in (files["main.tex"].replace("isotropic", "Isotropic", 1), files["main.tex"] + " ", s.files["main.tex"]):
            self.assertTrue(M.only_difference(s, x, {"main.tex": t}.get))


class Chinese(Base):
    def test_types_and_one_difference(self):
        s = self.paper(tex=ZH, main="manuscript.md")
        c = M.all_candidates(s)
        self.assertEqual({x["type"] for x in c}, {"number-changed", "cl-changed", "local-as-global", "systematic-removed"})
        for x in c:
            files, d = M.apply(s, [dict(x)], "r1")
            self.assertEqual(M.only_difference(s, [x], files.get), "", x)
            self.assertTrue(d[0]["evidence"])
        a = argparse.Namespace(no_figures=True, literature=False)
        e = {"id": "r1", "paper": "p1", "kind": "defect", "pick": [{k: c[0][k] for k in ("type", "file", "start", "end")}]}
        self.assertEqual(M.build_one(e, self.tmp / "papers", self.tmp / "out", 1, {}, a)["status"], "ok")
        self.assertIn("稿件", json.loads((self.tmp / "out/public/r1/case.json").read_text())["prompt"])


class Draw(Base):
    def proposals(self, n=12):
        out = []
        for i in range(n):
            for t, mc, pair in (("number-changed", "MC-C", False), ("cl-changed", "MC-C", False), ("figure-only", "MC-J", False), ("number-changed", "MC-C", True)):
                at = 1000 * len(out)
                out.append({"id": f"m{len(out)}", "paper": f"p{i}", "mc": mc, "pair": pair, "types": [t] * (1 + pair), "accepted": i % 3 != 0,
                            "edits": [{"type": t, "file": "m", "start": at + 300 * k, "end": at + 300 * k + 2} for k in range(1 + pair)]})
        return out

    def test_roles_are_disjoint_counts_met_and_only_vetted_places_used(self):
        metas = {f"p{i}": {"primary": ("hep-ex", "hep-ph")[i % 2], "words": 5000 if i % 4 == 0 else 2500} for i in range(40)}
        cfg = {**E.CONFIG, "defect": 9, "control": 10}
        inst, short, uses, spare = E.draw(self.proposals(15), metas, cfg, 7, lambda p: {"what": "w"})
        self.assertEqual((inst, short), E.draw(self.proposals(15), metas, cfg, 7, lambda p: {"what": "w"})[:2])
        self.assertEqual(len({e["paper"] for e in inst}), len(inst))
        kinds = [e["kind"] for e in inst]
        self.assertEqual((kinds.count("defect"), kinds.count("control"), kinds.count("missing")), (9, 10, 2))
        self.assertTrue(all(int(e["paper"][1:]) % 3 for e in inst if e["kind"] == "defect"))
        self.assertGreaterEqual(sum(metas[e["paper"]]["words"] > 4000 for e in inst), 4)
        self.assertGreaterEqual(min(uses["number-changed"], uses["figure-only"]), 2)
        self.assertTrue([x for x in short if x.startswith("type sidedness: 0")])  # what the pool lacks is said
        self.assertEqual([x for x in short if not x.startswith("type")], ["defect_reserve: 1 of 3"])  # 10 papers have an accepted place, 9 are used
        self.assertFalse({e["paper"] for e in spare} & {e["paper"] for e in inst})
        spare = E.draw(self.proposals(30), metas, cfg, 7, lambda p: {"what": "w"})[3]
        self.assertEqual([(e["kind"], sorted(x["type"] for x in e["pick"])) for e in spare], [("defect", ["cl-changed", "number-changed"])] * 3)

    def test_reserve_and_papers_with_a_natural_correction(self):
        for i in range(30):
            self.paper(f"p{i}")
        write(self.tmp / "sp2/p7/draft.json", json.dumps({"paper": "p7"}))
        write(self.tmp / "V.json", json.dumps({"proposals": self.proposals(12)}))
        self.run_cli("er2_build.py", "draw", "--vetted", self.tmp / "V.json", "--papers", self.tmp / "papers", "--config", self.cfg(missing=0), "--seed", 3, "--out", self.tmp / "B.json", "--sp2", self.tmp / "sp2")
        b = json.loads((self.tmp / "B.json").read_text())
        names = [e["paper"] for e in b["instances"] + b["reserve"]]
        self.assertEqual((len(b["reserve"]), len(set(names))), (6, len(names)))
        self.assertNotIn("p7", names)

    def test_a_small_pool_is_reported_not_filled(self):
        metas = {f"p{i}": {"primary": "hep-ex", "words": 2500} for i in range(5)}
        _, short, _, _ = E.draw(self.proposals(5), metas, E.CONFIG, 7, None)
        self.assertTrue({"defect", "control", "missing", "long papers"} <= {x.split(":")[0] for x in short})


class Vet(Base):
    def test_only_a_supported_defect_verdict_is_accepted(self):
        self.paper()
        props = [{"id": f"m{k}", "paper": "p1", "pair": False, "types": ["number-changed"]} for k in range(4)]
        write(self.tmp / "P.json", json.dumps({"proposals": props}))
        v = {"file": "paper/main.tex", "line": 7, "quote": "resonance production is 48.3 pb"}
        write(self.tmp / "runs/p1/out/verdicts.json", json.dumps({"verdicts": [{"item": "m0", "verdict": "defect", **v}, {"item": "m1", "verdict": "defect", **v, "quote": "not in the paper at all"},
                                                                              {"item": "m2", "verdict": "not-a-defect", **v}]}))
        code, doc, _ = self.run_cli("er2_build.py", "merge-vet", "--proposals", self.tmp / "P.json", "--papers", self.tmp / "papers", "--runs", self.tmp / "runs", "--out", self.tmp / "V.json")
        self.assertEqual([p["accepted"] for p in json.loads((self.tmp / "V.json").read_text())["proposals"]], [True, False, False, False])


class Audit(Base):
    def build(self):
        s = self.paper()
        c = M.all_candidates(s)
        pick = [next(x for x in c if x["type"] == t) for t in ("number-changed", "assumption-deleted")]
        plan = {"seed": 1, "instances": [{"id": "r1", "paper": "p1", "kind": "defect", "pair": False, "pick": [{k: x[k] for k in ("type", "file", "start", "end")} for x in pick]},
                                         {"id": "r2", "paper": "p1", "kind": "control"}]}
        write(self.tmp / "B.json", json.dumps(plan))
        code, _, p = self.run_cli("mutate.py", "build", "--papers", self.tmp / "papers", "--plan", self.tmp / "B.json", "--out", self.tmp / "ev", "--no-figures")
        self.assertEqual(code, 0, p.stdout + p.stderr)
        sp2 = self.tmp / "sp2/q1"
        new = TEX.replace("varying the regularisation strength", "varying the bin width")
        for v, t in (("v1", TEX), ("v2", new)):
            write(sp2 / v / "src/main.tex", t)
            write(sp2 / v / "meta.json", json.dumps({"id": "q1", "version": v, "license": "by", "primary": "hep-ex", "words": 3000, "main": "main.tex"}))
        ch = E.changed_passages(TEX, new)
        self.assertEqual([h["line"] for h in ch], [9])
        write(sp2 / "draft.json", json.dumps({"paper": "q1", "comment": "corrected the check", "main": "main.tex", "versions": 2, "passages": ch}))
        write(self.tmp / "ev/private/control-audit.json", json.dumps({"major": [{"case": "r2", "id": "c1", "claim": "x", "file": "main.tex", "line": 3, "quote": "q", "why": "w"}]}))
        return self.run_cli("er2_build.py", "sheets", "--author", self.tmp / "ev", "--config", self.cfg(), "--seed", 1, "--sp2", self.tmp / "sp2")

    def answer(self, **by):
        for f in (self.tmp / "ev/private/audit").glob("*.txt"):
            kind, t = f.stem.split("-")[1], f.read_text()
            if kind == "mutation":
                kind = "judged" if "MC-J" in t else "constructed"
            if kind in by:
                f.write_text(re.sub(r"ANSWER: ", f"ANSWER: {by[kind]}", t))

    def test_answers_decide_and_silence_drops(self):
        code, doc, _ = self.build()
        self.assertEqual((code, doc["sheets"]), (0, {"mutation": 2, "sp2": 1, "control": 1}))
        for f in (self.tmp / "ev/private/audit").glob("*.txt"):
            self.assertLess(len(f.read_text().splitlines()), 60, "one screen")
        self.answer(constructed="yes", sp2="1", control="no")
        code, doc, _ = self.run_cli("er2_build.py", "collect", "--author", self.tmp / "ev")
        self.assertEqual((code, doc["counts"]), (3, {"kept": 2, "rejected": 1, "unanswered": 1}))
        code, doc, _ = self.run_cli("er2_build.py", "apply-audit", "--author", self.tmp / "ev", "--build", self.tmp / "B.json", "--out", self.tmp / "F.json", "--sp2", self.tmp / "sp2",
                                    "--config", self.cfg(), "--seed", 1)
        self.assertEqual((doc["mutations_removed"], doc["instances"]), (1, {"defect": 1, "control": 1, "natural": 1}))
        code, doc, p = self.run_cli("mutate.py", "build", "--papers", self.tmp / "papers", "--plan", self.tmp / "F.json", "--out", self.tmp / "ev2", "--no-figures")
        self.assertEqual(code, 0, p.stdout)
        ds = {f.parent.name: json.loads(f.read_text())["defects"] for f in (self.tmp / "ev2/private").glob("*/defects.json")}
        self.assertEqual([d["class"] for d in ds.pop("r1")], ["number-changed"])
        (nat,), = ds.values()
        self.assertEqual((nat["mc"], nat["locations"][0]["line"]), ("SP2", 9))
        self.assertIn("bin width", nat["nature"])

    def test_the_kept_controls_stay_controls(self):
        self.build()
        self.answer(constructed="yes", judged="yes", sp2="none", control="yes")
        self.assertEqual(self.run_cli("er2_build.py", "collect", "--author", self.tmp / "ev")[0], 0)
        b = json.loads((self.tmp / "B.json").read_text())
        write(self.tmp / "B.json", json.dumps({**b, "reserve": [{"id": f"r{k}", "paper": "p1", "kind": "control"} for k in (3, 4, 5)]}))
        code, doc, _ = self.run_cli("er2_build.py", "apply-audit", "--author", self.tmp / "ev", "--build", self.tmp / "B.json", "--out", self.tmp / "F.json", "--config", self.cfg(min_control=3))
        self.assertEqual((code, doc["below_the_minimum"]), (3, {"min_mc_instances": "1 of 11", "min_mc_defects": "2 of 17"}))
        self.assertEqual({e["id"]: e["kind"] for e in json.loads((self.tmp / "F.json").read_text())["instances"]}, {"r1": "defect", "r2": "control", "r3": "control", "r4": "control"})

    def test_a_reserve_instance_fills_the_place_the_audit_empties(self):
        self.build()
        self.answer(constructed="yes", judged="yes", sp2="none", control="no")
        self.run_cli("er2_build.py", "collect", "--author", self.tmp / "ev")
        shutil.copytree(self.tmp / "ev/private/r1", self.tmp / "ev/private/r9")
        b = json.loads((self.tmp / "B.json").read_text())
        write(self.tmp / "B.json", json.dumps({**b, "reserve": [{**b["instances"][0], "id": "r9"}]}))
        for least, want in ((1, ["r1"]), (2, ["r1", "r9"])):
            self.run_cli("er2_build.py", "apply-audit", "--author", self.tmp / "ev", "--build", self.tmp / "B.json", "--out", self.tmp / "F.json", "--config",
                         self.cfg(min_control=1, min_mc_instances=least, min_mc_defects=2))
            self.assertEqual([e["id"] for e in json.loads((self.tmp / "F.json").read_text())["instances"] if e["kind"] == "defect"], want)
