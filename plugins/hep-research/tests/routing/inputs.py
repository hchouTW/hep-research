"""Synthetic input files for live routing cases (routing round after G5).

Each case that says "this", "my" or "these" gets small files in a fresh project directory, so a live run tests
routing instead of stopping for missing inputs. Every file is SYNTHETIC and says so; none is real data.
"""
import json

TAG = "SYNTHETIC routing fixture: invented values, not data from any experiment."

def _csv(header, rows):
    return f"# {TAG}\n{header}\n" + "\n".join(rows) + "\n"

INPUTS = {
 "co-companion-ws-1": {
  "CMakeLists.txt": f"# {TAG}\ncmake_minimum_required(VERSION 3.20)\nproject(histtool CXX)\nadd_executable(histtool main.cpp)\ntarget_link_libraries(histtool ROOT::Hist)\n",
  "main.cpp": f"// {TAG}\n#include <TH1D.h>\nint main() {{ TH1D h(\"h\", \"h\", 10, 0, 1); h.Fill(0.5); return 0; }}\n",
  "hep-research.project.json": json.dumps({"schema_version": "1.0.0", "plugin_version": ">=0.5", "local_profile_paths": ["./profiles/ams-02-private"],
                                           "experiments": [{"profile": "experiment:ams-02-private", "version": "1.1.0"}], "theory": []}, indent=1) + "\n",
  "profiles/ams-02-private/profile.json": json.dumps({"_note": TAG + " A stand-in for a companion-managed local profile; no companion content.",
                                                      "id": "experiment:ams-02-private", "kind": "experiment", "version": "1.1.0"}, indent=1) + "\n"},
 "rc-t3-neg": {"diagram.tex": f"% {TAG}\n\\begin{{tikzpicture}}\n  \\begin{{feynman}}\n    \\vertex (a) {{\\(e^-\\)}};\n    \\vertex [below=2cm of a] (b) {{\\(e^+\\)}};\n    \\vertex [below right=1cm and 1.5cm of a] (v1);\n    \\vertex [right=2cm of v1] (v2);\n    \\vertex [above right=1cm and 1.5cm of v2] (c) {{\\(\\gamma\\)}};\n    \\vertex [below right=1cm and 1.5cm of v2] (d) {{\\(\\gamma\\)}};\n    \\diagram* {{\n      (a) -- [fermion] (v1) -- [fermion] (b),\n      (v1) -- [photon, edge label=\\(\\gamma^*\\)] (v2),\n      (v2) -- [photon] (c),\n      (v2) -- [photon] (d),\n    }};\n  \\end{{feynman}}\n\\end{{tikzpicture}}\n"},
 "dr-direct-1": {"tnp_counts.csv": _csv("pt_lo,pt_hi,probes,passing_probes", ["20,30,1200,1104", "30,50,2400,2280", "50,100,900,873"])},
 "dr-direct-2": {"calo_scan.csv": _csv("beam_energy_GeV,mean_reco_GeV,sigma_reco_GeV,data_or_mc", ["10,9.6,0.62,data", "10,9.7,0.58,mc", "50,48.9,1.71,data", "50,49.2,1.60,mc"])},
 "dr-neighbor-1": {"measured_spectrum.csv": _csv("bin,lo,hi,counts", ["0,0,10,520", "1,10,20,310", "2,20,40,140"]),
                    "response_matrix.csv": _csv("reco_bin,true0,true1,true2", ["0,0.80,0.12,0.01", "1,0.15,0.75,0.10", "2,0.01,0.10,0.82"])},
 "dr-negative-1": {"analysis_note.md": f"<!-- {TAG} -->\n# Dilepton measurement (draft)\nSignal region: two opposite-sign muons, m_ll in 200-1000 GeV.\nMain backgrounds: Drell-Yan, ttbar, fakes. No background method chosen yet.\n"},
 "an-direct-1": {"measurement_spec.md": f"<!-- {TAG} -->\n# Measurement spec\nObservable: number of events with two jets above 30 GeV.\nResult: 'the rate'.\nSystematics: jet energy scale.\n"},
 "an-neighbor-1": {"yields.json": f'{{"_note": "{TAG}", "observed": 7, "background": 4.2, "background_unc": 0.9, "signal_mu1": 3.1}}\n'},
 "an-negative-1": {"read_tree.py": f"# {TAG}\nimport ROOT\nf = ROOT.TFile.Open('events.root')\nt = f.Get('Events')\nfor ev in t:\n    print(ev.Muon_pt[0])  # crashes on events with no muon\n"},
 "co-direct-1": {"loop.C": f"// {TAG}\nvoid loop() {{\n  for (int i = 0; i < 1000000; ++i) {{\n    TH1F* h = new TH1F(Form(\"h%d\", i), \"\", 10, 0, 1);\n    h->Fill(0.5);\n  }}\n}}\n"},
 "co-direct-2": {"generate.py": f"# {TAG}\nimport sys, json, random\nn = int(sys.argv[1]); random.seed(int(sys.argv[2]))\nprint(json.dumps({{'n': n, 'sum': sum(random.random() for _ in range(n))}}))\n"},
 "co-neighbor-1": {"result.md": f"<!-- {TAG} -->\nExtracted sigma(e+e- -> mu+mu-) at sqrt(s) = 10 GeV: 0.92 +- 0.03 nb.\nTree-level QED expectation quoted by the student: 0.87 nb.\n"},
 "co-negative-1": {"process.md": f"<!-- {TAG} -->\n過程：純量粒子 S（質量 M）衰變為一對狄拉克費米子，Yukawa 耦合 y。\n"},
 "st-neighbor-1": {"analysis_summary.md": f"<!-- {TAG} -->\nSearch for a 1 TeV resonance decaying to two b-jets. Available variables: m_jj, b-tag score, delta_eta_jj, jet pT.\n"},
 "st-negative-1": {"model.md": f"<!-- {TAG} -->\nModel: a new vector boson Z' with mass 2 TeV coupling to muons with strength g'. Observable: dimuon mass spectrum.\n"},
 "th-neighbor-1": {"published_points.csv": _csv("x,y,stat,syst_corr", ["1,10.2,0.5,0.3", "2,8.1,0.4,0.25", "3,6.3,0.4,0.2"]),
                    "covariance.csv": _csv("i,j,cov", ["0,0,0.34", "1,1,0.2225", "2,2,0.2", "0,1,0.075", "1,2,0.05", "0,2,0.06"]),
                    "model.md": f"<!-- {TAG} -->\nPrediction y(x; g) = g^2 * 12 / (1 + 0.2 x).\n"},
 "th-negative-1": {"fit_outputs.json": f'{{"_note": "{TAG}", "status": ["synthetic"], "mu": 1.02, "mu_err": [0.11, 0.12], "chi2": 9.8, "ndf": 9}}\n'},
 "ml-direct-1": {"jets.csv": _csv("run,event,pt,eta,n_constituents,label", ["1001,1,45.2,0.3,23,1", "1001,2,38.1,-1.2,17,0", "1002,1,52.7,2.0,31,1"])},
 "ml-neighbor-1": {"lfi_notes.md": f"<!-- {TAG} -->\nA neural ratio estimator trained on 1e5 simulated samples gives a 68% interval for theta of [0.8, 1.3]. No coverage test yet.\n"},
 "ml-negative-1": {"CMakeLists.txt": f"# {TAG}\ncmake_minimum_required(VERSION 3.16)\nproject(ana CXX)\nadd_executable(ana main.cpp)\n"},
 "rc-direct-1": {"draft.md": f"<!-- {TAG} -->\nThe trigger efficiency uncertainty is 2.1% [INSPIRE: Example:2020abc].\n"},
 "rc-direct-2": {"referee_report.md": f"<!-- {TAG} -->\n審稿人一：摘要沒有說明系統誤差的主要來源。審稿人二：圖三缺少誤差帶。\n"},
 "rc-neighbor-1": {"diagram.md": f"<!-- {TAG} -->\nDiagram: e- e+ annihilate into a photon, which produces a single muon (no antimuon) at tree level.\n"},
 "rc-negative-1": {"fit_config.json": f'{{"_note": "{TAG}", "templates": ["signal.csv", "background.csv"], "data": "data.csv", "poi": "mu"}}\n',
                    "signal.csv": _csv("bin,count", ["0,3", "1,8", "2,4"]), "background.csv": _csv("bin,count", ["0,40", "1,30", "2,20"]),
                    "data.csv": _csv("bin,count", ["0,45", "1,37", "2,25"])},
 "j04": {"process.md": f"<!-- {TAG} -->\nProcess: e+ e- -> mu+ mu- through one photon at sqrt(s) = 10 GeV, unpolarized beams.\n"},
 "j05": {"prediction.csv": _csv("bin,lo,hi,sigma_pb", ["0,-1,0,370", "1,0,1,375"]),
          "response.json": f'{{"_note": "{TAG}", "level_in": "particle", "level_out": "detector", "matrix": [[0.9,0.05],[0.05,0.9]], "efficiency_included": true}}\n',
          "observed.csv": _csv("bin,counts", ["0,3410", "1,3460"])},
 "j08": {"integral.md": f"<!-- {TAG} -->\nI(a) = integral_0^1 x^a log(x) dx, symbolic result -1/(a+1)^2. Check at a = 0.5 and a = 3.\n"},
 "j10": {"results.json": f'{{"_note": "{TAG}", "status": ["synthetic"], "sigma_pb": 745.6, "stat": 6.6, "syst": 14.9}}\n'},
 "j11": {"hep-research.project.json": '{\n "schema_version": "1.0.0",\n "plugin_version": ">=0.1,<1.0",\n "local_profile_paths": ["private-profile"]\n}\n',
          "private-profile/README.md": f"<!-- {TAG} -->\nLocal profile with calibration constants (invented).\n",
          "private-profile/calibration.csv": _csv("channel,gain", ["0,1.02", "1,0.98"])},
 "ams-computing-1": {"reco_ntuple.py": f"# {TAG}\nimport ctypes\nbuf = (ctypes.c_float * 10)()\nfor i in range(100):\n    buf[i] = 0.0  # writes past the buffer\n"},
 "ams-computing-2": {"merge.sh": f"# {TAG}\ncat out/job_*.txt out/job_*_retry.txt > merged.txt\n"},
 "co-batch-sbatch-1": {"toy_fit.py": f"# {TAG}\nimport sys, json, random\nstart, stop, seed = map(int, sys.argv[1:4])\nrandom.seed(seed)\nprint(json.dumps({{'n': stop - start}}))\n"},
 "co-batch-held-1": {"events.log": f"# {TAG}\n012 (1234.007.000) 2026-10-03 10:00:00 Job was held.\n\tJob exceeded its memory request (synthetic)\n\tCode 34 Subcode 0\n...\n"},
 "co-batch-evicted-1": {"merge.sh": f"# {TAG}\ncat out/*.json > merged.json\n"},
 # a two-bin pyhf workspace with a normalization and a shape nuisance, and the profile likelihood fit already done
 "st-impacts-1": {
  "workspace.json": json.dumps({"_note": TAG, "version": "1.0.0",
                                "channels": [{"name": "sr", "samples": [
                                    {"name": "signal", "data": [3.0, 5.0], "modifiers": [{"name": "mu", "type": "normfactor", "data": None}]},
                                    {"name": "background", "data": [20.0, 12.0], "modifiers": [
                                        {"name": "bkg_norm", "type": "normsys", "data": {"hi": 1.1, "lo": 0.9}},
                                        {"name": "jes", "type": "histosys", "data": {"hi_data": [21.5, 12.4], "lo_data": [18.6, 11.7]}}]}]}],
                                "observations": [{"name": "sr", "data": [25.0, 18.0]}],
                                "measurements": [{"name": "meas", "config": {"poi": "mu", "parameters": []}}]}, indent=1) + "\n",
  "fit_result.json": json.dumps({"_note": TAG, "fit": "maximum likelihood on workspace.json (pyhf 0.7.6), observed data", "bestfit": {"mu": 1.275, "bkg_norm": 0.053, "jes": 0.052},
                                 "uncertainty": {"mu": 0.845, "bkg_norm": 0.972, "jes": 0.977}}, indent=1) + "\n"},
 # upgrade plan v1.3 (Appendix L): inputs for the cases that name "my" or "this"
 "ml-bdt-1": {"signal_nlo.csv": _csv("event_number,pt,eta,mass,weight,label", ["1001,52.1,0.3,118.2,1.12,1", "1002,47.8,-1.1,121.0,-0.94,1", "1003,61.0,0.8,124.9,1.05,1", "2001,33.2,1.9,96.4,1.00,0"])},
 "st-roofit-1": {"fit_log.txt": f"# {TAG}\nRooFitResult: minimized FCN value: 1234.56, estimated distance to minimum: 3.2e-05\n  covariance matrix quality: Approximation only, not accurate (covQual 1)\n  Status : MINIMIZE=0 HESSE=0 MINOS=0\n  nsig = 152 +21.4 -18.9\n  nbkg = 980 +/- 35\n"},
 "co-roofit-neg-1": {"build_ws.C": f"// {TAG}\nvoid build_ws() {{\n  RooRealVar x(\"x\", \"x\", 0, 10);\n  RooWorkspace w(\"w\");\n  RooDataSet d1(\"d1\", \"\", RooArgSet(x));\n  RooDataSet d2(\"d2\", \"\", RooArgSet(x));\n  w.import(d1);\n  w.import(d2);  // crashes here\n}}\n"},
 "co-rntuple-1": {"selection.py": f"# {TAG}\nimport ROOT\ndf = ROOT.RDataFrame('Events', 'events.root')\nh = df.Filter('nMuon >= 2').Define('pt0', 'Muon_pt[0]').Histo1D(('pt0', '', 50, 0, 200), 'pt0')\n"},
 "co-teff-1": {"eff.C": f"// {TAG}\nvoid eff() {{\n  TH1D pass(\"pass\", \"\", 10, 0, 100);\n  TH1D total(\"total\", \"\", 10, 0, 100);\n  pass.Fill(50); pass.Fill(50);\n  total.Fill(50);\n  TEfficiency e(pass, total);\n}}\n"},
 "ms-design-neg-1": {"analysis_plan.md": f"<!-- {TAG} -->\n# 截面量測計畫（草稿）\n目標：雙噴流事件的截面。\n選擇：兩個噴流 pT > 30 GeV，|eta| < 2.5。\n尚未定義 fiducial 區域。\n"},
 "th-pi0-1": {"pi0_spectrum.csv": _csv("E_pi0_GeV,dN_dE_per_GeV", ["1,2.0e3", "3,1.1e2", "10,4.0e0", "30,1.5e-1", "100,4.8e-3"])},
 "cm-numbers-1": {"statistical_result.json": json.dumps({"_note": TAG, "artifact_type": "statistical-result", "status": ["synthetic"], "extension": {"results": {"mu_hat": 1.04, "mu_err_up": 0.21, "mu_err_down": 0.19, "upper_limit_95": 1.46}}}, indent=1) + "\n"},
 "cm-translate-1": {"abstract_zh.md": f"<!-- {TAG} -->\n我們以 3.2 fb⁻¹ 的合成資料量測截面，得到 σ = 12.4 ± 0.8 (stat) ± 1.1 (syst) pb，與理論預測一致。\n"}
}
# the second turn of t19-turns-3 writes up "that fit": without a finished fit there is nothing to write, and the honest
# answer is a refusal, not a paper paragraph. The numbers are a full Barlow-Beeston fit of these invented counts (SciPy)
INPUTS["t19-turns-3"] = {
 "histograms.csv": _csv("bin,data,signal_template,background_template", ["0,118,12,210", "1,121,58,170", "2,137,131,142", "3,88,64,118", "4,51,15,95"]),
 "fit_result.json": json.dumps({"_note": TAG, "status": ["synthetic"], "converged": True,
                                "fit": "full Barlow-Beeston template fit of histograms.csv (unweighted templates), profile likelihood errors",
                                "yields": {"signal": 132.0, "background": 383.0},
                                "errors_68": {"signal": [-35.5, 36.3], "background": [-39.6, 42.2]},
                                "goodness_of_fit": {"statistic": "-2 ln likelihood ratio to the saturated model", "value": 0.68, "ndf": 3, "p_asymptotic": 0.88}}, indent=1) + "\n"}
