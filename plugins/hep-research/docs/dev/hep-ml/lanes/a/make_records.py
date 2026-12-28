"""Builds the record texts for T2 from the results of the job "records": ledger entries, advisories, sources, claims.
Usage: make_records.py RECORDS_DIR OUT_DIR. Ids marked NEXT-n and dates are filled in on the P0 branch."""
import glob, json, sys
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
rows = [r for f in sorted(glob.glob(str(src / "records.*.json"))) for r in json.loads(Path(f).read_text())]
by = {}
for r in rows: by.setdefault(r["tree"], {})[r["test"]] = r
C1, A1, A2, K = "23a1889b5f386eddaa8e10899e350390ae392fcb", "bbe5c23409cd5cee4edf184ad9b6beb5db4c5f60", "fb2adb5cfa049ff6f1facc57ca9c5b2fd9b1555f", "df4f87dd4008da26818074f9fd6de3bcf206eab0"
TOOL = "skills/hep-ml/scripts/train_bdt.py"
node = lambda t: "tests/skills/hep_ml/test_train_bdt.py::" + t.replace(".", "::")
def req(t, third=False):
    be = ["xgboost"] if t.startswith(("Xgb", "AsimovSel")) else ["sklearn"] if t.startswith("Skl") else []
    if third and "sklearn" not in be: be = be + ["sklearn"]
    return {"core": ["numpy"], "backend": sorted(be)}
def reqs(t): return req(t, "scikit_learn_called" in t)
def precs(parent, fix, val):
    res = []
    for t, p in by[parent].items():
        f = by[fix][t]; assert f["result"] == "pass", (fix, t, f)
        res.append({"test": node(t), "parent": p["result"], "fix": "pass", "failure": {"fail": "assertion", "error": "error"}.get(p["result"]), "env": "E6", "adapted_parent": False, "validation": val, "requires": reqs(t)})
    return res
def muts(items):
    res = []
    for name, func, kind, detail in items:
        killed = [node(t) for t, r in by[name].items() if r["result"] in ("fail", "error")]
        assert killed, name
        res.append({"function": f"{TOOL}::{func}", "mutation": kind, "detail": detail, "killed_by": killed})
    return res
def entry(id, title, sev, detail, corr, kinds, indep, parent, fix, val, mut, gaps, note, commits, control):
    pr = precs(parent, fix, val); mt = muts(mut); nodes = {p["test"] for p in pr}
    failing = {p["test"] for p in pr if p["parent"] == "fail"}
    assert all(i["test"] in failing for i in indep), [i["test"] for i in indep if i["test"] not in failing]
    return {"id": id, "title": title, "changelog": {"kind": "unreleased", "detail": detail}, "severity": sev,
            "evidence_tests": sorted(nodes), "oracle_kinds": kinds, "correctness": corr,
            "discrimination": "D3" if any(m["mutation"] == "revert" for m in mt) else "D2", "negative_control_emulates_pre_fix": control, "gaps": gaps, "note": note,
            "independence": indep, "commits": commits, "parent_records": pr, "mutants": mt}