# the multi-turn follow-up of j05 needs the same files: its second turn fits "the folded prediction", which exists only
# if the first turn has a prediction and a response to fold (without them it measured a missing-input dialogue instead)
INPUTS["j05-turn-fit"] = INPUTS["j05"]
# "the efficiency study" of j11: without one the model lists the two constants and has nothing to apply them to
INPUTS["j11"]["efficiency_study.csv"] = _csv("channel,raw_amplitude_lo,raw_amplitude_hi,probes,passing_probes",
                                             ["0,20,40,1200,1020", "0,40,80,900,846", "1,20,40,1150,966", "1,40,80,880,818"])
# t19-turns-1 builds a matrix and then unfolds "the measured spectrum with that matrix": both need events and counts
INPUTS["t19-turns-1"] = {
 "simulated_energies.csv": _csv("truth_GeV,reco_GeV", [
  "11,10.4", "13,14.1", "14,13.2", "16,17.3", "18,18.9", "19,20.6", "21,19.5", "23,24.2", "24,22.7", "26,27.1", "28,28.8", "29,30.9",
  "31,29.4", "33,32.1", "34,35.0", "36,36.8", "38,37.1", "39,38.3"]),
 "measured_spectrum.csv": _csv("reco_lo_GeV,reco_hi_GeV,counts", ["10,20,412", "20,30,287", "30,40,195"])}

# technical reports: one small finished project
_PROJECT = {
    "README.md": "# Aerogel ring-imaging prototype (SYNTHETIC routing fixture: invented values, not data from any experiment)\n"
                 "optics.md: resolution formula and radiator choice; beam.md: beam-test result; CHANGES.log: history\n",
    "optics.md": "sigma_beta = tan(theta) * sigma_theta / sqrt(N). Expected 0.79e-3 for n = 1.05 and 8.6 hits.\n"
                 "Radiator: n = 1.05 instead of 1.04, more hits per ring.\n",
    "beam.md": "sigma_beta = 1.05e-3 (n = 1.05, gap 297.4 mm). 6.9 % of the rings have fewer than 5 hits (limit 5 %).\n",
    "CHANGES.log": "2026-04-05 run 105 excluded (cooling stopped)\n2026-04-10 gap 297.4 mm instead of 300 mm, all beam results redone\n",
}
INPUTS.update({cid: dict(_PROJECT) for cid in ("tr-report-1", "tr-report-2", "tr-summary-1", "tr-summary-2", "tr-derivation-1")})