def ind(kind, t, basis, detail, exp, **kw): return {"kind": kind, "test": node(t), "basis": basis, "detail": detail, **kw, "requires": reqs(t), "expected_from": exp}
X, S = "XgboostBackend.", "SklearnBackend."
auc_src = "AUC = 1 - int Phi(v - d) phi(v) dv = Phi(d / sqrt 2) for two Gaussians with the same covariance at Mahalanobis distance d: M. Krukowski, arXiv:2507.18307v2, unnumbered equation after eq. (4), p. 5 (pages 2-5 read 2026-12-28); d^2 = 1.36 gives 0.7952. The step from the integral to Phi(d / sqrt 2) is elementary and was checked by quadrature"
E1 = entry("BDT-WEIGHT-SCALE", "train_bdt.py passed the training weights unscaled to XGBoost and scikit-learn, whose split limits are absolute summed hessians. With small weights no split was made, and the run ended with status ok and an AUC near 0.5. The weights of each fold are divided by their mean |w| now, and a selected fold model without a split gives failed",
    "S1", "train_bdt.py, training weights", "C3", ["analytic", "independent-implementation", "invariant"],
    [ind("analytic", b + "test_small_weights_reach_the_analytic_auc", "locator", auc_src, "transcribed-formula", source_id="scifix:NEXT-S1", locator_id="scifix:NEXT-C1") for b in (X, S)]
    + [ind("independent-implementation", b + "test_small_weights_agree_with_scikit_learn_called_directly", "third-party", "scikit-learn's HistGradientBoostingClassifier called directly on the same folds with unit weights, and roc_auc_score; the tool with all weights at 1e-4 and 1e-8 agrees within 0.01", "third-party-definition") for b in (X, S)],
    "parent of A1", "fix A1", "BDT-WEIGHT-SCALE",
    [("mutant A1 revert: no normalization", "run", "revert", "training weights not divided by their mean"), ("mutant A1: float64 mean without rounding", "mean_one_weights", "other", "division by a plain mean, no rounding to float32"),
     ("mutant A1: early-stopping weights unscaled", "run", "other", "early-stopping weights without the class factors and the scale"), ("mutant A1: no check for a split", "run", "other", "a model without a split is accepted"), ("mutant A1: stale summary kept", "run", "other", "run_summary.json of an earlier run is not removed"),
     ("mutant A1: mean over rows that the policy drops", "run", "other", "the mean includes the rows that --negative-weights drop leaves out"), ("mutant A1: warning for the first grid point", "run", "other", "the warning uses the first instead of the selected grid point")],
    ["the limits of the warning (10 min_child_weight for XGBoost, 0.02 for scikit-learn) come from a few toys, not from a theorem", "with the scikit-learn backend the independent implementation is the library that the backend wraps; it is a different one for the XGBoost backend",
     "a class with a very small share of the weight can still be starved with XGBoost after the normalization: the run warns or fails, and class_balancing equal-sum (commit " + C1[:9] + ", made before the fix) is the remedy"],
    "Present since the script exists (f3e0ff6d4, 0.14.0). Two existing tests changed with the fix: test_integer_weights_equal_duplicated_events (training_weight_scale none, and a second case with mean-one, reg_lambda 0 and min_child_weight 0) and, for scikit-learn, test_one_empty_validation_part_still_trains (min_child_weight 5; its old set-up is now a test of failed). Runs whose mean |w| was not 1 change also where they learned before, because min_child_weight and reg_lambda refer to normalized weights. The negative controls (training_weight_scale none starves again) use the new config key, so they are regression tests without a parent record. VALIDATION BDT-WEIGHT-SCALE. Advisory SFA-2026-NEXT-1.",
    {"parent": C1, "fix": A1, "follow_up": ["03ae3be13567cf78b5ca60d7f4c16fe1fef45df4", "7dbf9720a587c89029c0475a9b443cfbef6dab6a"]}, True)
E2 = entry("BDT-ASIMOV-TIED-SCORES", "best_asimov of train_bdt.py evaluated a cut after every event, also between events with equal scores. No cut separates those, so the row order of the file decided the significance and the selected hyperparameters. Cuts are evaluated once per distinct score now",
    "S1", "train_bdt.py, objective asimov", "C4", ["exhaustive", "analytic", "invariant"],
    [ind("exhaustive", "AsimovCut.test_every_small_sample_equals_the_brute_force_maximum", "exhaustive", "every weak ordering and labelling of up to 5 rows with unit weights, and every tie pattern and label sequence of 6 and 7 rows in descending score order, against counting at each distinct threshold; a job ran every weak ordering and labelling up to 7 rows once", "exhaustive"),
     ind("analytic", "AsimovCut.test_all_scores_tied_gives_the_closed_form", "locator", "Cowan, Cranmer, Gross and Vitells, Eur. Phys. J. C 71 (2011) 1554, arXiv:1007.1727v3 eq. (97), p. 26 (read 2026-12-28): s = b = 10000 gives sqrt(2 (20000 ln 2 - 10000)) = 87.90", "transcribed-formula", source_id="scifix:S2526", locator_id="scifix:NEXT-C2")],
    "parent of A2", "fix A2", "BDT-ASIMOV-TIED-SCORES",
    [("mutant A2 revert: a cut after every event, file order", "best_asimov_cut", "revert", "a cut after every event in file order"), ("mutant A2: first event of each tie", "best_asimov_cut", "other", "the cut at the first instead of the last event of a tie"), ("mutant A2: ties in file order", "best_asimov_cut", "other", "sums in file order within a tie: exact equality under permutation is lost"),
     ("mutant A2: the selection ignores asimov_min_background_neff", "run", "other", "asimov_min_background_neff is not applied in the selection")],
    ["the finite domain has unit weights; weighted and signed samples are covered by the permutation test and by a hand-computed case only", "a permuted file can still change XGBoost's scores through its floating-point sums; end to end the test asks for the same selected model and for Z within 5 %"],
    "Present since the script exists (f3e0ff6d4, 0.14.0). Strongest for shallow or short models, whose scores have many ties. The run now reports the cut with s, b and the background's n_eff and warns below 10. VALIDATION BDT-ASIMOV-TIED-SCORES. Advisory SFA-2026-NEXT-2.",
    {"parent": A1, "fix": A2, "follow_up": []}, False)
E3 = entry("BDT-EVENT-KEY-FORM", "train_bdt.py parsed event numbers through float, so numbers above 2^53 lost their last bit: a valid input was refused with 2 or 4 folds and got another fold assignment with 3. It also hashed a key as it was written, so run 1.0 and run 1 gave different folds or validation parts. Integers are parsed as integers now, and each key column has one form",
    "S2", "train_bdt.py, folds from event keys", "C2", ["exhaustive"],
    [ind("exhaustive", "EventKeys.test_folds_around_two_to_the_53_are_exact", "exhaustive", "4,096 consecutive event numbers around 2^53 and around 2^63, as integers and as text, for K = 2 to 7; the expected fold is counted up from the first number", "exhaustive")],
    "parent of keys", "fix keys", "BDT-EVENT-KEY-FORM",
    [("mutant keys revert: integers through float", "whole_number", "revert", "integers parsed through float"), ("mutant keys: form of the column ignored", "key_column", "other", "keys hashed as written")],
    ["a float column with numbers above 2^53 has already merged neighbouring events; the tool cannot restore them"],
    "Present since the script exists (f3e0ff6d4, 0.14.0). For K > 2 the fold assignment, and with it the scores, change for event numbers above 2^53; the old assignment was valid too. Keys of integer type below 2^53 keep their folds and validation parts; float-typed keys and text with a zero fraction change. The input normalisation is that of check_split_integrity.py (canonical_key, case kept); no other script calls the changed function event_keys. The prefix (sci-fix or robust-fix) is the maintainer's choice. That integer keys keep their folds is shown by two regression tests, which pass on the parent too and are therefore not listed as evidence. The follow-up commit refuses a key column of another length (exit 2 instead of a traceback). VALIDATION BDT-EVENT-KEY-FORM.",
    {"parent": A2, "fix": K, "follow_up": ["e0851de9a810209d5477a4e11a34ef34e6011e3a"]}, False)
E3["advisory_waiver"] = {"reason": "no released result was wrong: input that was refused gave no result, and the fold assignments of the other cases were valid cross-training splits too", "decided": "FILL (maintainer, date)"}
(out / "ledger-entries.json").write_text(json.dumps([E1, E2, E3], indent=1) + "\n")
source = {"id": "scifix:NEXT-S1", "title": "ROC curves for LDA classifiers", "authors": "M. Krukowski", "year": 2025, "url": "https://arxiv.org/abs/2507.18307v2", "dois": [], "arxiv_id": "2507.18307v2", "journal_ref": "", "tier": 2, "verification_level": "page", "verification_date": "2026-12-28", "publication_date": "2025-08-23", "formal_status": "preprint", "supersedes": [], "superseded_by": [], "attribution": "M. Krukowski", "notes": "pp. 2-5 read 2026-12-28 for BDT-WEIGHT-SCALE"}
def claim(id, text, sid, loc, scope): return {"id": id, "claim": text, "claim_types": ["general_method"], "support_kind": "general_method", "evidence_status": "general-method", "source_ids": [sid], "location": loc, "scope": {"text": scope}, "verification_strength": "page", "numeric_quotation_allowed": True, "last_reviewed": "2026-12-28"}
(out / "sources-and-claims.json").write_text(json.dumps({"sources": [source], "claims": [
    claim("scifix:NEXT-C1", "For two classes with normal distributions of equal covariance, the area under the ROC curve of the linear discriminant is 1 - int Phi(v - d) phi(v) dv, where d is the difference of the projected means in units of the projected standard deviation.", "scifix:NEXT-S1", "arXiv:2507.18307v2 equation after eq. (4), p. 5", "AUC of the toy in test_train_bdt.py (BDT-WEIGHT-SCALE)"),
    claim("scifix:NEXT-C2", "The median discovery significance of a counting experiment with known background is sqrt(2 ((s + b) ln(1 + s/b) - s)).", "scifix:S2526", "arXiv:1007.1727v3 eq. (97), p. 26", "Asimov objective of train_bdt.py (BDT-ASIMOV-TIED-SCORES)")],
    "change_existing_source": {"id": "scifix:S2526", "notes": "add: sec. 5.1, p. 26, read 2026-12-28 for BDT-ASIMOV-TIED-SCORES"}}, indent=1) + "\n")
def adv(n, sev, eid, fix, summary, obs, bias, trig, how, remedy):
    return {"format": "hep-research-scifix-advisory/2", "id": f"SFA-2026-NEXT-{n}", "published": "FILL", "modified": "FILL", "severity": sev, "ledger": [eid], "summary": summary,
     "affected": [{"paths": [TOOL], "ranges": [{"type": "SEMVER", "events": [{"introduced": "0.14.0"}]}], "database_specific": {"introduced_commit": "f3e0ff6d4ce0f3c9b81d96a9dbc0be1463a67a40", "fixed_commit": fix, "introduced_basis": "first release that holds the script; the defect is in its first version"}}],
     "impact": {"observables": obs, "bias": bias, "trigger": trig}, "applies_to": {"artifact_types": [], "outputs": {"producer": [TOOL], "how_to_recognize": how}}, "remedy": remedy, "references": [f"https://github.com/hchouTW/hep-research/commit/{fix}"]}
(out / "advisories.json").write_text(json.dumps([
 adv(1, "S1", "BDT-WEIGHT-SCALE", A1, "train_bdt.py trained on unscaled weights; with small weights the BDT learned little or nothing and the run still ended with status ok.", ["scores, AUC, working points and selected hyperparameters of train_bdt.py"], "separation too low. All weights at 1e-4: AUC 0.497 instead of 0.792 with XGBoost (min_child_weight 1), and with scikit-learn the same at 1e-6 and below; for weights far above 1 the regularization was weaker than stated", "event weights whose mean is not 1 (XGBoost: any size; scikit-learn: very small weights, 1e-6 and below in the example, or reg_lambda set)", "run_summary.json of train_bdt.py without weights.training.scale, for a run with weights other than 1; a score that is the same for all events of a fold", "Train again with the fixed version every BDT that used non-unit weights, on either backend."),
 adv(2, "S1", "BDT-ASIMOV-TIED-SCORES", A2, "With objective asimov, train_bdt.py counted cuts between events with equal scores, so the row order decided the selected model and the reported significance.", ["metrics.test.asimov_z_best_cut and the selected hyperparameters of train_bdt.py"], "Z_A too high when signal rows come before background rows (10.59 instead of 1.56 in the example), and shallow or short models preferred", "objective asimov and tied scores; largest for shallow or short models and for files with the signal first", "run_summary.json with metrics.val.objective asimov and without metrics.test.asimov_best_cut", "Train again with the fixed version every BDT selected with objective asimov.")], indent=1) + "\n")
v = ["Validation rows (test | oracle kind | parent | fix | skipped | environment), one section per entry:", ""]
kind = {i["test"]: i["kind"] for e in (E1, E2, E3) for i in e["independence"]}
for e, parent in ((E1, "parent of A1"), (E2, "parent of A2"), (E3, "parent of keys")):
    v += [f"## {e['id']} (2026-12-28, E6): sci-fix, {e['changelog']['detail']}", "", f"Parent `{e['commits']['parent'][:9]}`, fix `{e['commits']['fix'][:9]}`. SYNTHETIC data only.", "", "| Evidence test (file::Class::method) | Oracle kind | Parent commit result | Fix commit result | Skipped? | Environment |", "|---|---|---|---|---|---|"]
    for p in e["parent_records"]:
        t = p["test"].split("::", 1)[1].replace("::", "."); why = (by[parent][t]["why"] or [""])[0].replace("|", "/")[:110]
        v.append(f"| `{p['test']}` | {kind.get(p['test'], 'invariant or behavioral')} | {p['parent']}{' (' + why + ')' if why else ''} | {p['fix']} | no | E6 |")
    v += [""] + [f"- mutant ({m['mutation']}), {m['detail']}: killed by {len(m['killed_by'])} test(s)" for m in e["mutants"]] + [""]
(out / "validation-sections.md").write_text("\n".join(v))
print("written", [(e["id"], e["correctness"], e["discrimination"]) for e in (E1, E2, E3)])
