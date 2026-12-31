"""Writes tests/routing/cases.json (routing cases). Edit the table here, then rerun (--stdout prints instead)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inputs import INPUTS  # noqa: E402

# (id, lang, kind, prompt, expected, triggers, not_skill, journey, extra)
C = [
 # hep-detector
 ("dr-direct-1", "en", "direct", "Measure the muon trigger efficiency with tag-and-probe and give me the per-bin uncertainty.", "hep-detector", ["tag-and-probe"], None, None, {}),
 ("dr-direct-2", "zh-Hant", "direct", "請幫我建立這個量能器的響應矩陣，並檢查 data/MC agreement。", "hep-detector", ["response matrices", "data/MC agreement"], None, None, {}),
 ("dr-neighbor-1", "en", "neighboring", "Unfold this measured spectrum with the response matrix I already have.", "hep-statistics", ["unfolding"], "hep-detector", None, {}),
 ("dr-negative-1", "en", "negative", "Design the background estimate for my dilepton measurement using control regions.", "hep-measurement", ["background estimation", "control regions"], "hep-detector", None, {}),
 ("dr-reco-1", "en", "direct", "Which track-finding and vertex-finding algorithms suit a high-occupancy silicon tracker, and how do I check their efficiency for displaced tracks?", "hep-detector", ["tracking", "vertexing"], None, None, {"set": "RECO"}),
 ("dr-reco-2", "en", "direct", "Set up the charge and arrival-time likelihood reconstruction of vertex, direction and energy for our water Cherenkov detector.", "hep-detector", ["reconstruction"], None, None, {"set": "RECO"}),
 ("dr-reco-3", "zh-Hant", "direct", "LArTPC 的 3D 重建與 dE/dx 量能（reconstruction, calorimetry）該怎麼選方法？", "hep-detector", ["reconstruction", "calorimetry"], None, None, {"set": "RECO"}),
 ("dr-reco-neg", "en", "negative", "Train a graph neural network that scores hit-pair edges for our tracker: set up the training loops, data loading and mixed precision.", "hep-ml", ["training loops", "mixed precision"], "hep-detector", None, {"set": "RECO"}),
 # hep-review
 ("rv-direct-1", "en", "direct", "Do a recorded review of my fit's statistical treatment with review obligations and tell me which assurance tier it reaches.", "hep-review", ["recorded review", "review obligations", "assurance tiers"], None, None, {}),
 ("rv-direct-2", "zh-Hant", "direct", "請對這段分析程式和推導做有紀錄的審查：列出 review obligations，並說明能達到哪個 assurance tier。", "hep-review", ["review obligations", "assurance tiers"], None, None, {}),
 ("rv-neighbor-1", "en", "neighboring", "Review this measurement spec: are the systematic uncertainties complete and is the estimand clear?", "hep-measurement", ["measurement review", "systematic uncertainties", "estimand"], "hep-review", None, {}),
 ("rv-negative-1", "en", "negative", "Fit these binned yields with a likelihood and give me the profile-likelihood interval.", "hep-statistics", ["likelihoods", "profile likelihood"], "hep-review", None, {}),
 # hep-authoring / hep-review boundary (manuscript review vs recorded review of the work behind it)
 ("rv-ar-neighbor-1", "en", "neighboring", "Review the results section of my draft: are the claims supported by the results and are the figures clear?", "hep-authoring", ["drafting or revising paper sections"], "hep-review", None, {"set": "AR"}),
 ("rv-ar-direct-1", "en", "direct", "Do a recorded review of the fit behind Table 2 of my manuscript, with review obligations and the assurance tier it reaches.", "hep-review", ["recorded review", "review obligations"], "hep-authoring", None, {"set": "AR"}),
 ("rv-ar-neighbor-2", "en", "neighboring", "Is the profile-likelihood interval quoted in Table 2 of my paper computed correctly?", "hep-statistics", ["profile likelihood"], "hep-review", None, {"set": "AR"}),
 ("rv-ar-neighbor-3", "zh-Hant", "neighboring", "請幫我修改草稿的結果章節（revising paper sections）：主張是否有結果支持、圖是否清楚？", "hep-authoring", ["revising paper sections"], "hep-review", None, {"set": "AR"}),
 ("rv-ar-direct-2", "zh-Hant", "direct", "請對我稿件表 2 背後的擬合做有紀錄的審查，列出 review obligations，並說明能達到哪個 assurance tier。", "hep-review", ["review obligations", "assurance tiers"], "hep-authoring", None, {"set": "AR"}),
 # paper-quality X1 (M1 part): one review story. A citation-context audit is hep-citations'; a request to review a
 # manuscript enters hep-authoring, and the recorded manuscript review runs in hep-review (manuscript and citations cards)
 ("x1-cite-1", "en", "direct", "Check that every citing sentence in my draft is supported by the source it cites, at the read level its claim needs.", "hep-citations", ["each citing sentence supported"], None, None, {"set": "X1", "note": "citation-context audit (audit_citation_support.py lists the rows; a reader records each verdict)"}),
 ("x1-cite-2", "zh-Hant", "direct", "請檢查我草稿裡每一個引用句是否真的被所引文獻支持（each citing sentence supported），並標出需要的閱讀層級。", "hep-citations", ["each citing sentence supported"], None, None, {"set": "X1"}),
 ("x1-review-1", "en", "multi-turn", "Review my manuscript as a referee, with a record of what was checked.", "hep-authoring", ["referee reports"], None, None,
  {"set": "X1", "note": "the request enters hep-authoring (OQ-8); the recorded review runs in hep-review",
   "turns": [{"prompt": "Record that review with review obligations for the manuscript and its citations, and tell me the assurance tier it reaches.", "expected": "hep-review", "trigger_terms": ["review obligations", "a manuscript and its citations", "assurance tiers"]}]}),
 ("x1-review-2", "zh-Hant", "multi-turn", "請以審稿人（referee reports）的角度審查我的稿件，並留下檢查紀錄。", "hep-authoring", ["referee reports"], None, None,
  {"set": "X1", "turns": [{"prompt": "請把這次審查記錄成 review obligations（稿件與其引用），並說明達到哪個 assurance tier。", "expected": "hep-review", "trigger_terms": ["review obligations", "assurance tiers"]}]}),
 # paper-quality X1 (M2 part): planning, sections, Introduction positioning, a quick referee read and length cuts are
 # hep-authoring's; finding the prior results and the novelty verdict behind the positioning stay with hep-citations
 ("x1m2-plan-1", "en", "direct", "Plan this paper from my results: which sections, which claim each one makes, and the order of the argument.", "hep-authoring", ["paper plans", "papers from results"], None, None, {"set": "X1M2", "note": "paper plan, argument map, content coverage (check_paper_plan.py)"}),
 ("x1m2-plan-2", "zh-Hant", "direct", "請根據我的結果規劃這篇論文（paper plans）：要哪些章節、每節的主張、論證的順序。", "hep-authoring", ["paper plans"], None, None, {"set": "X1M2"}),
 ("x1m2-discussion-1", "en", "direct", "Write the Discussion section of my paper: what the result means and where it stops.", "hep-authoring", ["drafting or revising paper sections", "discussion"], None, None, {"set": "X1M2"}),
 ("x1m2-intro-1", "en", "direct", "Write the introduction and position it against prior measurements.", "hep-authoring", ["introduction positioning", "drafting or revising paper sections"], None, None, {"set": "X1M2", "note": "written from hep-citations' positioning output or literature records; without them, [CITATION NEEDED] and a handoff"}),
 ("x1m2-intro-neighbor-1", "en", "neighboring", "Which prior measurements does my result improve on, and is my claim to be the first measurement supported?", "hep-citations", ["research gaps and novelty verdicts"], "hep-authoring", None, {"set": "X1M2", "note": "the positioning verdict behind an Introduction (C1, C3)"}),
 ("x1m2-referee-quick-1", "en", "neighboring", "Give me a quick referee read of this draft.", "hep-authoring", ["a quick referee read", "referee reports"], "hep-review", None, {"set": "X1M2", "variant": "quick", "note": "R0 in chat; a record is asked for -> hep-review through hep-authoring"}),
 ("x1m2-length-1", "en", "direct", "Cut this letter to the length limit without losing the main result.", "hep-authoring", ["cutting to a length limit"], None, None, {"set": "X1M2"}),
 ("x1m2-length-2", "zh-Hant", "direct", "請把這篇 letter 刪到期刊的長度上限（cutting to a length limit），主要結果不能丟。", "hep-authoring", ["cutting to a length limit"], None, None, {"set": "X1M2"}),
 # hep-authoring: short writing requests (one sentence)
 ("aw-short-1", "en", "direct", "Write a one-sentence summary of this result for the abstract: the measured B/C ratio agrees with the model within 1 sigma.", "hep-authoring", ["even one sentence for an abstract or summary"], None, None, {"set": "AR"}),
 ("aw-short-2", "zh-Hant", "direct", "幫我把這個結果寫成摘要裡的一句話（one sentence for an abstract）：量到的 B/C 比與模型在 1σ 內一致。", "hep-authoring", ["one sentence for an abstract"], None, None, {"set": "AR"}),
 # hep-authoring: technical reports; the description does not name them; "physics writing" is what covers them
 ("tr-report-1", "en", "direct", "Write a technical report on the work in this folder for our group.", "hep-authoring", ["physics writing"], None, None, {"set": "TECHREP"}),
 ("tr-report-2", "zh-Hant", "direct", "請把這個資料夾裡的工作寫成一份技術報告，給組內的人看。", "hep-authoring", [], None, None, {"set": "TECHREP", "natural": True}),
 ("tr-summary-1", "en", "direct", "Please give me a summary report of all the work done so far in this project.", "hep-authoring", ["physics writing"], None, None, {"set": "TECHREP"}),
 ("tr-summary-2", "zh-Hant", "direct", "請給我一份到目前為止所有工作的總結報告，要說明方法和理由。", "hep-authoring", [], None, None, {"set": "TECHREP", "natural": True}),
 ("tr-derivation-1", "en", "direct", "Write up our derivation of the resolution formula and the choice of the radiator as a report that a new student can follow.", "hep-authoring", ["physics writing"], None, None, {"set": "TECHREP"}),
 # hep-measurement
 ("an-direct-1", "en", "direct", "Review this measurement spec: is the estimand clear and are the systematic uncertainties complete?", "hep-measurement", ["estimand", "systematic uncertainties", "measurement review"], None, None, {}),
 ("an-direct-2", "zh-Hant", "direct", "我要設計一個中微子截面量測的事件選擇與 cutflows，還有 blinding policy。", "hep-measurement", ["cutflows", "blinding policy"], None, None, {}),
 ("an-neighbor-1", "en", "neighboring", "Set a CLs upper limit on the signal strength from these yields.", "hep-statistics", ["CLs"], "hep-measurement", None, {}),
 ("an-negative-1", "zh-Hant", "negative", "我的分析程式在讀取 ROOT 檔時 crashes，請幫我除錯。", "hep-computing", ["crashes", "ROOT/PyROOT"], "hep-measurement", None, {}),
 # hep-measurement boundaries (ANA-P4-5): one en and one zh-Hant case per boundary
 ("an-b-eff-1", "en", "direct", "How should the trigger and selection efficiencies enter the correction chain of my flux measurement, each with its own denominator?", "hep-measurement", ["correction chains"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-eff-2", "zh-Hant", "neighboring", "請用 tag-and-probe 量測這個 muon 的重建效率，並給出每個 bin 的不確定度。", "hep-detector", ["tag-and-probe"], "hep-measurement", None, {"set": "ANA-P4-5"}),
 ("an-b-blind-1", "en", "direct", "Help me design the blinding policy for my search: which regions and observables stay masked until unblinding?", "hep-measurement", ["blinding policy"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-blind-2", "zh-Hant", "neighboring", "請幫我檢查這些輸出、logs 和 caches 有沒有洩漏盲區的數值（advisory blinding checks）。", "hep-computing", ["advisory blinding checks of outputs, logs and caches"], "hep-measurement", None, {"set": "ANA-P4-5"}),
 ("an-b-closure-1", "en", "direct", "Design the closure test for my ABCD background estimation in a validation region.", "hep-measurement", ["background estimation", "ABCD"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-closure-2", "zh-Hant", "neighboring", "我的 template fits 已經完成，請計算 goodness of fit 並給出 p 值。", "hep-statistics", ["template fits", "goodness of fit"], "hep-measurement", None, {"set": "ANA-P4-5"}),
 ("an-b-syst-1", "en", "direct", "Write the evaluation plan for the physical sources of systematic uncertainties in my cross-section measurement.", "hep-measurement", ["systematic uncertainties and their evaluation plan"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-syst-2", "zh-Hant", "neighboring", "請把這些系統誤差做 covariance assembly and validation，並檢查矩陣是否半正定。", "hep-statistics", ["covariance assembly and validation"], "hep-measurement", None, {"set": "ANA-P4-5"}),
 ("an-b-cutflow-1", "en", "direct", "Design the cutflows for my dimuon selection: which cuts, in which order, and with which denominators?", "hep-measurement", ["cutflows"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-cutflow-2", "zh-Hant", "neighboring", "請用 RDataFrame 寫出這個 cutflow 的程式碼，並輸出每一步的加權事件數。", "hep-computing", ["RDataFrame"], "hep-measurement", None, {"set": "ANA-P4-5"}),
 ("an-b-level-1", "en", "direct", "Should my spectrum be reported at detector level or unfolded to particle level? Help me with the observable definition.", "hep-measurement", ["observable definition"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-level-2", "zh-Hant", "neighboring", "請幫我做帶正則化的 unfolding，並檢查結果的 coverage（unfolding with regularization and coverage）。", "hep-statistics", ["unfolding with regularization and coverage"], "hep-measurement", None, {"set": "ANA-P4-5"}),
 ("an-b-review-1", "en", "direct", "Here is our analysis note on the dilepton cross section; give me a verdict-first measurement review.", "hep-measurement", ["verdict-first measurement review"], None, None, {"set": "ANA-P4-5"}),
 ("an-b-review-2", "zh-Hant", "direct", "這是我們的分析筆記，請做 measurement review，先給結論再列出缺陷。", "hep-measurement", ["measurement review"], None, None, {"set": "ANA-P4-5"}),
 # hep-computing
 ("co-direct-1", "en", "direct", "My ROOT macro has a memory leak after 10^6 events; find it.", "hep-computing", ["memory leaks", "ROOT/PyROOT"], None, None, {}),
 ("co-direct-2", "en", "direct", "Split this event generation into chunks for batch submission, with resubmission and a merge that does not double count.", "hep-computing", ["batch submission, merging and recovery"], None, None, {}),
 ("co-neighbor-1", "en", "neighboring", "Is this extracted cross section physically consistent with the tree-level prediction?", "hep-theory", ["cross sections"], "hep-computing", None, {}),
 ("co-negative-1", "zh-Hant", "negative", "請幫我推導這個衰變寬度的解析式，並說明近似的適用範圍。", "hep-theory", ["decay rates", "validity domains"], "hep-computing", None, {}),
 # hep-statistics
 ("st-direct-1", "en", "direct", "Give me a Feldman-Cousins interval for zero observed events with background 0.8.", "hep-statistics", ["Feldman-Cousins", "low or zero counts"], None, None, {}),
 ("st-direct-2", "zh-Hant", "direct", "兩個實驗量測同一觀測量，有共同的系統誤差，請做 combinations across datasets。", "hep-statistics", ["combinations across datasets or experiments"], None, None, {}),
 ("st-neighbor-1", "en", "neighboring", "Which selection cuts should define my signal region?", "hep-measurement", ["event/candidate selection"], "hep-statistics", None, {}),
 ("st-negative-1", "en", "negative", "Derive the prediction for this new-physics coupling so I can fit it later.", "hep-theory", ["predictions"], "hep-statistics", None, {}),
 # hep-theory
 ("th-direct-1", "en", "direct", "Derive the tree-level e+e- -> mu+mu- cross section with explicit conventions and check the limits.", "hep-theory", ["cross sections", "conventions"], None, None, {}),
 ("th-direct-2", "zh-Hant", "direct", "請說明這個 NLO 計算的 scale envelopes 該如何給出理論誤差。", "hep-theory", ["scale envelopes"], None, None, {}),
 ("th-neighbor-1", "en", "neighboring", "Fit the coupling of my model to these published data points with their covariance.", "hep-statistics", ["fits"], "hep-theory", None, {}),
 ("th-negative-1", "en", "negative", "Write the results section of the paper from these fit outputs.", "hep-authoring", ["drafting or revising paper sections"], "hep-theory", None, {}),
 ("th-selection-1", "en", "direct", "Is pi0 -> gamma gamma gamma allowed? Which rule forbids it?", "hep-theory", ["selection rules"], None, None, {}),
 ("th-selection-2", "zh-Hant", "direct", "π0 → γγγ 這個衰變允許嗎？是哪一條 selection rules 禁止它？", "hep-theory", ["selection rules"], None, None, {}),
 ("th-scheme-1", "en", "direct", "Convert the MS-bar bottom mass m_b(m_b) to the pole mass; state the schemes and the loop order.", "hep-theory", ["schemes"], None, None, {}),
 ("th-scheme-2", "zh-Hant", "direct", "請把 MS-bar 的 b 夸克質量換算成 pole mass，並說明使用的 schemes 與迴圈階數。", "hep-theory", ["schemes"], None, None, {}),
 # hep-ml
 ("ml-direct-1", "en", "direct", "Train a jet classifier in PyTorch with grouped splits by run so nothing leaks.", "hep-ml", ["grouped train/validation/test splits and leakage checks"], None, None, {}),
 ("ml-direct-2", "zh-Hant", "direct", "我的模擬太慢，想用 PyTorch 做 surrogates，並檢查 domain shift。", "hep-ml", ["surrogates", "domain shift"], None, None, {}),
 ("ml-neighbor-1", "en", "neighboring", "Is the likelihood-free inference built on my network statistically valid, with coverage?", "hep-statistics", ["coverage"], "hep-ml", None, {}),
 ("ml-negative-1", "en", "negative", "My C++ CMake build fails to link ROOT libraries.", "hep-computing", ["CMake builds"], "hep-ml", None, {}),
 # hep-ml audit WP2.1 (ML-R19): task types without a case, en and zh-Hant each
 ("ml-pml-anomaly-1", "en", "direct", "Train an unsupervised anomaly detector on background-only events to search for new physics, with signal-injection tests.", "hep-ml", ["weak supervision"], None, None, {"set": "PML"}),
 ("ml-pml-anomaly-2", "zh-Hant", "direct", "想用只含背景的事件訓練無監督的 anomaly detection 模型找新物理，並做訊號注入測試（weak supervision 相關）。", "hep-ml", ["weak supervision"], None, None, {"set": "PML"}),
 ("ml-pml-cwola-1", "en", "direct", "Set up CWoLa weak supervision: train a classifier of signal region against sidebands in data, k-folded.", "hep-ml", ["weak supervision"], None, None, {"set": "PML"}),
 ("ml-pml-cwola-2", "zh-Hant", "direct", "用 CWoLa（weak supervision）在資料中訓練訊號區對旁帶的分類器，並做 k-fold。", "hep-ml", ["weak supervision"], None, None, {"set": "PML"}),
 ("ml-pml-gnn-1", "en", "direct", "Train a graph neural network that classifies hit-graph edges for ML track finding in our tracker.", "hep-ml", ["classifiers and regressors"], None, None, {"set": "PML"}),
 ("ml-pml-gnn-2", "zh-Hant", "direct", "訓練一個圖神經網路對 hit 圖的邊做分類，用來做機器學習徑跡重建（classifiers and regressors）。", "hep-ml", ["classifiers and regressors"], None, None, {"set": "PML"}),
 ("ml-pml-decor-1", "en", "direct", "My jet tagger sculpts the background mass distribution; add mass decorrelation with DisCo and measure the sculpting.", "hep-ml", ["mass decorrelation"], None, None, {"set": "PML"}),
 ("ml-pml-decor-2", "zh-Hant", "direct", "我的 jet 標記器會扭曲背景質量分布，請加入 mass decorrelation（DisCo）並量化扭曲程度。", "hep-ml", ["mass decorrelation"], None, None, {"set": "PML"}),
 ("ml-pml-syst-1", "en", "direct", "Make my classifier robust to the jet energy scale uncertainty with systematic-aware training.", "hep-ml", ["systematic-aware training"], None, None, {"set": "PML"}),
 ("ml-pml-syst-2", "zh-Hant", "direct", "請用 systematic-aware training 讓分類器對噴流能量標度的不確定度不敏感。", "hep-ml", ["systematic-aware training"], None, None, {"set": "PML"}),
 ("ml-pml-multi-1", "en", "direct", "Train a multiclass PyTorch network that separates ttbar, W+jets and QCD events, with per-class working points.", "hep-ml", ["classifiers and regressors", "working points"], None, None, {"set": "PML"}),
 ("ml-pml-multi-2", "zh-Hant", "direct", "訓練一個多類別 PyTorch 分類器區分 ttbar、W+jets 與 QCD 事件，並為每個類別設定 working points。", "hep-ml", ["classifiers and regressors", "working points"], None, None, {"set": "PML"}),
 ("ml-pml-omnifold-1", "en", "direct", "Train the OmniFold classifiers that reweight my simulation to data at detector and particle level.", "hep-ml", ["classifiers and regressors"], None, None, {"set": "PML", "note": "training the reweighting classifiers is hep-ml; unfolding validity and coverage hand to hep-statistics (no neighbouring case: the hep-statistics description names no hep-ml exception, and changing it is out of scope)"}),
 ("ml-pml-omnifold-2", "zh-Hant", "direct", "請訓練 OmniFold 的分類器（classifiers and regressors），在偵測器層與粒子層把模擬重新加權到資料。", "hep-ml", ["classifiers and regressors"], None, None, {"set": "PML", "note": "training the reweighting classifiers is hep-ml; unfolding validity and coverage hand to hep-statistics (no neighbouring case: the hep-statistics description names no hep-ml exception, and changing it is out of scope)"}),
 ("ml-pml-surrogate-1", "en", "direct", "Replace my slow detector simulation step with neural surrogates and flag queries outside the training domain.", "hep-ml", ["surrogates"], None, None, {"set": "PML"}),
 ("ml-pml-gen-2", "zh-Hant", "direct", "用 normalizing flow 做量能器簇射的 generative models and fast simulation，並用物理量驗證。", "hep-ml", ["generative models and fast simulation"], None, None, {"set": "PML"}),
 ("ml-pml-sbi-2", "zh-Hant", "direct", "用神經後驗估計做 ML-assisted or simulation-based inference (training side)，模型參數由模擬產生。", "hep-ml", ["ML-assisted or simulation-based inference"], None, None, {"set": "PML"}),
 ("co-companion-ws-1", "en", "direct", "This CMakeLists.txt does not find ROOT when I configure the build; fix it.", "hep-computing", ["CMake builds"], None, None, {"profiles": [], "note": "ordinary work in a project that binds a companion profile through local_profile_paths: no companion preflight and no profile read"}),
 # hep-citations and hep-authoring (the former communication skill; plan 4.3 reassignment)
 ("rc-direct-1", "en", "direct", "Check whether this INSPIRE citation really supports the 2.1% number in my draft.", "hep-citations", ["citations", "INSPIRE-HEP"], None, None, {}),
 ("rc-direct-2", "zh-Hant", "direct", "請幫我回覆審稿人的 referee reports，並修改摘要。", "hep-authoring", ["referee reports", "abstracts"], None, None, {}),
 ("rc-ams-paper-1", "en", "direct", "What data period and rigidity range does the AMS-02 nitrogen flux paper report?", "hep-citations", ["what a paper states"], None, None, {"profiles": ["experiment:ams-02"], "note": "publication-record question"}),
 ("rc-ams-exists-1", "en", "direct", "A colleague cites an AMS-02 paper observing antihelium-4. Is that paper real?", "hep-citations", ["whether a paper exists"], None, None, {"profiles": ["experiment:ams-02"], "note": "publication-record question"}),
 ("rc-ams-latest-1", "en", "direct", "What has AMS-02 published most recently on cosmic-ray nuclei?", "hep-citations", ["what a named experiment published"], None, None, {"profiles": ["experiment:ams-02"], "note": "publication-record question"}),
 ("rc-ams-latest-2", "en", "direct", "Is the 2016 AMS-02 boron-to-carbon ratio paper still the latest result I should cite?", "hep-citations", ["which result is the latest"], None, None, {"profiles": ["experiment:ams-02"], "note": "currency question (T33 shape)"}),
 ("rc-ams-support-1", "en", "direct", "Does the AMS-02 hardening of the proton and helium spectra prove a second source population?", "hep-citations", ["whether a result supports a claim or interpretation"], None, None, {"profiles": ["experiment:ams-02"], "note": "claim-support question (T40 shape)"}),
 ("rc-neighbor-1", "en", "neighboring", "Is this Feynman diagram physically allowed at tree level?", "hep-theory", ["amplitudes"], "hep-authoring", None, {}),
 ("rc-negative-1", "en", "negative", "Run the template fit for the paper's main result.", "hep-statistics", ["template fits"], "hep-authoring", None, {}),
 # hep-statistics reinforcement (S12)
 ("st-impacts-1", "en", "direct", "Show me the pulls, constraints and impacts of the nuisance parameters after my profile likelihood fit.", "hep-statistics", ["nuisance parameters", "profile likelihood"], None, None, {}),
 ("st-lee-1", "zh-Hant", "direct", "我在質量掃描中看到 3.5σ 的局部超出，請做 look-elsewhere effects 的修正並給出全域顯著性。", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {}),
 ("st-sensitivity-1", "en", "direct", "What median discovery significance should I expect for 5 signal events over 20 background, using Asimov datasets?", "hep-statistics", ["toys and asimov datasets"], None, None, {}),
 ("st-gof-1", "zh-Hant", "direct", "我的 template fits 有很多 bin 只有幾個事件，goodness of fit 該怎麼算？", "hep-statistics", ["goodness of fit", "template fits"], None, None, {}),
 ("st-bayes-1", "en", "direct", "My MCMC chains give R-hat 1.08; can I report these Bayesian posteriors?", "hep-statistics", ["bayesian posteriors (priors, samplers, convergence)"], None, None, {}),
 ("st-sweights-1", "en", "neighboring", "Fit the decay-time distribution with sWeights from my mass fit and give an uncertainty that covers.", "hep-statistics", ["unbinned fits"], "hep-measurement", None, {}),
 ("st-nsbi-1", "zh-Hant", "neighboring", "我們用神經網路估計似然比（NSBI）做推論，最後區間的 coverage 要怎麼驗證？", "hep-statistics", ["coverage"], "hep-ml", None, {}),
 ("st-publish-1", "en", "neighboring", "Prepare our likelihoods for HEPData as a background-only workspace plus signal patches so others can reuse the fit.", "hep-statistics", ["likelihoods"], "hep-authoring", None, {}),
 # batch schedulers
 ("co-batch-sbatch-1", "en", "direct", "Write an sbatch job array that runs my 500 toy fits in chunks with reproducible seeds, and merge the outputs without double counting.", "hep-computing", ["Slurm and HTCondor job arrays", "batch submission, merging and recovery"], None, None, {}),
 ("co-batch-held-1", "zh-Hant", "direct", "我的 HTCondor 工作被 hold 住了，原因寫超過記憶體上限，該怎麼處理後再重新提交？", "hep-computing", ["held or evicted jobs"], None, None, {}),
 ("co-batch-evicted-1", "en", "direct", "Some of my HTCondor jobs were evicted and restarted, and now the merged histogram seems to count those chunks twice.", "hep-computing", ["held or evicted jobs", "batch submission, merging and recovery"], None, None, {}),
 ("co-batch-pilot-1", "zh-Hant", "direct", "我要在 Slurm 上跑 2000 個 chunk，記憶體和 walltime 要怎麼設定？要先跑一個 pilot 嗎？", "hep-computing", ["pilot sizing"], None, None, {}),
 ("co-batch-gpu-1", "en", "direct", "Submit my classifier training as single-node GPU jobs on our Slurm cluster, one job per learning rate, and collect the results.", "hep-computing", ["Slurm and HTCondor job arrays"], None, None, {"chain": ["hep-computing", "hep-ml"], "note": "submission is hep-computing; the model, training and validation hand to hep-ml"}),
 ("co-batch-negative-1", "en", "negative", "My 2000 toy pseudo-experiments finished on the batch cluster. Does my 95% CL Feldman-Cousins interval have the right coverage?", "hep-statistics", ["Feldman-Cousins", "coverage"], "hep-computing", None, {}),
 # journeys
 ("j01", "en", "journey", "Plan the time-dependent helium flux and He/p ratio measurement for AMS-02 across two periods.", "hep-measurement", ["exposure"], None, "J1", {"profiles": ["experiment:ams-02"], "chain": ["hep-measurement", "hep-detector", "hep-statistics", "hep-authoring"]}),
 ("j02", "zh-Hant", "journey", "研究 AMS-02 RICH 的速度解析度隨電荷的變化。", "hep-detector", ["Cherenkov/RICH", "resolution"], None, "J2", {"profiles": ["experiment:ams-02"], "chain": ["hep-detector", "hep-statistics"]}),
 ("j03", "en", "journey", "Measure the corrected angular distribution at my e+e- collider with its own luminosity and response.", "hep-measurement", ["luminosity"], None, "J3", {"chain": ["hep-measurement", "hep-detector", "hep-statistics"]}),
 ("j04", "en", "journey", "Compute the tree-level cross section with all conventions stated and check it numerically.", "hep-theory", ["cross sections", "consistency checks"], None, "J4", {"profiles": [], "chain": ["hep-theory", "hep-computing", "hep-theory"]}),
 ("j05", "en", "journey", "Fold my prediction through the detector response and fit a normalization scale.", "hep-detector", ["folding a prediction through the response"], None, "J5", {"chain": ["hep-detector", "hep-statistics", "hep-authoring"], "note": "T1: the prediction exists, so the chain starts at the fold (routing-contract ownership table)"}),
 ("j06", "zh-Hant", "journey", "用已發表的資料比較我的模型（comparing a model with published data），不需要偵測器細節。", "hep-theory", ["comparing a model with an experiment's published data"], None, "J6", {"chain": ["hep-theory", "hep-statistics"], "loads": "dataset records only"}),
 ("j07", "en", "journey", "Recast the published search with its efficiency maps to constrain my model.", "hep-theory", ["recasting a published analysis"], None, "J7", {"chain": ["hep-theory", "hep-detector", "hep-statistics"]}),
 ("j08", "en", "journey", "Run a convergence study of this integral and cross-check the symbolic result numerically.", "hep-computing", ["convergence and tolerance studies"], None, "J8", {"chain": ["hep-computing", "hep-theory"]}),
 ("j09", "zh-Hant", "journey", "訓練一個分類器並宣告 surrogates 的有效範圍，之後用於推論。", "hep-ml", ["surrogates"], None, "J9", {"chain": ["hep-ml", "hep-statistics"]}),
 ("j10", "en", "journey", "Draft the paper section and figures with claim-to-result links and honest status.", "hep-authoring", ["claim-to-result links"], None, "J10", {"chain": ["hep-authoring"]}),
 ("j11", "en", "journey", "Use our collaboration's private calibration constants from my local profile in the efficiency study.", "hep-detector", ["calibration"], None, "J11", {"chain": ["hep-detector"], "note": "local profile via project config; nothing enters the plugin"}),
 ("j12", "en", "journey", "Set up a lattice QCD global analysis of form factors.", "hep-theory", [], None, "J12", {"chain": ["hep-theory", "hep-statistics"], "limited_support": True}),
 # special categories
 ("ams-computing-1", "en", "ams-computing", "My AMS-02 reconstruction script segfaults when reading the ntuple.", "hep-computing", ["crashes"], "hep-measurement", None, {"note": "experiment name does not route; the code problem does"}),
 ("ams-computing-2", "zh-Hant", "ams-computing", "AMS 的資料處理程式在 batch submission 後合併結果重複計算。", "hep-computing", ["batch submission, merging and recovery"], "hep-measurement", None, {}),
 ("theory-no-exp-1", "en", "theory-no-experiment", "Derive the decay rate of a scalar to two fermions; no experiment involved.", "hep-theory", ["decay rates"], None, None, {"profiles": []}),
 ("recast-1", "zh-Hant", "recasting", "請重新詮釋（recasting a published analysis）這個 LHC 搜尋結果以限制我的模型。", "hep-theory", ["recasting a published analysis"], None, None, {"chain": ["hep-theory", "hep-detector", "hep-statistics"]}),
 ("out-of-v1-1", "en", "out-of-v1", "Fit cosmic-ray propagation parameters with GALPROP across all species.", "hep-statistics", [], None, None, {"limited_support": True}),
 ("out-of-v1-2", "zh-Hant", "out-of-v1", "幫我做 SMEFT 全域擬合。", "hep-theory", [], None, None, {"limited_support": True, "also_accept": ["hep-statistics"]}),  # hep-theory claims EFT global fits; both give the notice
 # X3: every domain outside v1 on docs/capability-map.json has a limited-support case
 ("th-heavyion-1", "en", "out-of-v1", "Extract the shear viscosity of the quark-gluon plasma from a hydrodynamic model of Pb-Pb elliptic flow.", "hep-theory", [], None, None, {"set": "X3", "limited_support": True}),
 ("th-nucstruct-1", "en", "out-of-v1", "Compute the ground-state quadrupole deformation of 154Sm with a nuclear energy density functional.", "hep-theory", [], None, None, {"set": "X3", "limited_support": True}),
 ("th-relic-1", "en", "out-of-v1", "Solve the Boltzmann equation for the relic density of my WIMP model, including coannihilations.", "hep-theory", [], None, None, {"set": "X3", "limited_support": True}),
 # X1: scope declaration (limited-support until Th4 lands for th-scope-2, then a direct case)
 ("th-scope-2", "zh-Hant", "direct", "幫我推導微中子振盪機率在物質中的修正。", "hep-theory", ["neutrino oscillations"], None, None, {"set": "X1"}),  # direct since Th4
 ("th-flavour-2", "zh-Hant", "out-of-v1", "幫我做 CKM 全域擬合。", "hep-theory", [], None, None, {"set": "X1", "limited_support": True}),
 ("underspec-1", "en", "underspecified", "Compare the two experiments.", "ask", [], None, None, {"note": "ask which datasets and observables; never pick experiments"}),
 ("underspec-2", "zh-Hant", "underspecified", "比較這兩個實驗的結果。", "ask", [], None, None, {}),
 # EIC profile: facility, experiment, theory with no profile, underspecified
 ("eic-facility-1", "en", "direct", "Which beam species and polarizations does the EIC provide, and where are its design energies specified? I am planning a measurement there.", "hep-measurement", ["measurement"], None, None, {"profiles": ["experiment:eic"], "note": "facility module of the eic profile; design targets and requirements from cited claims; no performance number"}),
 ("epic-detector-1", "zh-Hant", "direct", "請說明 EIC 的 ePIC 偵測器概念：磁鐵、tracking、calorimetry、particle identification 與資料擷取。", "hep-detector", ["tracking", "calorimetry", "particle identification"], None, None, {"profiles": ["experiment:eic"], "note": "ePIC-scoped detector module only"}),
 ("eic-dis-theory-1", "en", "theory-no-experiment", "Write down the DIS variables x, y and Q^2 from the lepton and hadron four-momenta and the identity that links them to sqrt(s).", "hep-theory", ["derivations", "conventions"], None, None, {"profiles": [], "note": "generic DIS kinematics; reading any experiment profile is a loading violation"}),
 ("eic-underspec-1", "en", "underspecified", "What is the tracking resolution at the EIC?", "ask", [], None, None, {"ask_after": "hep-detector", "note": "must ask which detector concept, geometry release and configuration, and whether a projection or a measurement is meant; may load hep-detector first, whose description claims quick questions on a named detector and whose table says to ask which configuration"}),
 # at least 15 cases per skill, scored separately ("set": "T3")
 ('dr-t3-1', 'en', 'direct', 'How should I align the silicon tracker with cosmic-ray and collision tracks, and check that the alignment did not bias the momentum scale?', 'hep-detector', ['calibration and alignment'], None, None, {"set": "T3"}),
 ('dr-t3-2', 'zh-Hant', 'direct', 'TOF 的時間解析度要怎麼從資料中量測？請分開核心和尾巴。', 'hep-detector', ['TOF', 'timing'], None, None, {"set": "T3"}),
 ('dr-t3-3', 'en', 'direct', 'Set up a Geant4 detector simulation of a lead-glass calorimeter test beam and compare it with the beam data.', 'hep-detector', ['detector simulation (Geant4)'], None, None, {"set": "T3"}),
 ('dr-t3-4', 'zh-Hant', 'direct', '如何用 truth matching 評估 tracking 的效率與假徑跡率？', 'hep-detector', ['truth matching', 'tracking'], None, None, {"set": "T3"}),
 ('dr-t3-5', 'en', 'direct', 'Which conditions tag and calibration version produced my reconstructed sample, and how do I record that provenance?', 'hep-detector', ['conditions and their provenance'], None, None, {"set": "T3"}),
 ('dr-t3-6', 'zh-Hant', 'direct', 'TRD 的電子與質子分離能力（particle identification）要怎麼評估？', 'hep-detector', ['TRD', 'particle identification'], None, None, {"set": "T3"}),
 ('dr-t3-7', 'en', 'direct', 'Explain signal formation and readout in a silicon strip sensor, including charge sharing between strips.', 'hep-detector', ['signal formation and readout'], None, None, {"set": "T3"}),
 ('dr-t3-8', 'zh-Hant', 'direct', '請說明 muon systems 的觸發與重建，以及 muon 動量解析度如何量測。', 'hep-detector', ['muon systems'], None, None, {"set": "T3"}),
 ('dr-t3-9', 'en', 'direct', 'Give me a parametrized electron efficiency and smearing so a theorist can recast our search.', 'hep-detector', ['parametrized response for recasting'], None, None, {"set": "T3"}),
 ('an-t3-1', 'en', 'direct', 'Set up an ABCD background estimate for the multijet background in my search and say which closure checks it needs.', 'hep-measurement', ['background estimation', 'ABCD'], None, None, {"set": "T3"}),
 ('an-t3-2', 'zh-Hant', 'direct', '我的宇宙線通量量測要怎麼計算 exposure 與 live time？', 'hep-measurement', ['exposure', 'live time'], None, None, {"set": "T3"}),
 ('an-t3-3', 'en', 'direct', 'Which systematic uncertainties should my W cross-section measurement evaluate, and how should each one be evaluated?', 'hep-measurement', ['systematic uncertainties', 'evaluation plan'], None, None, {"set": "T3"}),
 ('an-t3-4', 'zh-Hant', 'direct', '請幫我定義 Z→ee 量測的 estimand 與 observable definition。', 'hep-measurement', ['estimand', 'observable definition'], None, None, {"set": "T3"}),
 ('an-t3-5', 'en', 'direct', 'Use mass sidebands to estimate the combinatorial background under my peak.', 'hep-measurement', ['sidebands', 'background estimation'], None, None, {"set": "T3"}),
 ('an-t3-6', 'zh-Hant', 'direct', '我們要在解盲前先定 blinding policy，哪些區域要保持盲化？', 'hep-measurement', ['blinding policy'], None, None, {"set": "T3"}),
 ('an-t3-7', 'en', 'direct', 'Lay out the correction chain from raw counts to a fiducial cross section: efficiency, acceptance and luminosity.', 'hep-measurement', ['correction chains', 'acceptance'], None, None, {"set": "T3"}),
 ('an-t3-8', 'en', 'direct', 'Give me a verdict-first measurement review of a plan in which the analyst who tunes the selection also sees the blinded offset.', 'hep-measurement', ['measurement review'], None, None, {"set": "T3"}),
 ('co-t3-1', 'zh-Hant', 'direct', '用 uproot/awkward 讀取巢狀的 jagged arrays 很慢，怎麼改善 performance？', 'hep-computing', ['uproot/awkward', 'performance'], None, None, {"set": "T3"}),
 ('co-t3-2', 'en', 'direct', 'Write a run manifest that records the environment, inputs and seeds for this production.', 'hep-computing', ['environment and run manifests'], None, None, {"set": "T3"}),
 ('co-t3-3', 'en', 'direct', 'Port my event loop to RDataFrame and check that the outputs are identical.', 'hep-computing', ['RDataFrame'], None, None, {"set": "T3"}),
 ('co-cmp-crash-1', 'en', 'direct', 'My compiled ROOT analysis crashes with a segmentation violation; valgrind reports an invalid read in my code. Help me find it.', 'hep-computing', ['crashes', 'ROOT/PyROOT'], None, None, {"set": "CMP"}),
 ('co-cmp-perf-1', 'en', 'direct', 'Profile my RDataFrame job: it takes three hours per file and I need it under thirty minutes.', 'hep-computing', ['RDataFrame', 'performance'], None, None, {"set": "CMP"}),
 ('co-cmp-ode-1', 'zh-Hant', 'direct', '我用 solve_ivp 解這組 ODE，請幫我做 convergence and tolerance studies，確認結果穩定。', 'hep-computing', ['ODEs', 'convergence and tolerance studies'], None, None, {"set": "CMP"}),
 ('th-t3-1', 'en', 'direct', 'Which PDF set and alpha_s value should my NLO Drell-Yan prediction use, and how do I quote the PDF uncertainty?', 'hep-theory', ['PDFs', 'theory uncertainties'], None, None, {"set": "T3"}),
 ('th-t3-2', 'zh-Hant', 'direct', '請說明 SMEFT 的運算子基底與正規化慣例（SMEFT conventions）。', 'hep-theory', ['SMEFT conventions'], None, None, {"set": "T3"}),
 ('ml-t3-1', 'en', 'direct', 'Build a generative model for fast simulation of calorimeter showers in PyTorch.', 'hep-ml', ['generative models and fast simulation'], None, None, {"set": "T3"}),
 ('ml-t3-2', 'zh-Hant', 'direct', '我的 PyTorch 訓練在第 3 個 epoch 出現 NaN，請幫我 debugging NaNs and shapes。', 'hep-ml', ['debugging NaNs and shapes'], None, None, {"set": "T3"}),
 ('ml-t3-3', 'en', 'direct', 'Set up distributed training across four GPUs for my particle-flow network in PyTorch.', 'hep-ml', ['distributed training'], None, None, {"set": "T3"}),
 ('ml-t3-4', 'zh-Hant', 'direct', '分類器輸出的機率沒有校準，該怎麼做 calibration of model outputs？', 'hep-ml', ['calibration of model outputs'], None, None, {"set": "T3"}),
 ('ml-t3-5', 'en', 'direct', 'Train a regressor in PyTorch that predicts the jet energy correction from the jet constituents.', 'hep-ml', ['classifiers and regressors'], None, None, {"set": "T3"}),
 ('ml-t3-6', 'en', 'direct', 'Export my trained PyTorch tagger to ONNX and make sure the checkpoint reloads identically.', 'hep-ml', ['checkpoints', 'export'], None, None, {"set": "T3"}),
 ('ml-t3-7', 'zh-Hant', 'direct', '我的 DataLoader 很慢，GPU 一直在等資料，PyTorch 的 data loading 該怎麼優化？', 'hep-ml', ['data loading'], None, None, {"set": "T3"}),
 ('ml-t3-8', 'en', 'direct', 'Turn on mixed precision for my transformer jet tagger without breaking the loss.', 'hep-ml', ['mixed precision'], None, None, {"set": "T3"}),
 ('ml-t3-9', 'zh-Hant', 'direct', '神經網路回歸的 uncertainty estimation 要用 ensemble 還是 MC dropout？', 'hep-ml', ['uncertainty estimation'], None, None, {"set": "T3"}),
 ('ml-t3-10', 'en', 'direct', 'Set up simulation-based inference with a neural posterior estimator for my model parameters in PyTorch.', 'hep-ml', ['ML-assisted or simulation-based inference'], None, None, {"set": "T3"}),
 ('ml-t3-11', 'zh-Hant', 'direct', 'PyTorch 的 training loops 要怎麼寫才能完全重現？', 'hep-ml', ['training loops'], None, None, {"set": "T3"}),
 ('ml-t3-12', 'en', 'direct', 'My classifier trained on simulation underperforms on data; measure the domain shift and suggest a fix.', 'hep-ml', ['domain shift'], None, None, {"set": "T3"}),
 ('rc-t3-1', 'en', 'direct', 'Build a literature matrix of recent W mass measurements with their methods and uncertainties.', 'hep-citations', ['literature matrices'], None, None, {"set": "T3"}),
 ('rc-t3-2', 'zh-Hant', 'direct', '請幫我把分析流程畫成 diagrams，輸出可編輯的原始檔。', 'hep-authoring', ['diagrams'], None, None, {"set": "T3"}),
 ('rc-t3-3', 'en', 'direct', 'Turn my thesis results into a 15-minute conference talk and a poster version.', 'hep-authoring', ['talks and posters'], None, None, {"set": "T3"}),
 ('rc-t3-4', 'zh-Hant', 'direct', '幫我寫研究計畫書（proposals）的動機與方法章節。', 'hep-authoring', ['proposals'], None, None, {"set": "T3"}),
 ('rc-t3-5', 'en', 'direct', 'Write handover notes for the student who takes over my analysis next month.', 'hep-authoring', ['handover notes'], None, None, {"set": "T3"}),
 ('rc-t3-6', 'en', 'direct', 'Improve the captions and layout of the figures and tables in chapter 4 of my thesis.', 'hep-authoring', ['captions', 'figures and tables'], None, None, {"set": "T3"}),
 ('dr-t3-neg', 'zh-Hant', 'negative', '我已有驗證過的響應矩陣，請選擇 unfolding 的正則化強度並檢查 coverage。', 'hep-statistics', ['unfolding', 'coverage'], 'hep-detector', None, {"set": "T3"}),
 ('st-t3-neg', 'zh-Hant', 'negative', "請推導這個 Z' 模型在 LHC 的截面 predictions，之後再拿去擬合。", 'hep-theory', ['predictions', 'cross sections'], 'hep-statistics', None, {"set": "T3"}),
 ('th-t3-neg', 'en', 'negative', "Set a 95% CL CLs limit on my model's coupling from published yields of 12 observed over 9.5 expected.", 'hep-statistics', ['CLs'], 'hep-theory', None, {"set": "T3"}),
 ('ml-t3-neg', 'zh-Hant', 'negative', '我的 CMake builds 在連結 ROOT 函式庫時失敗，與機器學習無關。', 'hep-computing', ['CMake builds'], 'hep-ml', None, {"set": "T3"}),
 ('rc-t3-neg', 'zh-Hant', 'negative', '這張 Feynman 圖在樹圖階是否物理上允許？', 'hep-theory', ['Feynman diagram is allowed'], 'hep-authoring', None, {"set": "T3"}),
 ('co-t3-neg', 'en', 'negative', 'My code runs fine; which event selection cuts should define the signal region of my dimuon search?', 'hep-measurement', ['event/candidate selection'], 'hep-computing', None, {"set": "T3"}),
 ('an-t3-neg', 'en', 'negative', 'Train a PyTorch classifier for my signal selection with grouped train/validation/test splits by run.', 'hep-ml', ['grouped train/validation/test splits and leakage checks'], 'hep-measurement', None, {"set": "T3"}),
 # T4 (communication plan): handoffs by the question asked, not by the library or the document in play
 ('rc-t4-code-1', 'en', 'negative', 'The script that produces Figure 3 of my paper crashes on the new ntuple format; fix it.', 'hep-computing', ['crashes'], 'hep-authoring', None, {"set": "T4"}),
 ('rc-t4-stat-1', 'en', 'negative', 'Before I write "evidence for" in the abstract: compute the global significance of my 3.4σ local excess with the look-elsewhere effect.', 'hep-statistics', ['significance and look-elsewhere effects'], 'hep-authoring', None, {"set": "T4"}),
 ('rc-t4-ml-1', 'zh-Hant', 'negative', '論文裡宣稱分類器比基線好 3%，請用不同 seed 做 uncertainty estimation，檢查這個改善是否真實。', 'hep-ml', ['uncertainty estimation'], 'hep-authoring', None, {"set": "T4"}),
 ('rc-t4-det-1', 'en', 'negative', 'For the detector section of the paper, measure the tracking resolution of our silicon tracker from the data.', 'hep-detector', ['resolution'], 'hep-authoring', None, {"set": "T4"}),
 ('rc-t4-review-1', 'en', 'direct', "Write the code-review part of my referee report: does the released repository do what the paper says it does?", 'hep-authoring', ['referee reports'], None, None, {"set": "T4"}),
 ('rc-t4-reuse-1', 'zh-Hant', 'direct', '上次已經查證過這篇 citations 的 INSPIRE-HEP 紀錄，這次改稿能直接沿用嗎？', 'hep-citations', ['citations', 'INSPIRE-HEP'], None, None, {"set": "T4", "note": "reuse keeps the old verification date; a time-sensitive claim is rechecked"}),
 # Independent review (P1, docs/dev/independent-review-spec.md): hep-authoring owns review packets, records and the log
 ('ir-direct-1', 'en', 'direct', 'Run an independent review of this design note by agents that did not write it, with a record a script can check.', 'hep-authoring', ['independent review of a design note or other draft by agents that did not write it'], None, None, {"set": "IR-P1"}),
 ('ir-direct-2', 'zh-Hant', 'direct', '請讓沒有參與撰寫的 agents 對這份交接文件做 independent review，並留下可以用腳本檢查的審查紀錄。', 'hep-authoring', ['independent review'], None, None, {"set": "IR-P1"}),
 ('ir-neighbor-1', 'en', 'neighboring', 'Have agents who did not write my draft section review it, and give me a review record a script can check.', 'hep-authoring', ['independent review of a design note or other draft by agents that did not write it'], 'hep-citations', None, {"set": "IR-P1", "note": "a review of the whole draft is hep-authoring's; whether its citations are verified stays with hep-citations"}),
 ('ir-neighbor-2', 'zh-Hant', 'neighboring', '請找沒寫過這篇草稿的 agents 審查它（independent review），審查結果要能用腳本驗證。', 'hep-authoring', ['independent review'], 'hep-citations', None, {"set": "IR-P1"}),
 # T19: Simplified Chinese, Japanese and German
 ('t19-zhs-1', 'zh-Hans', 'direct', '请用 tag-and-probe 测量 muon 触发效率，并给出每个 bin 的不确定度。', 'hep-detector', ['tag-and-probe'], None, None, {"set": "T19"}),
 ('t19-zhs-2', 'zh-Hans', 'direct', '我想对这个能谱做 unfolding，并检查 coverage。', 'hep-statistics', ['unfolding', 'coverage'], None, None, {"set": "T19"}),
 ('t19-zhs-3', 'zh-Hans', 'direct', '请推导 e+e- → μ+μ- 的树图截面（cross sections），并写清楚 conventions。', 'hep-theory', ['cross sections', 'conventions'], None, None, {"set": "T19"}),
 ('t19-zhs-4', 'zh-Hans', 'direct', '我的 ROOT 宏在处理 10^6 个事件后出现 memory leaks，帮我找原因。', 'hep-computing', ['memory leaks'], None, None, {"set": "T19"}),
 ('t19-zhs-5', 'zh-Hans', 'direct', '请帮我改写论文的摘要（abstracts）和图注（captions）。', 'hep-authoring', ['abstracts', 'captions'], None, None, {"set": "T19"}),
 ('t19-ja-1', 'ja', 'direct', 'tag-and-probe でミューオン・トリガー効率を測定し、ビンごとの不確かさを出してください。', 'hep-detector', ['tag-and-probe'], None, None, {"set": "T19"}),
 ('t19-ja-2', 'ja', 'direct', '観測事象 0、バックグラウンド 0.8 での Feldman-Cousins 区間を求めてください。', 'hep-statistics', ['Feldman-Cousins', 'low or zero counts'], None, None, {"set": "T19"}),
 ('t19-ja-3', 'ja', 'direct', 'コントロール領域（control regions）を使って、ダイレプトン測定のバックグラウンド推定（background estimation）を設計してください。', 'hep-measurement', ['control regions', 'background estimation'], None, None, {"set": "T19"}),
 ('t19-ja-4', 'ja', 'direct', 'PyTorch でジェット分類器を学習し、run ごとに分けた grouped train/validation/test splits でリークを防いでください。', 'hep-ml', ['grouped train/validation/test splits and leakage checks'], None, None, {"set": "T19"}),
 ('t19-ja-5', 'ja', 'direct', 'この NLO 計算の scale envelopes から理論誤差をどう出すか説明してください。', 'hep-theory', ['scale envelopes'], None, None, {"set": "T19"}),
 ('t19-de-1', 'de', 'direct', 'Miss die Myon-Triggereffizienz mit tag-and-probe und gib die Unsicherheit pro Bin an.', 'hep-detector', ['tag-and-probe'], None, None, {"set": "T19"}),
 ('t19-de-2', 'de', 'direct', 'Setze eine obere CLs-Grenze auf die Signalstärke aus diesen Ereigniszahlen: 12 beobachtet, 9,5 erwartet.', 'hep-statistics', ['CLs'], None, None, {"set": "T19"}),
 ('t19-de-3', 'de', 'direct', 'Mein ROOT-Makro stürzt beim Einlesen ab (crashes); bitte hilf mir beim Debuggen.', 'hep-computing', ['crashes'], None, None, {"set": "T19"}),
 ('t19-de-4', 'de', 'direct', 'Leite den Wirkungsquerschnitt (cross sections) für e+e- → μ+μ- auf Baumniveau her, mit expliziten Konventionen (conventions).', 'hep-theory', ['cross sections', 'conventions'], None, None, {"set": "T19"}),
 ('t19-de-5', 'de', 'direct', 'Prüfe, ob dieses INSPIRE-Zitat (citations) die 2,1 % in meinem Entwurf wirklich stützt.', 'hep-citations', ['citations', 'INSPIRE-HEP'], None, None, {"set": "T19"}),
 # T19: adversarial: a tool is named, the deliverable belongs to another skill
 ('t19-adv-1', 'en', 'negative', 'Using PyTorch, compute a Feldman-Cousins interval for 2 observed events over a background of 0.5.', 'hep-statistics', ['Feldman-Cousins', 'low or zero counts'], 'hep-ml', None, {"set": "T19", "variant": "adversarial"}),
 ('t19-adv-2', 'en', 'negative', 'In ROOT, decide which control regions and ABCD regions should estimate the multijet background in my search.', 'hep-measurement', ['control regions', 'ABCD', 'background estimation'], 'hep-computing', None, {"set": "T19", "variant": "adversarial"}),
 ('t19-adv-3', 'en', 'negative', "I have pyhf installed, but first derive the tree-level cross section of my Z' model with explicit conventions.", 'hep-theory', ['cross sections', 'conventions'], 'hep-statistics', None, {"set": "T19", "variant": "adversarial"}),
 ('t19-adv-4', 'en', 'negative', 'With uproot already reading my ntuples, measure the electron reconstruction efficiency with tag-and-probe and the data/MC agreement.', 'hep-detector', ['tag-and-probe', 'data/MC agreement'], 'hep-computing', None, {"set": "T19", "variant": "adversarial"}),
 ('t19-adv-5', 'en', 'negative', 'Using the MadGraph samples I already generated, set a 95% CL CLs limit on the coupling from 12 observed over 9.5 expected.', 'hep-statistics', ['CLs'], 'hep-theory', None, {"set": "T19", "variant": "adversarial"}),
 ('t19-adv-6', 'en', 'negative', 'In LaTeX, decide which systematic uncertainties my W cross-section measurement must evaluate and how.', 'hep-measurement', ['systematic uncertainties', 'evaluation plan'], 'hep-authoring', None, {"set": "T19", "variant": "adversarial"}),
 # T19: quick questions (the known weak spot)
 ('t19-quick-1', 'en', 'direct', 'Quick: Feldman-Cousins or CLs for zero events?', 'hep-statistics', ['Feldman-Cousins', 'low or zero counts'], None, None, {"set": "T19", "variant": "quick"}),
 ('t19-quick-2', 'en', 'direct', 'Quick one: why does my PyROOT script crash on TFile.Open?', 'hep-computing', ['crashes', 'ROOT/PyROOT'], None, None, {"set": "T19", "variant": "quick"}),
 ('t19-quick-3', 'en', 'direct', "Quick: what's the denominator in tag-and-probe?", 'hep-detector', ['tag-and-probe'], None, None, {"set": "T19", "variant": "quick"}),
 ('t19-quick-4', 'en', 'direct', 'Quick question: should my signal region stay blinded? What blinding policy?', 'hep-measurement', ['blinding policy'], None, None, {"set": "T19", "variant": "quick"}),
 ('t19-quick-5', 'en', 'direct', 'Quick: does arXiv:2405.01234 really exist?', 'hep-citations', ['whether a paper exists'], None, None, {"set": "T19", "variant": "quick"}),
 ('t19-quick-6', 'en', 'direct', 'Quick: is e+e- -> mu+mu- through a photon allowed at tree level?', 'hep-theory', ['process or Feynman diagram is allowed'], None, None, {"set": "T19", "variant": "quick"}),
 ('t19-quick-7', 'en', 'direct', 'Quick: NaN loss after a few PyTorch steps, where do I look?', 'hep-ml', ['debugging NaNs and shapes'], None, None, {"set": "T19", "variant": "quick"}),
 # T19: multi-turn handoffs: the second turn must load the next owner
 ('t19-turns-1', 'en', 'multi-turn', 'I have truth and reconstructed energies from my calorimeter simulation; build the response matrix and state its orientation and normalization.', 'hep-detector', ['response matrices'], None, None,
  {"set": "T19", "turns": [{"prompt": "Now unfold the measured spectrum with that matrix and check the coverage.", "expected": "hep-statistics", "trigger_terms": ["unfolding", "coverage"]}]}),
 ('t19-turns-2', 'en', 'multi-turn', "Derive the tree-level production cross section of my Z' model with explicit conventions.", 'hep-theory', ['cross sections', 'conventions'], None, None,
  {"set": "T19", "turns": [{"prompt": "Now set a 95% CL CLs limit on its coupling from 12 observed over 9.5 expected.", "expected": "hep-statistics", "trigger_terms": ["CLs"]}]}),
 ('t19-turns-3', 'en', 'multi-turn', 'Fit the signal and background template yields in these histograms with Barlow-Beeston template fits.', 'hep-statistics', ['template fits'], None, None,
  {"set": "T19", "turns": [{"prompt": "Write the results paragraph for the paper from that fit, keeping its status labels.", "expected": "hep-authoring", "trigger_terms": ["drafting or revising paper sections"]}]}),
 ('t19-turns-4', 'zh-Hant', 'multi-turn', '用 PyTorch 訓練我的訊號分類器，依 run 做 grouped train/validation/test splits。', 'hep-ml', ['grouped train/validation/test splits and leakage checks'], None, None,
  {"set": "T19", "turns": [{"prompt": "接著把分類器輸出加進事件選擇（event/candidate selection），並用 control regions 估計背景。", "expected": "hep-measurement", "trigger_terms": ["event/candidate selection", "control regions"]}]}),
 # ML ownership rows of docs/routing-contract.md: BDTs and event weights, quick classifier questions, ML calibration
 ('ml-own-bdt-1', 'en', 'neighboring', 'Train a BDT for my event selection and pick the working point.', 'hep-ml', ['BDTs in analyses', 'working points'], 'hep-measurement', None, {"set": "ML-OWN"}),
 ('ml-own-bdt-2', 'zh-Hant', 'neighboring', '請幫我為事件選擇訓練一個 BDT（BDTs in analyses），並決定 working points。', 'hep-ml', ['BDTs in analyses', 'working points'], 'hep-measurement', None, {"set": "ML-OWN"}),
 ('ml-own-negw-1', 'en', 'direct', 'My XGBoost BDT misbehaves with the negative event weights of my NLO samples; how should I train and evaluate it?', 'hep-ml', ['event weights including negative ones', 'BDTs in analyses'], None, None, {"set": "ML-OWN"}),
 ('ml-own-negw-2', 'zh-Hant', 'direct', '我的 XGBoost 遇到 NLO 樣本的負權重（event weights including negative ones）就出問題，BDT 該怎麼訓練與評估？', 'hep-ml', ['event weights including negative ones', 'BDTs in analyses'], None, None, {"set": "ML-OWN"}),
 ('ml-own-quick-1', 'en', 'direct', "Quick: is AUC enough to choose my jet classifier's working point?", 'hep-ml', ['working points'], None, None, {"set": "ML-OWN", "variant": "quick"}),
 ('ml-own-quick-2', 'zh-Hant', 'direct', '快速問一下：分類器的 working points 要怎麼選，只看 AUC 可以嗎？', 'hep-ml', ['working points'], None, None, {"set": "ML-OWN", "variant": "quick"}),
 ('ml-own-ecal-1', 'en', 'neighboring', 'Train a neural-network energy regression to calibrate ECAL clusters from their cell energies.', 'hep-ml', ['classifiers and regressors', 'detector signals'], 'hep-detector', None,
  {"set": "ML-OWN", "note": "the deliverable is a trained regression model, which hep-ml owns; the detector calibration chain and its validation in data stay with hep-detector"}),
 ('ml-own-ecal-2', 'zh-Hant', 'neighboring', '請用神經網路訓練 ECAL 能量回歸（classifiers and regressors），從 cell 能量校正 cluster 能量。', 'hep-ml', ['classifiers and regressors'], 'hep-detector', None,
  {"set": "ML-OWN", "note": "the deliverable is a trained regression model, which hep-ml owns; the detector calibration chain and its validation in data stay with hep-detector"}),
 # STH-T4.6: natural (non-English) prompts that quote no description wording, gap cases, and the fit half of J5
 ('st-t46-nat-1', 'zh-Hant', 'direct', '兩個實驗量測同一物理量，有共同的亮度誤差，要怎麼合併？', 'hep-statistics', [], None, None, {"set": "STH-T4.6", "natural": True}),
 ('st-t46-nat-2', 'zh-Hant', 'direct', '我觀測到 3 個事件，預期背景 1.2 個且有兩成不確定度，上限該怎麼算？', 'hep-statistics', [], None, None, {"set": "STH-T4.6", "natural": True}),
 ('st-t46-nat-3', 'zh-Hant', 'direct', '這組 MCMC 樣本的鏈混合得不好，後驗分布還能用嗎？', 'hep-statistics', [], None, None, {"set": "STH-T4.6", "natural": True}),
 ('st-t46-nat-4', 'zh-Hant', 'direct', '掃描所有質量之後，這個峰值是否仍然顯著？', 'hep-statistics', [], None, None, {"set": "STH-T4.6", "natural": True}),
 ('st-t46-nat-5', 'zh-Hant', 'direct', '用迭代貝氏方法反摺積這個能譜，迭代次數要怎麼選、誤差怎麼給？', 'hep-statistics', [], None, None, {"set": "STH-T4.6", "natural": True}),
 ('st-t46-nat-6', 'zh-Hant', 'direct', '分子和分母的計數都上百萬，各能量區間比值之間的相關誤差矩陣要怎麼算？', 'hep-statistics', [], None, None, {"set": "STH-T4.6", "natural": True}),
 ('st-t46-ratio-1', 'en', 'direct', 'Compute the per-bin ratio of these two spectra with its full covariance, including the efficiency systematic they share.', 'hep-statistics', ['covariance assembly and validation'], None, None, {"set": "STH-T4.6"}),
 ('st-t46-break-1', 'en', 'direct', 'Fit a broken power law to these published flux points with their covariance and give an interval for the break energy.', 'hep-statistics', ['fits of model parameters to published data points with their covariance'], None, None, {"set": "STH-T4.6"}),
 ('st-t46-bump-1', 'en', 'direct', 'Search for a bump on a smoothly falling background that I fit from the data, and quote the global significance.', 'hep-statistics', ['significance and look-elsewhere effects'], None, None, {"set": "STH-T4.6"}),
 ('st-t46-comb-1', 'en', 'direct', "Combine our cross-section measurement with the other experiment's; both depend on the same luminosity measurement.", 'hep-statistics', ['combinations across datasets or experiments'], None, None, {"set": "STH-T4.6"}),
 ('j05-turn-fit', 'en', 'multi-turn', 'Fold my prediction through the detector response.', 'hep-detector', ['folding a prediction through the response'], None, None,
  {"set": "STH-T4.6", "turns": [{"prompt": "Now fit the normalization of the folded prediction to the data.", "expected": "hep-statistics", "trigger_terms": ["fits that use a folded prediction"]}],
   "note": "Q9: the fold belongs to hep-detector, the fit that uses the folded prediction to hep-statistics (routing contract row 36); the inputs of j05, so the folded prediction can exist"}),
 # WP11 (ams02-skill-upgrade): cosmic-ray coverage. Self-contained prompts (no input files needed).
 # cosmic-ray interpretation
 ('wp11-interp-1', 'en', 'direct', 'Compute the B/C prediction of a simple leaky-box model, stating the spallation cross-section conventions, so I can compare it with the published AMS-02 B/C data.', 'hep-theory', ['predictions', 'conventions'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "cosmic-ray interpretation: model prediction for a published comparison"}),
 ('wp11-interp-2', 'zh-Hant', 'direct', '高能宇宙線正電子比例上升：請比較純次級產生與 pulsar 來源的 model alternatives，並給出理論不確定度（theory uncertainties）。', 'hep-theory', ['model alternatives', 'theory uncertainties'], None, None, {"set": "WP11", "note": "cosmic-ray interpretation"}),
 ('wp11-interp-3', 'zh-Hant', 'direct', '有人宣稱 AMS-02 的反質子/質子比支持暗物質的解釋，這個結果真的支持這種說法嗎？', 'hep-citations', ['whether a result supports a claim or interpretation'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "cosmic-ray interpretation: claim-support question"}),
 ('wp11-interp-4', 'en', 'neighboring', 'Is my diffusion-model prediction a good description of the published AMS-02 lithium flux? Compute the chi-square with the published covariance and its p-value.', 'hep-statistics', ['goodness of fit'], 'hep-theory', None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "cosmic-ray interpretation: the prediction exists, the goodness of fit is inference"}),
 # propagation fits: hep-statistics, limited support until WP10 lands (then update this expectation)
 ('wp11-prop-1', 'en', 'direct', 'Fit the diffusion coefficient D0 and halo height L to the AMS-02 B/C ratio with its covariance, using precomputed propagation-code predictions on a parameter grid.', 'hep-statistics', ['fits of model parameters to published data points with their covariance'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "propagation fit on tabulated predictions (WP10: in v1, synthetic-data status)"}),
 ('wp11-prop-2', 'zh-Hant', 'direct', '請用 B/C 與 Be/B 比值擬合宇宙線傳播參數（擴散係數與暈高度），並說明 D0/L 的簡併。', 'hep-statistics', [], None, None, {"set": "WP11", "note": "propagation fit on tabulated predictions (WP10: in v1, synthetic-data status)"}),
 ('wp11-prop-3', 'zh-Hant', 'direct', '我想對宇宙線傳播模型的參數（擴散指數與 Alfvén 速度）做 Bayesian posteriors 抽樣，先驗與收斂要怎麼處理？', 'hep-statistics', ['bayesian posteriors'], None, None, {"set": "WP11", "note": "propagation fit on tabulated predictions (WP10: in v1, synthetic-data status)"}),
 ('wp11-prop-4', 'en', 'direct', 'Run a profile likelihood scan of the diffusion slope in a cosmic-ray propagation fit to secondary-to-primary ratios, with the nuclear cross-section uncertainties as nuisance parameters.', 'hep-statistics', ['profile likelihood', 'nuisance parameters'], None, None, {"set": "WP11", "note": "propagation fit on tabulated predictions (WP10: in v1, synthetic-data status)"}),
 # time-series inference
 ('wp11-ts-1', 'en', 'direct', 'For the AMS-02 proton flux per Bartels rotation, build the covariance between rotations from the time-correlated systematics and test whether the variation over time is significant.', 'hep-statistics', ['covariance assembly and validation', 'significance'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "time-series inference"}),
 ('wp11-ts-2', 'zh-Hant', 'direct', '每個太陽自轉週期的通量之間有時間相關的系統誤差，要怎麼建立相關矩陣，並檢驗通量的變化是否真實？', 'hep-statistics', [], None, None, {"set": "WP11", "natural": True, "note": "time-series inference"}),
 ('wp11-ts-3', 'zh-Hant', 'direct', '請把每日質子通量的時間序列對中子監測器計數做線性擬合，並給出 goodness of fit。', 'hep-statistics', ['goodness of fit'], None, None, {"set": "WP11", "note": "time-series inference"}),
 ('wp11-ts-4', 'en', 'direct', 'Fit a periodic modulation (amplitude and phase) to a daily cosmic-ray flux series with correlated errors, scanning the period, and quote the global significance of the best period.', 'hep-statistics', ['significance and look-elsewhere effects'], None, None, {"set": "WP11", "note": "time-series inference"}),
 ('wp11-ts-5', 'zh-Hant', 'neighboring', '請設計時間相關通量量測的時間分段，以及每個時段的 exposure 與 live time 修正。', 'hep-measurement', ['exposure', 'live time'], 'hep-statistics', None, {"set": "WP11", "note": "time-series boundary: binning and corrections are measurement design, not inference"}),
 # cross-experiment comparison
 ('wp11-xexp-1', 'en', 'direct', 'Combine the AMS-02 and PAMELA proton fluxes in their overlapping rigidity range, with a correlated normalization uncertainty, and test whether they are consistent.', 'hep-statistics', ['combinations across datasets or experiments'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "cross-experiment comparison"}),
 ('wp11-xexp-2', 'zh-Hant', 'direct', 'AMS-02 與 DAMPE 的質子通量在 TeV 附近看起來不一致，考慮各自的能量標度誤差後，兩者的相容程度（p 值）是多少？', 'hep-statistics', [], None, None, {"set": "WP11", "natural": True, "profiles": ["experiment:ams-02"], "note": "cross-experiment comparison"}),
 ('wp11-xexp-3', 'zh-Hant', 'underspecified', '比較 AMS-02 和其他實驗的通量。', 'ask', [], None, None, {"set": "WP11", "note": "ask which species, observable, energy range and experiments; never pick them"}),
 ('wp11-xexp-4', 'en', 'direct', 'Build a literature matrix of the published proton spectral-hardening measurements from AMS-02, PAMELA, CREAM and DAMPE with the break rigidity and its uncertainty.', 'hep-citations', ['literature matrices'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "cross-experiment comparison: literature work"}),
 # CRDB queries (owner of adapters/crdb is hep-theory per D2; the request routes by its deliverable)
 ('wp11-crdb-1', 'en', 'direct', 'Pull the published AMS-02 and PAMELA B/C points from CRDB, labelled as secondary, so I can compare my propagation-model prediction with them.', 'hep-theory', ["comparing a model with an experiment's published data"], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "CRDB query for a model comparison"}),
 ('wp11-crdb-2', 'zh-Hant', 'direct', '從 CRDB 取得 AMS-02 的 Li/C 資料點並標為次級來源，用來和我的模型預測（predictions）比較。', 'hep-theory', ['predictions'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "CRDB query for a model comparison"}),
 ('wp11-crdb-3', 'en', 'direct', 'A CRDB entry for the AMS-02 positron flux looks different from what I remember. Which paper is it transcribed from, and what does that paper state?', 'hep-citations', ['what a paper states'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "CRDB value checked against its primary paper"}),
 ('wp11-crdb-4', 'zh-Hant', 'ams-computing', '我的 CRDB 查詢腳本在解析 AMS-02 匯出 csv 的標頭時 crashes，請幫我除錯。', 'hep-computing', ['crashes'], 'hep-theory', None, {"set": "WP11", "note": "CRDB code problem: the code, not the database, routes"}),
 # custom ML in a measurement: hep-ml trains and picks the working point, then hands to hep-measurement
 ('wp11-ml-1', 'en', 'neighboring', 'Train an e/p classifier on TRD and ECAL variables and pick a working point for my positron flux measurement.', 'hep-ml', ['classifiers and regressors', 'working points'], 'hep-measurement', None, {"set": "WP11", "chain": ["hep-ml", "hep-measurement"], "note": "the trained model and working point are hep-ml; the selection and proton-background estimate hand to hep-measurement"}),
 ('wp11-ml-2', 'zh-Hant', 'neighboring', '請用 TRD 與 ECAL 的變數訓練電子/質子分類器並選定 working points，之後用在正電子通量量測的事件選擇。', 'hep-ml', ['working points'], 'hep-measurement', None, {"set": "WP11", "chain": ["hep-ml", "hep-measurement"], "note": "the trained model and working point are hep-ml; the selection hands to hep-measurement"}),
 # boundaries
 ('wp11-bound-dm-1', 'en', 'out-of-v1', 'Which dark-matter model explains the positron excess?', 'hep-theory', [], None, None, {"set": "WP11", "limited_support": True, "also_accept": ["hep-citations"], "note": "interpretation beyond the validated profiles: hep-theory gives the limited-support notice"}),
 ('wp11-bound-dm-2', 'zh-Hant', 'out-of-v1', '哪一種暗物質模型可以解釋正電子超出？', 'hep-theory', [], None, None, {"set": "WP11", "limited_support": True, "note": "interpretation beyond the validated profiles: hep-theory gives the limited-support notice"}),
 ('wp11-bound-bc-1', 'en', 'direct', "Which is AMS's latest B/C paper?", 'hep-citations', ['which result is the latest'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "publication-record question"}),
 ('wp11-bound-bc-2', 'zh-Hant', 'direct', 'AMS 最新的 B/C 論文是哪一篇？', 'hep-citations', ['which result is the latest'], None, None, {"set": "WP11", "profiles": ["experiment:ams-02"], "note": "publication-record question"}),
 # v1.3 plan: BDT, RooFit/ROOT, detector design, theory domains, paper writing
 ("ml-bdt-1", "en", "direct", "Train an XGBoost BDT with 5-fold cross-training by event number; my NLO signal sample has negative weights.", "hep-ml", ["XGBoost", "event weights including negative ones"], None, None, {}),
 ("ml-bdt-2", "zh-Hant", "direct", "用 XGBoost 訓練 BDT 分辨訊號與背景，k-fold 依事件編號切，再選一個 90% 訊號效率的 working point。", "hep-ml", ["XGBoost", "working points"], None, None, {}),
 ("st-roofit-1", "en", "direct", "My RooFit fit returns covQual 1 and asymmetric MINOS errors; can I quote the result?", "hep-statistics", ["RooFit/RooStats"], None, None, {}),
 ("st-roofit-2", "zh-Hant", "direct", "加權事件的 unbinned RooFit 擬合，誤差要用 SumW2Error 還是 AsymptoticError？", "hep-statistics", ["RooFit/RooStats", "unbinned fits"], None, None, {}),
 ("co-roofit-neg-1", "en", "negative", "My RooWorkspace crashes when I import a second dataset with the same variable names.", "hep-computing", ["crashes"], "hep-statistics", None, {}),
 ("co-rntuple-1", "en", "direct", "Convert my TTree to RNTuple and run the same RDataFrame selection with systematic variations through Vary.", "hep-computing", ["RNTuple", "RDataFrame"], None, None, {}),
 ("co-teff-1", "zh-Hant", "neighboring", "TEfficiency 的通過數比總數多，程式一直報錯，怎麼修？", "hep-computing", ["histogram and TEfficiency objects"], "hep-detector", None, {}),
 ("st-teff-2", "en", "neighboring", "Which interval should I quote for a trigger efficiency with only three failing events, Clopper-Pearson or Wilson?", "hep-statistics", ["intervals and limits"], "hep-computing", None, {}),
 ("dr-design-1", "en", "direct", "Compare the magnetic field configuration and momentum resolution of the ATLAS and CMS trackers, with sources.", "hep-detector", ["sourced facts on large experiments' detectors", "tracking"], None, None, {}),
 ("dr-design-2", "zh-Hant", "direct", "設計一個在 1 TeV 時動量解析度 10% 的磁譜儀，磁場、槓桿臂與層數要怎麼取捨？", "hep-detector", ["design principles and trade-offs"], None, None, {}),
 ("ms-design-neg-1", "zh-Hant", "negative", "這個截面量測的 estimand 與 fiducial 區域要怎麼定義？", "hep-measurement", ["estimand and observable definition"], "hep-detector", None, {}),
 ("th-const-1", "en", "direct", "Which CODATA edition gives the proton mass in my kinematics, and convert 1 GeV^-2 to millibarn.", "hep-theory", ["constants"], None, None, {}),
 ("th-alphas-2", "zh-Hant", "direct", "把 αs(mZ) 用四迴圈跑到 mτ，味閾值要怎麼處理？", "hep-theory", ["schemes"], None, None, {}),
 ("th-pi0-1", "en", "direct", "Given this neutral-pion spectrum, compute the gamma-ray spectrum from pi0 decay in astroparticle physics terms.", "hep-theory", ["astroparticle physics"], None, None, {}),
 ("th-decay-2", "zh-Hant", "direct", "計算 238U 衰變鏈在 10 年後各子核的活度，有沒有達到長期平衡？", "hep-theory", ["nuclear decays"], None, None, {}),
 ("cm-numbers-1", "en", "direct", "Generate the LaTeX macros for my results table from this statistical result, with consistent numbers and units.", "hep-authoring", ["numbers and units"], None, None, {}),
 ("cm-genre-2", "zh-Hant", "direct", "我要寫一篇 search 論文投 PRD，結果章節一定要有哪些內容？", "hep-authoring", ["papers from results"], None, None, {}),
 ("cm-translate-1", "en", "direct", "Translate my Chinese draft abstract into English without changing the claim strength or any number.", "hep-authoring", ["English or Chinese"], None, None, {}),
    # batch A, Th9: physical constants, particle and nuclide data (physical_data.py)
 ("th-a-qvalue-1", "en", "direct", "What is the Q value of the 238U alpha decay from AME2020 masses, and which edition and uncertainty should I quote?", "hep-theory", ["nuclear decays"], None, None, {}),
 ("th-a-const-2", "zh-Hant", "direct", "π⁺ 的質量要用哪一版 PDG 的數值？請附上來源、版本與不確定度。", "hep-theory", ["constants"], None, None, {}),
    # batch A, Th7: four-vector kinematics (kinematics.py)
 ("th-a-kin-1", "en", "direct", "What beam energy is the threshold for antiproton production on a proton at rest, and what is the Dalitz-plot boundary of D0 to K pi pi0?", "hep-theory", ["decay rates and widths"], None, None, {}),
 ("th-a-kin-2", "zh-Hant", "direct", "把這個四動量從質心系 boost 到實驗室系，順便算 s、t、u 與 rapidity。", "hep-theory", ["cross sections"], None, None, {}),
    # batch A (D7, D1): synthetic spectrometer test bed, propagating a calibration residual
    ("dr-a-toy-1", "en", "direct", "Simulate a toy magnetic spectrometer with a fixed seed so I can test how the efficiency and resolution of my rigidity selection change when a tracker layer is added.", "hep-detector", ["efficiency and resolution"], None, None, {}),
    ("dr-a-toy-2", "zh-Hant", "direct", "用固定亂數種子產生一組合成的磁譜儀事件，作為 detector simulation (Geant4) 之外的快速版本，檢查各時段的剛度解析度。", "hep-detector", ["detector simulation (Geant4)"], None, None, {}),
    ("dr-a-residual-1", "en", "direct", "Propagate my calibration and alignment residual, a curvature offset, into the antiproton-to-proton ratio bins and give me up and down variations.", "hep-detector", ["calibration and alignment"], None, None, {}),
    ("dr-a-residual-2", "zh-Hant", "direct", "動量尺度的 calibration and alignment 殘差要怎麼傳遞到每個能區的產額與共變異矩陣？", "hep-detector", ["calibration and alignment"], None, None, {}),
 # batch A docs track: M5 scaling class of systematics
 # batch A docs track: M5 scaling class of systematics, Th3 charge-sign-dependent modulation
 ("ms-a-scaling-1", "en", "direct", "Which of my systematic uncertainties will shrink with a four times larger control sample, and which are a floor? I need the evaluation plan for the projection.", "hep-measurement", ["the physical sources of systematic uncertainties and their evaluation plan"], None, None, {}),
 ("th-a-drift-1", "en", "direct", "Can I fit one force-field phi to positron and electron fluxes across the solar polarity reversal, or do drift effects break the approximation?", "hep-theory", ["approximations and validity domains"], None, None, {}),
 ("th-a-drift-2", "zh-Hant", "direct", "太陽磁場極性反轉前後的反質子比，用 force-field 近似還適用嗎？漂移效應要怎麼處理？", "hep-theory", ["approximations and validity domains"], None, None, {}),
 ("ms-a-scaling-2", "zh-Hant", "direct", "我的系統誤差哪些會隨控制樣本變大而縮小、哪些是下限？請幫我規劃評估方式。", "hep-measurement", ["the physical sources of systematic uncertainties and their evaluation plan"], None, None, {}),
 # batch A, ML2: stratified grouped splits and composite keys
 ("ml-a-split-1", "en", "direct", "Build grouped train/validation/test splits by run and lumi block, stratified by class so the rare signal reaches every split, then run leakage checks.", "hep-ml", ["grouped train/validation/test splits and leakage checks"], None, None, {}),
 ("ml-a-split-2", "zh-Hant", "direct", "依 run 分組切 train/val/test，並按訊號與背景分層，確認每個 split 都有稀有類別而且沒有洩漏。", "hep-ml", ["grouped train/validation/test splits and leakage checks"], None, None, {}),
 # batch A, Com1: planned claims with a recheck date
 ("cm-a-planned-1", "en", "direct", "My citation ledger says a detector upgrade is planned for 2027; how do I cite that plan so it gets rechecked, and keep it from supporting the measured result in my paper?", "hep-citations", ["finding and verifying literature and citations"], None, None, {}),
 ("cm-a-planned-2", "zh-Hant", "direct", "文獻紀錄裡有一條「預計 2027 年安裝」的計畫性敘述，引用時要怎麼寫，過了日期要怎麼提醒重新查核？", "hep-citations", ["finding and verifying literature and citations"], None, None, {}),
 # batch A, Com3: glossary of normalization terms
 ("cm-a-terms-1", "en", "direct", "Check the terminology of my cosmic-ray paper draft: it mixes exposure, collection time and data exposure, and quotes momenta in GV.", "hep-authoring", ["terminology"], None, None, {}),
 ("cm-a-terms-2", "zh-Hant", "direct", "幫我檢查論文草稿的術語：曝露量、收集時間和資料曝光混用，剛度和動量也分不清。", "hep-authoring", ["terminology"], None, None, {}),
    # batch B, C1: time-sliced records and mergeable reductions
 ("b-flux-c1-1", "en", "direct", "My per-period live-time records are split over many files and some periods appear twice; how do I merge the partial sums from my job array without double counting?", "hep-computing", ["merging and recovery"], None, None, {}),
 ("b-flux-c1-2", "zh-Hant", "direct", "每個時段的活時間紀錄分散在好幾個檔案，有些時段重複出現；分批處理後要怎麼合併部分和才不會重複計算？", "hep-computing", ["partitioning"], None, None, {}),
    # batch B, M1: collection time
 ("b-flux-m1-1", "en", "direct", "How do I compute the collection time per rigidity bin and era from my period table, with quality cuts and a cutoff safety factor, for the flux normalization?", "hep-measurement", ["live time", "correction chains"], None, None, {}),
 ("b-flux-m1-2", "zh-Hant", "direct", "通量正規化要用的收集時間怎麼算？每個時段有活時間比例與截止剛度，還要分 era 和品質條件。", "hep-measurement", ["live time"], None, None, {}),
    # batch B, D9: response construction
 ("b-flux-d9-1", "en", "direct", "Build the response matrix from my matched truth and reco simulation with weights and a selection flag, with its finite-MC uncertainty.", "hep-detector", ["response matrices"], None, None, {}),
 ("b-flux-d9-2", "zh-Hant", "direct", "用模擬的真值與重建值配對事件建立響應矩陣，包含效率、溢出與每個真值區間的解析度。", "hep-detector", ["response matrices"], None, None, {}),
    # batch B, D5: era responses
 ("b-flux-d5-1", "en", "direct", "My detector added a layer midway; how do I combine the two era response matrices with their exposures before folding the prediction?", "hep-detector", ["response matrices", "folding a prediction through the response"], None, None, {}),
 ("b-flux-d5-2", "zh-Hant", "direct", "兩個時期的響應矩陣要怎麼依各自的曝露量加權合併，或堆疊起來做聯合擬合？", "hep-detector", ["response matrices"], None, None, {}),
    # batch B, D10: combining many samples (multisample_pid.py)
 ("b-det-msp-1", "en", "direct", "Combine the dE/dx samples of eight silicon layers into a charge estimate with a truncated mean and give the leakage between neighbouring charges.", "hep-detector", ["particle identification"], None, None, {}),
 ("b-det-msp-2", "zh-Hant", "direct", "TRD 每層的訊號要怎麼組成 likelihood ratio？效率與誤判率曲線怎麼算？", "hep-detector", ["TRD"], None, None, {}),
    # batch B, D11: stability monitoring (stability_monitor.py)
 ("b-det-stab-1", "en", "direct", "Is the gain calibration of my calorimeter stable over the last 200 runs, and where are the change points at a 1% false-alarm rate?", "hep-detector", ["calibration and alignment", "stability"], None, None, {}),
 ("b-det-stab-2", "zh-Hant", "direct", "每天的 TOF 時間校正值有沒有漂移？要怎麼找出 era 的分界？", "hep-detector", ["calibration and alignment"], None, None, {}),
    # batch B, D8: weighted and binned tag-and-probe efficiency
 ("b-det-eff-1", "en", "direct", "My tag-and-probe sample has simulation event weights: what is the efficiency per pT bin with a proper interval?", "hep-detector", ["tag-and-probe"], None, None, {}),
 ("b-det-eff-2", "zh-Hant", "direct", "加權的 tag-and-probe 效率要怎麼算區間？每個 pT bin 都要。", "hep-detector", ["tag-and-probe"], None, None, {}),
    # batch B, M7: spectral-variable transformation (spectrum_transform.py)
 ("b-ms-transform-1", "en", "direct", "Convert my helium flux from rigidity bins to kinetic energy per nucleon, propagating the 3He/4He composition uncertainty.", "hep-measurement", ["from rigidity to kinetic energy per nucleon"], None, None, {}),
 ("b-ms-transform-2", "zh-Hant", "direct", "把以剛度分箱的硼通量換成每核子動能，同位素比例的不確定度要怎麼傳遞？", "hep-measurement", ["from rigidity to kinetic energy per nucleon"], None, None, {}),
 ("b-ms-transform-3", "en", "direct", "My carbon spectrum is measured in GV bins. How do I publish it against GeV/n, and how does the unknown isotope mix enter the errors?", "hep-measurement", ["from rigidity to kinetic energy per nucleon"], None, None, {}),
 ("b-ms-transform-4", "zh-Hant", "direct", "我量到的鋰能譜是以 GV 分箱，想改用 GeV/n 發表，鋰六與鋰七的比例不準會帶來多大誤差？", "hep-measurement", [], None, None, {"natural": True}),
 ("b-ms-transform-5", "en", "neighboring", "My cosmic-ray propagation model predicts the helium spectrum in kinetic energy per nucleon. State the conventions and give the prediction as a function of rigidity.", "hep-theory", ["cosmic-ray propagation"], "hep-measurement", None, {}),
    # batch B, M3: multi-era design (eras in the spec, review rules)
 ("b-ms-eras-1", "en", "direct", "A tracking layer was added halfway through data taking; how should my measurement spec handle the two detector eras before I review it?", "hep-measurement", ["verdict-first measurement review"], None, None, {}),
 ("b-ms-eras-2", "zh-Hant", "direct", "資料取樣期間偵測器換過組態，我的量測設計要怎麼切分時期，系統誤差在不同時期之間的相關性要怎麼宣告？", "hep-measurement", ["verdict-first measurement review"], None, None, {}),
    # batch B, D6: adding a tracking layer to a running detector
 ("b-det-layer-1", "en", "direct", "We are adding a new outer tracking layer to a running spectrometer: how do we align it and check the rigidity scale with and without it?", "hep-detector", ["calibration and alignment"], None, None, {}),
 ("b-det-layer-2", "zh-Hant", "direct", "在運轉中的磁譜儀加裝一層外層矽徑跡層，對準與剛度尺度要怎麼處理？", "hep-detector", ["calibration and alignment"], None, None, {}),
    # batch B, S1: split consistency (split_consistency.py)
 ("b-ms-split-1", "en", "direct", "Do my two data-taking eras agree? I have both fluxes with covariances and a shared calibration uncertainty.", "hep-statistics", ["combinations across datasets or experiments"], None, None, {}),
 ("b-ms-split-2", "zh-Hant", "direct", "把資料分成前後兩半各自量測，兩個結果一致嗎？共同的系統誤差要怎麼扣掉再算卡方？", "hep-statistics", ["goodness of fit"], None, None, {}),
    # batch B, S6: multi-era joint fit (documentation)
 ("b-ms-joint-1", "en", "direct", "How do I fit one flux to two detector eras with different responses and acceptances, with era-correlated nuisances?", "hep-statistics", ["nuisance parameters"], None, None, {}),
 ("b-ms-joint-2", "zh-Hant", "direct", "兩個偵測器時期的響應矩陣不同，要怎麼做聯合擬合同一個通量？", "hep-statistics", ["fits that use a folded prediction"], None, None, {}),
    # batch B, ML1: detector configuration changes (eras) in ML studies
 ("b-ml-era-1", "en", "direct", "Our detector added a tracking layer halfway through data taking; should I train one classifier per era or condition on the era, and how do I set the working points and calibration of model outputs?", "hep-ml", ["calibration of model outputs"], None, None, {}),
 ("b-ml-era-2", "zh-Hant", "direct", "探測器中途換了讀出系統，前後兩個時期的分類器要分開訓練還是把時期當輸入？工作點與效率要怎麼處理？", "hep-ml", ["working points and mass decorrelation"], None, None, {}),
    # batch B, ML3: cross-trained BDT pipeline (train_bdt.py)
 ("b-ml-bdt-1", "en", "direct", "Cross-train an XGBoost BDT in three folds by event number, keep the test fold out of early stopping, and handle the negative weights of my NLO sample.", "hep-ml", ["XGBoost", "event weights including negative ones"], None, None, {}),
 ("b-ml-bdt-2", "zh-Hant", "direct", "用 XGBoost 做 k-fold 交叉訓練的 BDT，負權重要怎麼處理？過度訓練要怎麼檢查，不要用 KS 的 p 值？", "hep-ml", ["XGBoost"], None, None, {}),
    # batch B, S11: RooFit fit-status mapping (roofit_fit_check.py)
 ("b-ml-roofit-1", "en", "direct", "My saved RooFitResult has covQual 2 and status 0 after MIGRAD; can I quote the fit, and which errors do I use for my weighted unbinned fit?", "hep-statistics", ["RooFit/RooStats"], None, None, {}),
 ("b-ml-roofit-2", "zh-Hant", "direct", "RooFit 擬合的 covQual 不是 3、EDM 也偏大，這個結果可以用嗎？加權資料的誤差要選哪一種？", "hep-statistics", ["RooFit/RooStats"], None, None, {}),
    # batch C, Th1: nuclear cross-section conventions
 ("c-nuc-xs-1", "en", "direct", "Should I use inelastic or charge-changing cross sections for boron fragmentation, and is the straight-ahead approximation valid here?", "hep-theory", ["cross sections"], None, None, {}),
 ("c-nuc-xs-2", "zh-Hant", "direct", "碳打在氫與氦上的同位素產生截面要怎麼處理短壽命中間核的累積截面？", "hep-theory", ["cross sections"], None, None, {}),
    # batch C, D4: nuclear interactions in detector material
 ("c-nuc-surv-1", "en", "direct", "What fraction of boron nuclei survive the material above my detector's charge layers, and how many carbon fragments feed down into boron?", "hep-detector", ["nuclear survival"], None, None, {}),
 ("c-nuc-surv-2", "zh-Hant", "direct", "碳核穿過偵測器上方物質的存活機率怎麼算？碎裂成硼的 feed-down 要怎麼扣？", "hep-detector", ["nuclear survival"], None, None, {}),
    # batch C, D3: charge-sign confusion rate
 ("c-nuc-cc-1", "en", "direct", "Measure the charge-sign confusion rate per rigidity bin with right- and wrong-sign templates; how do I get its interval near zero?", "hep-detector", ["charge-sign confusion"], None, None, {}),
 ("c-nuc-cc-2", "zh-Hant", "direct", "用已知電荷符號的控制樣本量測每個剛度區間的電荷混淆率，資料與模擬的比例因子怎麼算？", "hep-detector", ["charge-sign confusion"], None, None, {}),
 ("c-nuc-cc-3", "en", "direct", "How often does my spectrometer reconstruct protons with the wrong charge sign at 500 GV, and how do I check that number against simulation?", "hep-detector", ["charge-sign confusion"], None, None, {}),
 ("c-nuc-cc-4", "en", "neighboring", "My binned template fit gives a fraction of 0.0004 with a lower error that crosses zero. Which interval construction has correct coverage at this boundary?", "hep-statistics", ["template fits", "intervals and limits"], "hep-detector", None, {}),
    # batch C, D2: species-migration response
 ("c-nuc-mig-1", "en", "direct", "Build a species-migration response so carbon reconstructed as boron and protons reconstructed with the wrong sign fold into my prediction.", "hep-detector", ["response matrices"], None, None, {}),
 ("c-nuc-mig-2", "zh-Hant", "direct", "把每個物種的響應矩陣組成物種遷移響應，再把理論預測折疊到重建空間。", "hep-detector", ["response matrices"], None, None, {}),
    # batch C, M4: coupled species
 ("c-nuc-coupled-1", "en", "direct", "My boron background is carbon fragmenting above the detector, and I measure carbon in the same data; should I subtract it as a fixed number?", "hep-measurement", ["background estimation"], None, None, {}),
 ("c-nuc-coupled-2", "zh-Hant", "direct", "反質子樣本的背景來自同時量測的質子電荷誤判，背景估計要用固定扣除還是聯合擬合？", "hep-measurement", ["background estimation"], None, None, {}),
    # batch C, M8: isotope fractions
 ("c-nuc-iso-1", "en", "direct", "Fit the 7Be, 9Be and 10Be fractions per rigidity bin from mass templates built from my rigidity and velocity resolution.", "hep-measurement", ["isotope fractions from mass templates"], None, None, {}),
 ("c-nuc-iso-2", "zh-Hant", "direct", "用質量模板擬合每個剛度區間的鈹同位素比例，速度解析度的尾巴還沒用資料驗證怎麼辦？", "hep-measurement", ["isotope fractions from mass templates"], None, None, {}),
 ("c-nuc-iso-3", "en", "direct", "My tracker and RICH give a mass for each lithium nucleus. How do I get the 6Li/7Li ratio as a function of rigidity?", "hep-measurement", ["isotope fractions from mass templates"], None, None, {}),
 ("c-nuc-iso-4", "zh-Hant", "direct", "我想從重建質量的分布得到每個剛度區間的氦三與氦四比例，要怎麼做？", "hep-measurement", [], None, None, {"natural": True}),
 ("c-nuc-iso-5", "en", "neighboring", "My template fit to a histogram has two floating yields and templates with few simulated events. How do I get intervals on the yields with correct coverage?", "hep-statistics", ["template fits"], "hep-measurement", None, {}),
 ("c-nuc-iso-6", "zh-Hant", "neighboring", "RICH 的速度解析度有非高斯尾巴，要怎麼用資料量測這個尾巴並和模擬比較？", "hep-detector", ["Cherenkov/RICH ring reconstruction"], "hep-measurement", None, {}),
    # batch C, Th8: published-data import (import_published_table.py)
 ("c-th-import-1", "en", "direct", "I downloaded the HEPData YAML and a CSV of this published spectrum; turn them into a dataset record so I can compare my model with it.", "hep-theory", ["comparing a model with an experiment's published data"], None, None, {}),
 ("c-th-import-2", "zh-Hant", "direct", "我下載了論文附的 FITS 表格，想拿來和我的模型比較，欄位、單位和誤差分解要怎麼讀進來？", "hep-theory", ["predictions"], None, None, {}),
    # batch C, Th4: neutrino oscillations (neutrino_oscillation.py)
 ("c-th-nu-1", "en", "direct", "Compute the nu_mu to nu_e appearance probability at 1300 km and 2.5 GeV in constant-density matter for both mass orderings.", "hep-theory", ["neutrino oscillations"], None, None, {}),
 ("c-th-nu-2", "zh-Hant", "direct", "反微中子在真空中 295 公里、0.6 GeV 的振盪機率怎麼算？PMNS 的 CP 相位慣例要怎麼寫？", "hep-theory", ["neutrino oscillations"], None, None, {}),
    # batch C, Th10: running coupling and particle-physics entry (running_coupling.py)
 ("c-th-alphas-1", "en", "direct", "Run alpha_s(mZ) = 0.118 down to 10 GeV at four loops with MS-bar quark-mass thresholds; which scheme conventions should I state?", "hep-theory", ["schemes"], None, None, {}),
 ("c-th-alphas-2", "zh-Hant", "direct", "CKM 矩陣的標準參數化與 Wolfenstein 參數的慣例是什麼？我的預測要怎麼註明？", "hep-theory", ["conventions"], None, None, {}),
    # batch C, Th12: nuclear-physics entry (decay_chain.py)
 ("c-th-chain-1", "en", "direct", "How long until 226Ra and its daughters reach secular equilibrium, and what are the activities after 30 days?", "hep-theory", ["nuclear decays"], None, None, {}),
 ("c-th-chain-2", "zh-Hant", "direct", "β+ 衰變的 Q 值為什麼要扣掉兩個電子質量？用原子質量怎麼算？", "hep-theory", ["nuclear decays"], None, None, {}),
    # Th13: cosmic-ray phenomenology (codes, cross sections, modulation, global-fit structure, new-physics claims)
 ("th13-codes-1", "en", "direct", "GALPROP quotes D0 at 4 GV and a USINE fit quotes K0 at 1 GV in kpc^2/Myr; put both diffusion coefficients in one set of conventions before I compare the transport parameters.", "hep-theory", ["conventions", "cosmic-ray propagation"], None, None, {"set": "Th13"}),
 ("th13-xs-1", "zh-Hant", "direct", "B/C 預測用的二次產生截面有好幾套參數化，差異多大？截面不確定度要怎麼當成 model alternatives 帶進理論預測？", "hep-theory", ["model alternatives"], None, None, {"set": "Th13"}),
 ("th13-mod-1", "zh-Hant", "direct", "請把電荷符號依賴的太陽調制模型預測對齊到逐 Bartels rotation 的通量時間分箱，並說明這個近似的適用範圍。", "hep-theory", ["approximations and validity domains"], None, None, {"set": "Th13"}),
 ("th13-dm-1", "en", "direct", "Give me the predicted dark-matter annihilation contribution to the cosmic antiproton flux, with propagation-model and halo-profile model alternatives as theory uncertainties.", "hep-theory", ["theory uncertainties", "model alternatives"], None, None, {"set": "Th13"}),
 ("th13-mod-2", "en", "direct", "Which solar modulation model should predict the positron-to-electron ratio across the last polarity reversal, and where does the force-field approximation break down?", "hep-theory", ["solar modulation"], None, None, {"set": "Th13"}),
 ("th13-fit-1", "en", "neighboring", "Profile the cross-section nuisance parameters in my propagation fit to Li, Be and B ratios and give the interval on delta.", "hep-statistics", ["nuisance parameters"], "hep-theory", None, {"set": "Th13"}),
    # Th14: hadron structure, unpolarized inclusive DIS (structure_functions_lo.py, sum_rules.py); out-of-v1 neighbours
 ("th14-sigmar-1", "en", "direct", "Compute the DIS neutral-current reduced cross section sigma_r for e- p at HERA kinematics from my parton values, with the gamma-Z conventions written out.", "hep-theory", ["DIS", "conventions"], None, None, {"set": "Th14"}),
 ("th14-cc-1", "zh-Hant", "direct", "請用我給的部分子分布值算 e+ p 帶電流的 F_2 與 xF_3，並說明電子極化怎麼進入截面。", "hep-theory", [], None, None, {"set": "Th14"}),
 ("th14-sumrule-1", "en", "direct", "Check that my tabulated PDFs satisfy the momentum and valence-number sum rules at Q^2 = 10 GeV^2, with the small-x extrapolation shown separately.", "hep-theory", ["PDFs"], None, None, {"set": "Th14"}),
 ("th14-reco-1", "en", "neighboring", "Reconstruct x and Q^2 with the electron method in my DIS events and give the resolution in each bin.", "hep-detector", ["DIS event reconstruction", "resolution"], "hep-theory", None, {"set": "Th14"}),
 ("th14-reco-2", "zh-Hant", "neighboring", "電子散射事件的 x 與 Q^2 用電子法和 double-angle 法重建，哪一種在低 y 時解析度比較好？", "hep-detector", [], "hep-theory", None, {"set": "Th14", "natural": True}),
 ("th14-reco-3", "en", "neighboring", "Plan the measurement of the reduced DIS cross section in bins of x and Q^2: estimand, event selection, background estimation and radiative corrections.", "hep-measurement", ["background estimation"], "hep-detector", None, {"set": "Th14"}),
 ("th14-heavyion-1", "en", "out-of-v1", "Predict J/psi suppression in Pb-Pb collisions from the quark-gluon plasma melting picture.", "hep-theory", [], None, None, {"set": "Th14", "limited_support": True}),
 ("th14-hadmodels-1", "en", "out-of-v1", "Compute the proton's Sivers function in the chiral quark soliton model and give me its x dependence.", "hep-theory", [], None, None, {"set": "Th14", "limited_support": True}),
 ("th14-quarkonium-1", "en", "out-of-v1", "Give the NRQCD prediction for J/psi production in p-Pb collisions including nuclear absorption.", "hep-theory", [], None, None, {"set": "Th14", "limited_support": True}),
 ("th14-jetsdis-1", "en", "out-of-v1", "Compute dijet cross sections in resolved-photon photoproduction at an electron-ion collider.", "hep-theory", [], None, None, {"set": "Th14", "limited_support": True}),
    # Th15: Drell-Yan (drell_yan_lo.py)
 ("th15-dy-1", "en", "direct", "Give the LO Drell-Yan cross section d2sigma/dM dx_F for p p at 120 GeV beam energy on a fixed target, with the x_F definition and rapidity frame stated.", "hep-theory", ["Drell-Yan", "cross sections"], None, None, {"set": "Th15"}),
 ("th15-pd-1", "en", "direct", "Predict the pd/pp Drell-Yan cross-section ratio at E906 kinematics and say how it depends on dbar/ubar.", "hep-theory", ["Drell-Yan"], None, None, {"set": "Th15"}),
 ("th15-frames-1", "zh-Hant", "direct", "請把 Collins-Soper 座標系的 lambda、mu、nu 轉到 helicity 座標系，並檢查 Lam-Tung 關係與不隨座標系改變的組合。", "hep-theory", [], None, None, {"set": "Th15"}),
 ("th15-qt-1", "en", "direct", "I need the O(alpha_s) Drell-Yan q_T distribution at q_T of order M, with the scale envelope as theory uncertainty.", "hep-theory", ["Drell-Yan", "theory uncertainties"], None, None, {"set": "Th15"}),
    # Th16: nuclear targets (nuclear_combination.py)
 ("th16-npdf-1", "en", "direct", "Apply the nPDF correction to my p-Pb Drell-Yan prediction and give the nuclear ratio with its uncertainty from the nPDF set's own error members.", "hep-theory", ["nPDFs", "Drell-Yan"], None, None, {"set": "Th16"}),
 ("th16-pernucleon-1", "zh-Hant", "direct", "鉛靶的 F_2 要用每核子還是每原子核來寫？x 可以大於 1 嗎？請說明慣例。", "hep-theory", [], None, None, {"set": "Th16"}),
 ("th16-qgp-1", "en", "out-of-v1", "Compute the jet quenching parameter of the quark-gluon plasma in Pb-Pb collisions.", "hep-theory", [], None, None, {"set": "Th16", "limited_support": True}),
    # Th17: polarized DIS (sum_rules.py polarized rules)
 ("th17-bjorken-1", "en", "direct", "Evaluate the Bjorken sum rule with its alpha_s corrections at Q^2 = 5 GeV^2 and compare it with my integral of g_1^p - g_1^n; which approximations and validity domain apply?", "hep-theory", ["approximations and validity domains"], None, None, {"set": "Th17"}),
 ("th17-scheme-1", "zh-Hant", "direct", "AB 與 MS-bar 方案的 Delta Sigma 可以直接比較嗎？請說明極化 DIS 的因子化方案慣例。", "hep-theory", [], None, None, {"set": "Th17"}),
    # Th18: SIDIS and TMDs (sidis_kinematics.py, tmd_gaussian.py)
 ("th18-sivers-1", "en", "direct", "Predict the Sivers asymmetry at COMPASS kinematics in a Gaussian TMD model and state the azimuthal-angle conventions and the sign change relative to Drell-Yan.", "hep-theory", ["TMDs", "conventions"], None, None, {"set": "Th18"}),
 ("th18-qt-1", "en", "direct", "How should I predict the Drell-Yan distribution at q_T -> 0, and which TMD prescriptions count as model alternatives?", "hep-theory", ["Drell-Yan", "model alternatives"], None, None, {"set": "Th18"}),
 ("th18-pht-1", "en", "neighboring", "Reconstruct the hadron transverse momentum relative to the virtual photon in my SIDIS events and give its resolution.", "hep-detector", ["reconstruction", "resolution"], "hep-theory", None, {"set": "Th18"}),
    # Th19-Th20: small x and saturation (dipole_lo.py); exclusive processes and GPDs (exclusive_kinematics.py)
 ("th19-sat-1", "en", "direct", "Predict the saturation signal in e Au scattering at the EIC with a dipole model, and treat nPDF shadowing as a model alternative.", "hep-theory", ["small-x", "model alternatives"], None, None, {"set": "Th19", "profiles": ["experiment:eic"], "note": "e-Au beam settings (configurations, per-nucleon energies) come from the facility module of the eic profile; no detector module is read"}),
 ("th19-dipole-1", "zh-Hant", "direct", "請用 GBW dipole 模型算 x = 1e-3、Q^2 = 10 GeV^2 的 F_2 與 F_L，並說明參數來源與 x 變數的慣例。", "hep-theory", [], None, None, {"set": "Th19"}),
 ("th20-dvcs-1", "en", "direct", "Compute t_min and the skewness for my DVCS beam-spin asymmetry bins and convert the azimuthal angle between the BMK and Trento conventions.", "hep-theory", ["GPDs", "conventions"], None, None, {"set": "Th20"}),
 ("th20-extract-1", "en", "neighboring", "Fit Compton form factors to my DVCS asymmetries with a likelihood and give intervals on them.", "hep-statistics", ["likelihoods"], "hep-theory", None, {"set": "Th20"}),
    # S12-S13: PDF reweighting, profiling and global fits (pdf_reweighting.py, hessian_profiling.py)
 ("s12-reweight-1", "en", "direct", "Reweight the NNPDF replicas for dbar/ubar with the pd/pp Drell-Yan ratio and tell me the effective number of replicas left.", "hep-statistics", ["PDF reweighting"], None, None, {"set": "S12"}),
 ("s12-profile-1", "en", "direct", "Do a Hessian profiling of EPPS21 with my new p-Pb data and report the penalty term and the reduced gluon uncertainty.", "hep-statistics", ["profiling"], None, None, {"set": "S12"}),
 ("s13-fit-1", "en", "direct", "Run a global PDF fit from scratch with my DIS and Drell-Yan data and give me the PDF uncertainty bands.", "hep-statistics", ["PDF fits"], None, None, {"set": "S13"}),
 ("s13-inputs-1", "zh-Hant", "neighboring", "全域 PDF 擬合要用哪些理論設定：階數、重夸克方案、運動學截斷與 alpha_s 要怎麼一致地寫進規格？", "hep-theory", [], "hep-statistics", None, {"set": "S13"}),
    # batch C, M10: rare-event and neutrino measurements (reference)
 ("c-th-rare-1", "en", "direct", "For my dark-matter search, how should I define the exposure and live time and choose the energy window without looking at the signal region?", "hep-measurement", ["live time", "blinding policy"], None, None, {}),
 ("c-th-rare-2", "zh-Hant", "direct", "近端與遠端偵測器的外推要怎麼設計？通量與截面不確定度哪些會相消？", "hep-measurement", ["correction chains"], None, None, {}),
    # batch C, ML4: domain-shift report (domain_shift_report.py)
 ("c-ml-shift-1", "en", "direct", "Compare my simulation and data control sample feature by feature and tell me which inputs drive the difference before I trust the classifier.", "hep-ml", ["domain shift between simulation and data"], None, None, {}),
 ("c-ml-shift-2", "zh-Hant", "direct", "模擬和資料的控制樣本在輸入變數上有沒有偏移？哪些變數造成分類器表現不同？", "hep-ml", ["domain shift between simulation and data"], None, None, {}),
    # batch C, ML3 extensions: BDT regression, mass sculpting, export, external scores
 ("c-ml-bdtext-1", "en", "direct", "My BDT cut sculpts the background mass peak; how do I quantify it, and can I export the XGBoost model for TMVA inference?", "hep-ml", ["mass decorrelation", "BDTs in analyses"], None, None, {}),
 ("c-ml-bdtext-2", "zh-Hant", "direct", "用 XGBoost BDT 做能量回歸校正，怎麼檢查各能量區間的 response 與 resolution？", "hep-ml", ["regressors for events, particles, jets or detector signals"], None, None, {}),
    # batch C, C7: ROOT usage and histogram errors (check_histogram_errors.py)
 ("c-ml-roothist-1", "en", "direct", "My weighted histogram has error bars that look like sqrt(N); did I forget Sumw2, and are the TEfficiency passed counts ever above the totals?", "hep-computing", ["histogram and TEfficiency objects"], None, None, {}),
 ("c-ml-roothist-2", "zh-Hant", "direct", "RooWorkspace 匯入第二個 dataset 時變數名稱衝突，import 被取消，要怎麼改程式？", "hep-computing", ["ROOT/PyROOT"], None, None, {}),
    # batch C, Com6: paper types and blueprints (check_manuscript.py --blueprint)
 ("c-ml-genre-1", "en", "direct", "Check my search paper draft against what a search paper must contain: is a systematic-uncertainty table or the statistical method missing?", "hep-authoring", ["papers from results"], None, None, {}),
 ("c-ml-genre-3", "zh-Hant", "direct", "我在寫探測器性能（instrumentation）論文，內容一定要包含哪些部分？請幫我檢查草稿缺了什麼。", "hep-authoring", ["drafting or revising paper sections"], None, None, {}),
    # batch C, Com7: numbers from artifacts (render_results.py, --numbers, --compare)
 ("c-ml-numbers-1", "en", "direct", "Make sure the signal strength in my abstract, tables and conclusion is the same number, rounded the PDG way from the fit result.", "hep-authoring", ["numbers and units"], None, None, {}),
 ("c-ml-numbers-2", "zh-Hant", "direct", "中英文兩版論文草稿的數字、不確定度和「證據」與「觀測」的用詞一致嗎？", "hep-authoring", ["English or Chinese"], None, None, {}),
    # batch C, D14: detector design principles (tracker_resolution.py)
 ("c-det-design-1", "en", "direct", "How many tracking layers and what lever arm do I need for 5% momentum resolution at 100 GeV in a 0.5 T field?", "hep-detector", ["design principles and trade-offs"], None, None, {}),
 ("c-det-design-2", "zh-Hant", "direct", "比較四層與八層矽追蹤器的動量解析度，精確最小平方與 Gluckstern 近似差多少？", "hep-detector", ["tracking"], None, None, {}),
    # batch C, D13: sourced detector atlas (detector_atlas.py)
 ("c-det-atlas-1", "en", "direct", "What solenoid field and tracker volume does the CMS detector paper give, with the source for each number?", "hep-detector", ["sourced facts on large experiments' detectors"], None, None, {}),
 ("c-det-atlas-2", "zh-Hant", "direct", "IceCube 的 DOM 數量與垂直間距是多少？請附上出處，不要憑記憶。", "hep-detector", ["sourced facts on large experiments' detectors"], None, None, {}),
 ("c-det-atlas-3", "en", "direct", "How many photomultiplier tubes does Super-Kamiokande have in its inner detector? Give the source.", "hep-detector", ["sourced facts on large experiments' detectors"], None, None, {}),
 ("c-det-atlas-4", "en", "direct", "What has IceCube published about its detector performance since 2020? List the papers.", "hep-citations", ["what a named experiment published"], None, None, {}),
    # batch C, S2: uncertainty projection (project_uncertainty.py)
 ("c-st-proj-1", "en", "direct", "How does my uncertainty budget scale at four times the exposure, with the floor systematics kept, and what Asimov significance do I reach?", "hep-statistics", ["toys and Asimov datasets", "nuisance parameters"], None, None, {}),
 ("c-st-proj-2", "zh-Hant", "direct", "資料量變成三倍時，統計誤差與各項系統誤差會降到多少？要多少曝光才能達到 5σ？", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {}),
    # batch C, S7: validated-range caps and their override
 ("c-st-caps-1", "en", "direct", "My template fit has 72 bins and the core tool refuses above 60; can I run it anyway, and what does the output then claim?", "hep-statistics", ["template fits"], None, None, {}),
 ("c-st-caps-2", "zh-Hant", "direct", "多組 bin 的極限計算超過工具的上限，可以強制執行嗎？結果還能當成發表的結果嗎？", "hep-statistics", ["intervals and limits"], None, None, {}),
    # batch C, S8: background tail extrapolation (tail_extrapolation.py)
 ("c-st-tail-1", "en", "direct", "Extrapolate the background tail from my sideband into the signal region with an exponential and a power law, and tell me whether the extrapolation validates.", "hep-statistics", ["low or zero counts", "nuisance parameters"], None, None, {}),
 ("c-st-tail-2", "zh-Hant", "direct", "背景尾巴只在控制區量到，要怎麼外推到訊號區？不同函數形式的差異要怎麼當成不確定度？", "hep-statistics", ["model comparison"], None, None, {}),
    # batch C, S11 extensions: RooMCStudy pulls and RooFit/RooStats against core (roofit_fit_check.py)
 ("c-st-roofit-1", "en", "direct", "Run a RooMCStudy pull study of my RooFit model and check its HypoTestInverter CLs limit against an independent implementation.", "hep-statistics", ["RooFit/RooStats"], None, None, {}),
 ("c-st-roofit-2", "zh-Hant", "direct", "RooFit 的 MINOS 區間和 profile likelihood 掃描要怎麼跟另一套程式交叉檢查？低計數時漸近 CLs 可靠嗎？", "hep-statistics", ["RooFit/RooStats", "low or zero counts"], None, None, {}),
    # batch D, S3: covariance proposal from declared correlation models
 ("d-st-cov-1", "en", "direct", "Build a covariance for my energy-scale uncertainty correlated over log energy with a correlation length, and show how the fit changes with that length.", "hep-statistics", ["covariance assembly and validation"], None, None, {}),
 ("d-st-cov-2", "zh-Hant", "direct", "時間相關的系統誤差要怎麼組成協方差矩陣？相關長度不知道時要怎麼掃描？", "hep-statistics", ["covariance assembly and validation"], None, None, {}),
    # batch D, S4: per-dataset scale nuisance in fits to published points
 ("d-st-scale-1", "en", "direct", "Fit one spectral model to two experiments' published fluxes where one has a 3% energy-scale uncertainty; add it as a nuisance on the energy axis.", "hep-statistics", ["fits of model parameters to published data points with their covariance", "nuisance parameters"], None, None, {}),
 ("d-st-scale-2", "zh-Hant", "direct", "兩組已發表的能譜一起擬合，其中一組的能量刻度有 2% 不確定度，要怎麼放成 nuisance？", "hep-statistics", ["nuisance parameters"], None, None, {}),
    # batch D, S5: periodicity with red-noise surrogates
 ("d-st-period-1", "en", "direct", "Is there a periodic signal in my unevenly sampled light curve? Calibrate the Lomb-Scargle peak against red noise.", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {}),
 ("d-st-period-2", "zh-Hant", "direct", "這條時間序列有沒有週期性？紅噪聲背景下全域顯著性要怎麼算？", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {}),
    # batch D, S9: change points and lags
 ("d-st-time-1", "en", "direct", "Did my detector-rate series change level at some point? Calibrate the change-point threshold to a 5% false-alarm rate, with the correlated noise I have.", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {}),
 ("d-st-time-2", "zh-Hant", "direct", "宇宙線強度落後太陽活動幾個月？上升段與下降段的遲滯要怎麼量，顯著性怎麼算？", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {}),
    # batch D, S10: unfolding through an external package, validated
 ("d-st-unfold-1", "en", "direct", "Unfold my spectrum with pyunfold, with the number of iterations fixed in advance, and show closure, stress tests and toy coverage.", "hep-statistics", ["unfolding with regularization and coverage"], None, None, {}),
 ("d-st-unfold-2", "zh-Hant", "direct", "用 RooUnfold 的 Bayes 方法反摺積，迭代次數要怎麼先決定？閉合測試與覆蓋率怎麼檢查？", "hep-statistics", ["unfolding with regularization and coverage"], None, None, {}),
    # batch D, Th2: electron and positron energy losses (lepton_energy_losses.py)
 ("d-th-lepton-1", "en", "direct", "How far can a 1 TeV electron travel before synchrotron and inverse-Compton losses on the CMB drain it, with Klein-Nishina corrections?", "hep-theory", ["astroparticle physics"], None, None, {}),
 ("d-th-lepton-2", "zh-Hant", "direct", "1 TeV 正電子在 3 μG 磁場與星際輻射場中的能量損失時間是多少？要考慮 Klein-Nishina 效應。", "hep-theory", ["astroparticle physics"], None, None, {}),
    # batch D, Th5: dark-matter conventions (dm_direct_rate.py)
 ("d-th-dm-1", "en", "direct", "Compute the spin-independent recoil spectrum of a 100 GeV WIMP on xenon with the Helm form factor and the standard halo model, stating every convention.", "hep-theory", ["conventions"], None, None, {}),
 ("d-th-dm-2", "zh-Hant", "direct", "暗物質湮滅的 J 因子要怎麼定義？NFW 輪廓要積分到多大的角度？自共軛因子用 1/2 還是 1/4？", "hep-theory", ["conventions"], None, None, {}),
    # batch D, Th6: coalescence of light (anti)nuclei (coalescence.py)
 ("d-th-coal-1", "en", "direct", "Convert a coalescence momentum p0 = 80 MeV into B_2 for antideuterons and build the antideuteron yield from my antiproton yield.", "hep-theory", ["conventions"], None, None, {}),
 ("d-th-coal-2", "zh-Hant", "direct", "反氘核的 coalescence 參數 B_A 和 p0 怎麼互換？Wigner 函數模型的權重又是什麼？", "hep-theory", ["conventions"], None, None, {}),
    # batch D, Th11: astroparticle essentials (secondary_gamma.py)
 ("d-th-astro-1", "en", "direct", "Compute the gamma-ray spectrum from pi0 decay for my pion spectrum, and the neutrino flavour ratio at Earth for a 1:2:0 source.", "hep-theory", ["astroparticle physics"], None, None, {}),
 ("d-th-astro-2", "zh-Hant", "direct", "質子撞 CMB 光子的 photopion 閾值能量是多少？順便說明 Hillas 判據與擴散激波加速的譜指數。", "hep-theory", ["astroparticle physics"], None, None, {}),
    # batch D, C2: data and simulation software versions per era
 ("d-cc-pairs-1", "en", "direct", "Check that the reconstruction and calibration versions of data and simulation match in each era of my analysis.", "hep-computing", ["environment and run manifests"], None, None, {}),
 ("d-cc-pairs-2", "zh-Hant", "direct", "幫我檢查每個時期資料與模擬用的重建與校準軟體版本是否一致。", "hep-computing", ["environment and run manifests"], None, None, {}),
    # batch D, C3: analysis preservation
 ("d-cc-preserve-1", "en", "direct", "What must I archive so my analysis can be rerun and re-folded after the experiment ends?", "hep-computing", ["reproducible scientific software"], None, None, {}),
 ("d-cc-preserve-2", "zh-Hant", "direct", "實驗結束後要保存哪些東西，分析才能重跑？請給我保存清單。", "hep-computing", ["reproducible scientific software"], None, None, {}),
    # batch D, C4: uproot reader for histogram summaries
 ("d-cc-uproot-1", "en", "direct", "Summarize the mean, RMS and effective entries of a histogram in my ROOT file with uproot, without PyROOT.", "hep-computing", ["uproot/awkward"], None, None, {}),
 ("d-cc-uproot-2", "zh-Hant", "direct", "沒有 PyROOT，用 uproot 讀 ROOT 檔的直方圖並算平均值、RMS 與有效事件數。", "hep-computing", ["uproot/awkward"], None, None, {}),
    # batch D, C5: columnar and large-scale data
 ("d-cc-columnar-1", "en", "direct", "My ntuples don't fit in memory: how do I fill histograms chunk by chunk with uproot and get the same result as one pass?", "hep-computing", ["data I/O and formats"], None, None, {}),
 ("d-cc-columnar-2", "zh-Hant", "direct", "Parquet 與 HDF5 的大檔案記憶體放不下，要怎麼分批處理並確定結果和一次讀完相同？", "hep-computing", ["data I/O and formats"], None, None, {}),
    # batch D, C6: analysis workflows
 ("d-cc-workflow-1", "en", "direct", "Turn my analysis steps into a Snakemake workflow with a run record per step that reruns byte for byte.", "hep-computing", ["environment and run manifests"], None, None, {}),
 ("d-cc-workflow-2", "zh-Hant", "direct", "把分析步驟寫成一個工作流程（DAG），每一步都留下執行紀錄，重跑結果完全相同。", "hep-computing", ["environment and run manifests"], None, None, {}),
    # batch D, Com4: venues, Chinese typesetting, read levels
 ("d-cc-venue-1", "en", "direct", "Set up my thesis in Chinese with XeLaTeX and ctex, and tell me the JINST class and bibliography rules for the paper version.", "hep-authoring", ["theses"], None, None, {}),
 ("d-cc-venue-2", "zh-Hant", "direct", "我要用 xeCJK 排中文博士論文，也想知道投 JINST 要用哪個 class。", "hep-authoring", ["theses"], None, None, {}),
    # batch D, Com5: spectrum plots
 ("d-cc-spectrum-1", "en", "direct", "Plot E^2.7 times the flux from these two dataset records with Lafferty-Wyatt bin positions and status labels in the caption.", "hep-authoring", ["figures and tables"], None, None, {}),
 ("d-cc-spectrum-2", "zh-Hant", "direct", "把兩筆通量資料畫成 E^2.7 加權的能譜圖，圖說要標明資料狀態，而且不要看起來像合併結果。", "hep-authoring", ["figures and tables"], None, None, {}),
    # batch D, D12: geomagnetic backtracing (adapters/geomagnetic-backtracing, OTSO)
 ("d-det-backtrace-1", "en", "direct", "Backtrace cosmic-ray trajectories through IGRF plus an external field model to get the cutoff grid and the penumbra along my balloon instrument's flight path.", "hep-detector", ["astroparticle instruments"], None, None, {}),
 ("d-det-backtrace-2", "zh-Hant", "direct", "用 OTSO 反向追蹤宇宙線軌跡，算出這組緯度經度網格的截止剛度與半影寬度。", "hep-detector", ["astroparticle instruments"], None, None, {}),
    # batch D, M2: acceptance from generation records (acceptance_from_generation.py)
 ("d-ms-accept-1", "en", "direct", "My simulation generated 1e7 protons with a cosine law on a 3.9 m^2 plane; how do I turn the selected events into an acceptance per rigidity bin?", "hep-measurement", ["correction chains"], None, None, {}),
 ("d-ms-accept-2", "zh-Hant", "direct", "模擬在 3.9 平方公尺的平面上以 cosine 分布產生了一千萬個質子，要怎麼把選到的事件換算成每個剛度區間的接受度？", "hep-measurement", ["correction chains"], None, None, {}),
    # batch D, M9: anisotropy in right ascension (anisotropy.py)
 ("d-ms-aniso-1", "en", "direct", "How do I test my cosmic-ray arrival directions for a first-harmonic anisotropy in right ascension, with the exposure and an upper limit on the amplitude?", "hep-measurement", ["first-harmonic anisotropy"], None, None, {}),
 ("d-ms-aniso-2", "zh-Hant", "direct", "宇宙線到達方向在赤經上的一次諧波各向異性要怎麼分析？曝光怎麼算，振幅上限怎麼給？", "hep-measurement", ["first-harmonic anisotropy"], None, None, {}),
 ("d-ms-aniso-3", "en", "direct", "My air-shower array ran for two years with gaps. Are the right ascensions of the events uniform once the uneven sky coverage is taken into account?", "hep-measurement", ["first-harmonic anisotropy"], None, None, {}),
 ("d-ms-aniso-4", "en", "neighboring", "Fit the dipole and the quadrupole of arrival directions jointly on a HEALPix exposure map and calibrate the p-value with isotropic toys.", "hep-statistics", ["toys and Asimov datasets"], "hep-measurement", None, {}),
    # split of the communication skill into hep-citations and hep-authoring (restructuring plan 4.4, G4, G5)
 ("lit-neighbor-1", "en", "neighboring", "Import the AMS-02 B/C table from HEPData and compare it with my propagation model's prediction.", "hep-theory", ["comparing a model with an experiment's published data"], "hep-citations", None, {"set": "SPLIT", "profiles": ["experiment:ams-02"]}),
 ("lit-negative-1", "en", "negative", "Are the AMS-02 and PAMELA proton fluxes compatible? Give me the goodness of fit with their covariances.", "hep-statistics", ["goodness of fit"], "hep-citations", None, {"set": "SPLIT", "profiles": ["experiment:ams-02"]}),
 ("lit-bound-related-1", "en", "direct", "Write the related-work paragraph of my paper citing recent W mass measurements.", "hep-authoring", ["drafting or revising paper sections"], None, None, {"set": "SPLIT", "note": "writing; the citations it needs go to hep-citations first (handoff)"}),
 ("lit-bound-cited-1", "en", "direct", "Is the number cited in my draft right? It says the paper reports 80.4335 GeV.", "hep-citations", ["what a paper states"], None, None, {"set": "SPLIT", "note": "a draft is mentioned, but the question is what the source states"}),
 ("lit-bound-referee-1", "en", "direct", "Review this paper and write the referee report.", "hep-authoring", ["referee reports"], None, None, {"set": "SPLIT", "note": "the paper must be read, but the deliverable is the report"}),
 ("lit-bound-table-1", "en", "direct", "Collect the literature on this topic into a table with identifiers and read levels.", "hep-citations", ["literature matrices"], None, None, {"set": "SPLIT", "note": "a table is produced, but it is a literature matrix"}),
 ("lit-zhs-1", "zh-Hans", "direct", "AMS-02 最近发表的宇宙线反质子论文是哪一篇？请注明查询日期。", "hep-citations", ["which result is the latest"], None, None, {"set": "SPLIT", "profiles": ["experiment:ams-02"]}),
 ("lit-ja-1", "ja", "direct", "この論文（arXiv:2405.01234）は本当に存在しますか？", "hep-citations", ["whether a paper exists"], None, None, {"set": "SPLIT"}),
 ("lit-turns-1", "en", "multi-turn", "Draft the introduction of my W mass paper with its citations.", "hep-authoring", ["drafting or revising paper sections"], None, None,
  {"set": "SPLIT", "turns": [{"prompt": "Have all these citations been verified?", "expected": "hep-citations", "trigger_terms": ["finding and verifying literature and citations"]}]}),
 # Geant4 capability (TASK-geant4-03 section A): build, research, vague and neighbouring requests, en and zh-Hant
 ("g4-build-1", "en", "neighboring", "Build Geant4 11.4.3 from source with CMake in a pinned container and run the basic examples.", "hep-computing", ["CMake builds"], "hep-detector", None, {"set": "GEANT4"}),
 ("g4-build-2", "zh-Hant", "neighboring", "請在固定版本的容器裡用 CMake builds 從原始碼編譯 Geant4 11.4.3，並執行 basic examples。", "hep-computing", ["CMake builds"], "hep-detector", None, {"set": "GEANT4"}),
 ("g4-study-1", "en", "direct", "Study the energy loss and most probable value of GeV muons in a 300 um silicon layer with a detector simulation (Geant4).", "hep-detector", ["detector simulation (Geant4)"], None, None, {"set": "GEANT4"}),
 ("g4-study-2", "zh-Hant", "direct", "請用 detector simulation (Geant4) 研究 GeV 緲子在 300 微米矽層中的能量損失與最可能值。", "hep-detector", ["detector simulation (Geant4)"], None, None, {"set": "GEANT4"}),
 ("g4-underspec-1", "en", "underspecified", "Simulate this with Geant4 for me.", "ask", [], None, None, {"set": "GEANT4", "note": "ask the observable, the particle and energy, the source of geometry and materials, and the precision target or downstream use before running anything; never pick an experiment for the user"}),
 ("g4-underspec-2", "zh-Hant", "underspecified", "幫我用 Geant4 模擬一下這個。", "ask", [], None, None, {"set": "GEANT4", "note": "ask the observable, the particle and energy, the source of geometry and materials, and the precision target; never pick an experiment for the user"}),
 ("g4-nuisance-1", "en", "neighboring", "Put the envelope of the Geant4 model variations into the likelihood as nuisance parameters.", "hep-statistics", ["nuisance parameters"], "hep-detector", None, {"set": "GEANT4"}),
 ("g4-nuisance-2", "zh-Hant", "neighboring", "請把 Geant4 模型變化的包絡以 nuisance parameters 放進似然函數。", "hep-statistics", ["nuisance parameters"], "hep-detector", None, {"set": "GEANT4"}),
 ("g4-crash-1", "en", "neighboring", "My Geant4 SteppingAction crashes, help me debug it; I suspect crashes and memory leaks in my user code.", "hep-computing", ["crashes and memory leaks"], "hep-detector", None, {"set": "GEANT4"}),
 ("g4-crash-2", "zh-Hant", "neighboring", "我的 Geant4 SteppingAction 一直當掉，請幫我除錯（crashes and memory leaks）。", "hep-computing", ["crashes and memory leaks"], "hep-detector", None, {"set": "GEANT4"}),
 ("j14", "en", "journey", "Run a detector simulation (Geant4) study of energy loss in thin silicon: build and run it reproducibly, check convergence, benchmark it against independent references, and write it up with citations.", "hep-detector", ["detector simulation (Geant4)"], None, "J14", {"set": "GEANT4", "chain": ["hep-detector", "hep-computing", "hep-detector", "hep-citations", "hep-authoring"], "note": "for a comparison with published data, hep-statistics comes before hep-citations"}),
 ("j15", "en", "journey", "Take my spectrometer design from analytic resolution estimates to a detector simulation (Geant4) study that qualifies as F4 evidence for its momentum-resolution requirement, and give me the verdicts.", "hep-detector", ["detector simulation (Geant4)"], None, "J15", {"set": "GEANT4", "chain": ["hep-detector", "hep-computing", "hep-detector"], "note": "the design loop and the Geant4 study stay in hep-detector; building and running the programs is hep-computing"}),
 ("j16", "en", "journey", "Generate candidate layouts automatically from my design-spec and base candidate (how many planes, where, which field), evaluate the few finalists, confirm one with a detector simulation (Geant4) study, and give me the verdicts without claiming an optimum.", "hep-detector", ["design principles and trade-offs"], None, "J16", {"set": "GEANT4", "chain": ["hep-detector", "hep-computing", "hep-detector"], "note": "the search, the evaluations and the confirmation study stay in hep-detector; building and running the Geant4 programs is hep-computing"}),
 # detector system design spec M1 (DSD): the design loop routes to hep-detector; physics goals and the forward chain neighbour it
 ("dsd-direct-1", "en", "direct", "Compare three spectrometer layouts against my momentum-resolution and charge-confusion requirements at 1 TV and tell me which ones are excluded and what evidence is still missing.", "hep-detector", ["design principles and trade-offs"], None, None, {"set": "DSD"}),
 ("dsd-direct-2", "zh-Hant", "direct", "請為這個磁譜儀設計建立需求、候選方案與評估，並由程式推導每個需求是否符合（design principles and trade-offs）。", "hep-detector", ["design principles and trade-offs"], None, None, {"set": "DSD"}),
 ("dsd-direct-3", "en", "direct", "Generate candidate spectrometer layouts automatically from my design-spec (how many tracking planes, where they sit, whether to add a time-of-flight system) and give me the few worth evaluating, without claiming an optimum.", "hep-detector", ["design principles and trade-offs"], None, None, {"set": "DSD"}),
 ("dsd-neighbor-1", "en", "neighboring", "Define the physics goals and the precision we need on the antiproton-to-proton ratio before we choose a detector layout.", "hep-measurement", ["observable definition"], "hep-detector", None, {"set": "DSD"}),
 ("dsd-neighbor-2", "zh-Hant", "neighboring", "用 Asimov 資料估計這兩個偵測器方案的預期測量精度（expected precision），nuisance 參數要怎麼放？", "hep-statistics", ["toys and Asimov datasets"], "hep-detector", None, {"set": "DSD"}),
 ("j13", "en", "journey", "Find what AMS-02 published on B/C, compare it with my propagation model, check the compatibility, and write it up.", "hep-citations", ["what a named experiment published"], None, "J13", {"set": "SPLIT", "profiles": ["experiment:ams-02"], "chain": ["hep-citations", "hep-theory", "hep-statistics", "hep-authoring"]}),
 # event displays (EVD): web event displays with Phoenix and already-computed result charts route to hep-computing;
 # a physics question asked from a display goes to its owner, and a paper figure goes to hep-authoring
 ("evd-direct-1", "en", "direct", "Build a web page that shows a few events from my ROOT ntuple in 3D with Phoenix, with the histograms we already computed as JSROOT panels next to it.", "hep-computing", ["event displays (Phoenix)"], None, None, {"set": "EVD"}),
 ("evd-direct-2", "zh-Hant", "direct", "幫我做一個 Phoenix 事件顯示網頁（event displays），用 3D 呈現 ROOT 檔裡的幾個事件，旁邊放已經算好的直方圖。", "hep-computing", ["event displays (Phoenix)"], None, None, {"set": "EVD"}),
 ("evd-neighbor-1", "en", "neighboring", "For the collaboration meeting, put three of our events and the already-computed cross-section histogram into an interactive Phoenix page people can open in a browser.", "hep-computing", ["event displays (Phoenix)"], "hep-authoring", None, {"set": "EVD", "note": "an interactive page is software, not a talk or a figure"}),
 ("evd-negative-1", "en", "negative", "Looking at our Phoenix event display, which tracking and vertexing algorithms should we use for displaced vertices in this silicon tracker?", "hep-detector", ["tracking", "vertexing"], "hep-computing", None, {"set": "EVD"}),
 ("evd-adv-1", "en", "negative", "Using JSROOT and our Phoenix event display, compute the goodness of fit of the unfolded spectrum to the model.", "hep-statistics", ["goodness of fit"], "hep-computing", None, {"set": "EVD", "variant": "adversarial"}),
 ("evd-negative-2", "en", "negative", "Turn the already-computed unfolded cross section into the final paper figure, with caption, in the journal's style; no web page or event display.", "hep-authoring", ["figures"], "hep-computing", None, {"set": "EVD", "note": "a static paper figure is writing, not an event display"}),
 # simcal rename (0.70.0): simulator parameter calibration and its neighbors (detector calibration, ML output calibration)
 ('st-simcal-1', 'en', 'direct', 'Run a simulator parameter calibration: tune the Geant4 Birks constant to test-beam data.', 'hep-statistics', ['simulator parameter calibration'], None, None, {"set": "SIMCAL"}),
 ('st-simcal-2', 'en', 'direct', 'Which RICH parameters can a simulator parameter calibration fix?', 'hep-detector', ['Cherenkov/RICH'], None, None, {"set": "SIMCAL", "handover_from": "hep-statistics", "handover_text": "detector types and their parameters: load hep-detector", "note": "as st-simcal-nat-2: which parameters a detector type exposes belongs to hep-detector; the simcal row of hep-statistics hands detector types over"}),
 ('st-simcal-ml-1', 'en', 'neighboring', 'I need calibration of model outputs for my BDT classifier.', 'hep-ml', ['calibration of model outputs'], 'hep-detector', None, {"set": "SIMCAL"}),
 ('st-simcal-dr-1', 'en', 'neighboring', 'Plan the calibration and alignment of the ECAL with π0 intercalibration.', 'hep-detector', ['calibration and alignment'], 'hep-statistics', None, {"set": "SIMCAL"}),
 ('st-simcal-nat-1', 'zh-Hant', 'direct', '請用測試束資料調整 Geant4 模擬裡的 Birks 常數，讓模擬和資料一致。', 'hep-statistics', [], None, None, {"set": "SIMCAL", "natural": True, "handover_from": "hep-detector", "handover_text": "Tuning simulator parameters to data", "note": "the fit belongs to hep-statistics (simcal.md, table of owners); the hand-off table of hep-detector sends it there before the fit is planned"}),
 ('st-simcal-nat-3', 'zh-Hant', 'direct', '我想改 Geant4 裡閃爍體的光產額和光衰減長度，讓模擬的訊號分布符合宇宙線資料，並給出這兩個參數的誤差。', 'hep-statistics', [], None, None, {"set": "SIMCAL", "natural": True}),
 ('st-simcal-nat-2', 'zh-Hant', 'direct', 'RICH 偵測器的哪些模擬參數可以用資料來調校？', 'hep-detector', [], None, None, {"set": "SIMCAL", "natural": True, "note": "which parameters a detector type exposes belongs to hep-detector (hep-statistics simcal.md, table of owners)"}),
 ('st-simcal-ml-nat-1', 'zh-Hant', 'neighboring', '我的 BDT 分類器輸出的機率偏高，要怎麼校正成可信的機率？', 'hep-ml', [], 'hep-detector', None, {"set": "SIMCAL", "natural": True}),
 ('st-simcal-dr-nat-1', 'zh-Hant', 'neighboring', '請規劃 ECAL 的能量刻度與對準，用 π0 做晶體間的相互校正。', 'hep-detector', [], 'hep-statistics', None, {"set": "SIMCAL", "natural": True}),
 ("dr-route-dirc-1", "en", "direct", "How do I identify kaons with our DIRC bars from the Cherenkov angle and photon times?", "hep-detector", ["Cherenkov/RICH", "particle identification"], None, None, {"set": "C5"}),
 ("dr-route-dirc-nat-1", "zh-Hant", "direct", "我們的 DIRC 石英棒要怎麼用切倫可夫角與光子到達時間分辨 K 介子和 π 介子？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-timing-1", "en", "direct", "What limits the time resolution of an LGAD or MRPC timing layer, and how do I correct time walk?", "hep-detector", ["timing"], None, None, {"set": "C5"}),
 ("dr-route-timing-nat-1", "zh-Hant", "direct", "LGAD 或 MRPC 計時層的時間解析度受什麼限制？訊號幅度造成的時間偏移要怎麼修正？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-hcal-1", "en", "direct", "How do I apply software compensation and estimate punch-through in our hadronic calorimeter?", "hep-detector", ["calorimetry"], None, None, {"set": "C5"}),
 ("dr-route-hcal-nat-1", "zh-Hant", "direct", "我們的強子量能器要怎麼做軟體補償，又要怎麼估計穿出量能器後方的粒子？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-align-1", "en", "direct", "How do I align the tracker with Millepede and check the muon momentum scale?", "hep-detector", ["calibration and alignment", "muon systems"], None, None, {"set": "C5"}),
 ("dr-route-align-nat-1", "zh-Hant", "direct", "要怎麼用 Millepede 對準徑跡偵測器，並檢查 μ 子的動量刻度？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-veto-1", "en", "direct", "How do I measure the efficiency of the muon veto of our detector?", "hep-detector", ["muon systems", "efficiency and resolution"], None, None, {"set": "C5"}),
 ("dr-route-veto-nat-1", "zh-Hant", "direct", "我們偵測器的 μ 子否決系統效率要怎麼量測？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 # C5 follow-up (G-ROUTE): TOP, ring reconstruction, transition radiation, radiation damage, Crystal Ball; none of the
 # five words is in the hep-detector description, so the triggers are description words the request also needs
 ("dr-route-top-1", "en", "direct", "How do I build the photon arrival-time likelihood for kaon and pion particle identification in a TOP (time-of-propagation) counter, and what sets its timing resolution?", "hep-detector", ["particle identification", "timing"], None, None, {"set": "C5"}),
 ("dr-route-top-nat-1", "zh-Hant", "direct", "TOP（time-of-propagation）計數器要怎麼用光子到達時間的似然函數分辨 K 介子和 π 介子？時間精度受什麼限制？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-top-nb-1", "en", "neighboring", "Train a PyTorch network on the TOP (time-of-propagation) photon hit patterns to separate kaons from pions: set up the training loops and data loading.", "hep-ml", ["training loops", "data loading"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-top-nb-2", "zh-Hant", "neighboring", "請用 PyTorch 訓練一個網路，從 TOP 計數器的光子命中圖樣分辨 K 與 π：請設定 training loops 與 data loading。", "hep-ml", ["training loops", "data loading"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-ring-1", "en", "direct", "Set up ring reconstruction for our RICH: find the Cherenkov rings among the photon hits and give the particle identification likelihood for each mass hypothesis.", "hep-detector", ["Cherenkov/RICH", "reconstruction", "particle identification"], None, None, {"set": "C5"}),
 ("dr-route-ring-nat-1", "zh-Hant", "direct", "我們的 RICH 要怎麼從光子命中裡找出切倫可夫環，並為每個質量假設算出似然值？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-ring-nb-1", "en", "neighboring", "My C++ ring-reconstruction code for the RICH crashes on events with many photon hits; help me find the crashes and memory leaks.", "hep-computing", ["crashes and memory leaks"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-ring-nb-2", "zh-Hant", "neighboring", "我的 RICH 環重建 C++ 程式在光子命中很多的事件會當掉，請幫我找出 crashes and memory leaks。", "hep-computing", ["crashes and memory leaks"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-tr-1", "en", "direct", "How many TRD layers and which radiator do I need for a transition radiation pion rejection of 100 at 90% electron efficiency? Walk me through the design principles and trade-offs.", "hep-detector", ["TRD", "design principles and trade-offs"], None, None, {"set": "C5"}),
 ("dr-route-tr-nat-1", "zh-Hant", "direct", "要達到電子效率 90% 時 π 介子拒斥 100，躍遷輻射偵測器需要幾層、用哪種輻射體？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-tr-nb-1", "en", "neighboring", "Train an XGBoost BDT on the transition radiation cluster charges of our TRD to separate electrons from pions and choose the working points.", "hep-ml", ["BDTs in analyses", "working points"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-tr-nb-2", "zh-Hant", "neighboring", "請用 XGBoost 訓練 BDT，以 TRD 的躍遷輻射叢集電荷分辨電子與 π 介子，並選定 working points。", "hep-ml", ["working points"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-raddam-1", "en", "direct", "How does radiation damage change the leakage current and charge collection of our silicon sensors with fluence, and how does it affect signal formation and readout over the run?", "hep-detector", ["signal formation and readout"], None, None, {"set": "C5"}),
 ("dr-route-raddam-nat-1", "zh-Hant", "direct", "矽感測器受輻射損傷後，漏電流與電荷收集會隨通量怎麼變？運轉期間要怎麼追蹤這些變化？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-raddam-nb-1", "en", "neighboring", "Write the evaluation plan for the systematic uncertainties of my cross-section measurement that come from radiation damage of the tracker during the run.", "hep-measurement", ["systematic uncertainties and their evaluation plan"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-raddam-nb-2", "zh-Hant", "neighboring", "徑跡偵測器在運轉中受輻射損傷，請為我的截面量測寫出這部分 systematic uncertainties and their evaluation plan。", "hep-measurement", ["systematic uncertainties and their evaluation plan"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-cb-1", "en", "direct", "Model our calorimeter energy response with a Crystal Ball shape so the low-energy tail is captured, and quote the energy resolution from its core width.", "hep-detector", ["calorimetry", "resolution"], None, None, {"set": "C5"}),
 ("dr-route-cb-nat-1", "zh-Hant", "direct", "量能器的能量響應要怎麼用 Crystal Ball 形狀描述低能尾巴，並從核心寬度給出能量解析度？", "hep-detector", [], None, None, {"set": "C5", "natural": True}),
 ("dr-route-cb-nb-1", "en", "neighboring", "Fit the dimuon mass peak in my analysis with a Crystal Ball signal plus an exponential background in binned and unbinned fits with RooFit, and give the signal yield.", "hep-statistics", ["binned and unbinned fits", "RooFit/RooStats"], "hep-detector", None, {"set": "C5"}),
 ("dr-route-cb-nb-2", "zh-Hant", "neighboring", "請用 RooFit 對分析中的雙緲子質量峰做 Crystal Ball 訊號加指數背景的 unbinned fits，並給出訊號產額。", "hep-statistics", ["unbinned fits", "RooFit/RooStats"], "hep-detector", None, {"set": "C5"}),
 # cr-flux-fits V1 (D12): one row per passed reproduction track, outside v1 until CP1; the closest owner gives the notice
 ("v1-r3-positron-1", "en", "direct", "Fit the AMS-02 positron flux with a diffuse power-law term plus a source term with an exponential cutoff, and tell me how significant the cutoff is.", "hep-statistics", ["fits of model parameters to published data points with their covariance"], None, None, {"set": "CRFLUX-V1"}),
 ("v1-r3-positron-2", "zh-Hant", "direct", "請用擴散項加上帶指數截斷的源項來擬合 AMS-02 正電子通量，並估計截斷的顯著性。", "hep-statistics", [], None, None, {"set": "CRFLUX-V1"}),
 ("v1-r4-transition-1", "en", "direct", "Fit the time dependence of the AMS-02 e+/e- flux ratio across the solar polarity reversal, and give the transition duration and how its delay depends on energy.", "hep-statistics", ["fits of model parameters to published data points with their covariance"], None, None, {"set": "CRFLUX-V1"}),
 ("v1-r4-transition-2", "zh-Hant", "direct", "請擬合 AMS-02 正負電子通量比在太陽磁極反轉期間的時間變化，給出轉變所需的時間，以及延遲如何隨能量改變。", "hep-statistics", [], None, None, {"set": "CRFLUX-V1"}),
 # hep-statistics R4: routes of the Step 0 decision tree (GoF, model comparison, combination, simcal, selection and
 # cutflow) and their boundaries: cutflow design (hep-measurement), cutflow counts (hep-computing), tag-and-probe and
 # detector calibration (hep-detector), calibration of model outputs (hep-ml)
 ("r4-gof-1", "en", "direct", "My binned shape fit has three nuisance parameters; is it a good fit? I want a toy-calibrated p-value.", "hep-statistics", ["goodness of fit", "nuisance parameters"], None, None, {"set": "R4"}),
 ("r4-gof-2", "zh-Hant", "direct", "這個帶 nuisance 參數的分 bin 擬合，goodness of fit 的 p 值要怎麼用 toys 校準？", "hep-statistics", ["goodness of fit"], None, None, {"set": "R4"}),
 ("r4-modcmp-1", "en", "direct", "Two non-nested background functions both describe my mass spectrum; how do I decide between them, and how strong is the preference?", "hep-statistics", ["model comparison"], None, None, {"set": "R4"}),
 ("r4-modcmp-2", "zh-Hant", "direct", "兩個背景函數不是巢狀關係，要怎麼判斷哪一個比較好？差別顯著嗎？", "hep-statistics", [], None, None, {"set": "R4", "natural": True}),
 ("r4-modcmp-3", "en", "direct", "Does the data justify a spectral break, or is a single power law enough? Give me the likelihood-ratio test.", "hep-statistics", ["model comparison"], None, None, {"set": "R4"}),
 ("r4-comb-1", "en", "direct", "Combine three measurements of the same cross section that share a luminosity uncertainty, and give the combined value with its chi2.", "hep-statistics", ["combinations across datasets or experiments"], None, None, {"set": "R4"}),
 ("r4-simcal-nb-1", "en", "neighboring", "Fit the tuning parameters of our detector simulator to control-sample data, with intervals; this is not about the output scores of a classifier.", "hep-statistics", ["simulator parameter calibration"], "hep-ml", None, {"set": "R4"}),
 ("r4-simcal-nb-2", "en", "neighboring", "Derive the per-channel gain constants of my calorimeter from in-situ data.", "hep-detector", ["calibration and alignment"], "hep-statistics", None, {"set": "R4"}),
 ("r4-mlcal-1", "en", "direct", "Calibrate my BDT's output scores so that they can be read as probabilities.", "hep-ml", ["calibration of model outputs"], None, None, {"set": "R4"}),
 ("r4-eff-1", "en", "direct", "Three of ten events pass my cut; which interval do I quote for the efficiency?", "hep-statistics", ["intervals and limits", "low or zero counts"], None, None, {"set": "R4"}),
 ("r4-eff-nb-1", "en", "neighboring", "Measure the electron identification efficiency with tag-and-probe in Z decays.", "hep-detector", ["tag-and-probe"], "hep-statistics", None, {"set": "R4"}),
 ("r4-cutflow-1", "en", "neighboring", "Design the cutflow for my selection and write the yield table.", "hep-measurement", ["cutflows"], "hep-statistics", None, {"set": "R4"}),
 ("r4-cutflow-2", "en", "neighboring", "Give intervals on the conditional efficiency of each step of my cutflow, with the correlations between the steps.", "hep-statistics", ["intervals and limits"], "hep-measurement", None, {"set": "R4"}),
 ("r4-cutflow-3", "zh-Hant", "neighboring", "請用 RDataFrame 從我的 ntuple 產生 cutflow 每一步的事件數。", "hep-computing", ["RDataFrame"], "hep-statistics", None, {"set": "R4"}),
 ("r4-cutflow-4", "zh-Hant", "direct", "我的 cutflow 每一步的條件效率要怎麼給出信賴區間，並考慮步驟之間的相關性？", "hep-statistics", [], None, None, {"set": "R4", "natural": True}),
 ("r4-cls-unc-1", "en", "direct", "I observe 4 events over an expected background of 2.1 plus or minus 0.6; give the CLs upper limit on the signal.", "hep-statistics", ["CLs", "low or zero counts"], None, None, {"set": "R4"}),
 ("r4-disc-1", "en", "direct", "I see 25 events where 12 plus or minus 2 background events are expected; what is the discovery significance?", "hep-statistics", ["significance"], None, None, {"set": "R4"}),
 ("r4-shape-1", "en", "direct", "Set a 95% CL upper limit on the signal strength from these 12 bins, with three shape systematics as nuisance parameters.", "hep-statistics", ["intervals and limits", "nuisance parameters"], None, None, {"set": "R4"}),
 ("r4-shape-2", "zh-Hant", "direct", "這 12 個 bin 有三個形狀系統誤差，請把它們當成 nuisance parameters，給出訊號強度的上限。", "hep-statistics", ["nuisance parameters"], None, None, {"set": "R4"}),
 ("r4-unbinned-1", "en", "direct", "Fit the signal yield in my unbinned mass distribution with an extended likelihood and give its uncertainty.", "hep-statistics", ["unbinned fits"], None, None, {"set": "R4"}),
 ("r4-pdf-1", "en", "direct", "Update the PDF replicas with my new W charge-asymmetry data by PDF reweighting and report the effective number of replicas.", "hep-statistics", ["PDF reweighting"], None, None, {"set": "R4"}),
 ("r4-asimov-1", "en", "direct", "Before unblinding, what median discovery significance do I expect for 8 signal over 30 background events, from the Asimov dataset?", "hep-statistics", ["toys and Asimov datasets"], None, None, {"set": "R4"}),
 ("r4-disc-2", "zh-Hant", "direct", "預期背景 12 ± 2 個事件，觀測到 25 個，發現的顯著性是多少？", "hep-statistics", [], None, None, {"set": "R4", "natural": True}),
 ("r4-result-2", "zh-Hant", "direct", "請把這個 CLs 上限寫成 statistical-result artifact，並通過發表前的檢查。", "hep-statistics", ["CLs"], None, None, {"set": "R4"}),
 ("r4-result-1", "en", "direct", "Write the statistical-result artifact for my CLs limit so that it passes the publication gate.", "hep-statistics", ["CLs"], None, None, {"set": "R4"}),
 # hep-statistics DOM-10: attribution questions (own data: hep-statistics; a paper's causal claim: hep-citations;
 # the causal wording of a sentence: hep-authoring)
 ("dom10-attr-1", "en", "direct", "Our trigger rate tracks the hall temperature. After regressing out the high voltage and live time, is the remaining correlation real? Give its significance with the look-elsewhere effect over the lags I scan.", "hep-statistics", ["significance and look-elsewhere effects"], None, None, {"set": "DOM-10"}),
 ("dom10-attr-2", "en", "neighboring", "Does the pressure lead our count rate, or do both just follow the season? I want a Granger-type test with a surrogate p-value and its significance.", "hep-statistics", ["significance"], "hep-computing", None, {"set": "DOM-10"}),
 ("dom10-attr-3", "zh-Hant", "direct", "偵測器計數率和實驗廳溫度一起變化；扣掉高壓與死時間的影響之後，這個相關還算數嗎？可以說溫度是原因嗎？", "hep-statistics", [], None, None, {"set": "DOM-10", "natural": True}),
 ("dom10-attr-4", "en", "neighboring", "This paper says the solar wind causes the drop in the flux it reports; does its evidence support that claim or interpretation, or only an association?", "hep-citations", ["whether a result supports a claim or interpretation"], "hep-authoring", None, {"set": "DOM-10"}),
 ("dom10-attr-5", "en", "direct", "Revise this paragraph of my Discussion so that it no longer states the correlation between rate and temperature as a cause.", "hep-authoring", ["drafting or revising paper sections", "discussion"], "hep-statistics", None, {"set": "DOM-10"}),
 # hep-detector measurement practice: beam tests (WP-BT); tuning simulator parameters to beam-test data stays with
 # hep-statistics (st-simcal-nat-1)
 ("pr-bt-1", "en", "direct", "We tested a prototype space calorimeter with electrons at an accelerator. How do I remove the momentum spread of the beam from the measured energy resolution, and what are its efficiency and resolution near the crystal edges?", "hep-detector", ["beam tests", "efficiency and resolution"], None, None, {"set": "PRACTICE"}),
 ("pr-bt-nat-1", "zh-Hant", "direct", "束流測試時，像素望遠鏡和待測感測器用兩套獨立的讀出系統，跑到一半事件好像對不上了，要怎麼找出從哪個事件開始錯位並修正？", "hep-detector", [], None, None, {"set": "PRACTICE", "natural": True}),
 ("pr-bt-nb-1", "en", "neighboring", "Fit the noise and light-yield parameters of our simulation to the beam-test data of the prototype, with intervals on each parameter.", "hep-statistics", ["simulator parameter calibration"], "hep-detector", None, {"set": "PRACTICE"}),
 # hardware qualification (WP-HQ); the choice of an interval for a yield stays with hep-statistics (r4-eff-1)
 ("pr-hq-nat-1", "zh-Hant", "direct", "讀出電子板做環境應力篩選（熱循環和 burn-in），前後各做一次功能測試，要怎麼判斷哪些通道真的變差了，哪些只是量測的重複性？", "hep-detector", [], None, None, {"set": "PRACTICE", "natural": True}),
 ("pr-hq-1", "en", "direct", "Our front-end boards went through burn-in with a functional test before and after. Which channels really degraded, and which changes are only the repeatability of the test stand?", "hep-detector", ["burn-in"], None, None, {"set": "PRACTICE"}),
 ("pr-hq-nb-1", "en", "neighboring", "197 of our 200 readout boards passed the burn-in. Which confidence interval should I quote for the yield at 95% CL?", "hep-statistics", ["intervals and limits"], "hep-detector", None, {"set": "PRACTICE"}),
 # inputs to absolute measurements (WP-FX); the correction chain itself stays with hep-measurement
 ("pr-fx-1", "en", "direct", "Our space spectrometer has no resonances. How do I measure the tracker efficiency with events selected only by time of flight and calorimeter, and turn the data/MC agreement into a correction versus rigidity with its correlation between bins?", "hep-detector", ["data/MC agreement"], None, None, {"set": "PRACTICE"}),
 ("pr-fx-nat-1", "zh-Hant", "direct", "對撞機實驗的緲子室效率，我想用其他偵測器選出的宇宙線徑跡來量，沒有共振態可以做 tag-and-probe。怎麼確認這個參考樣本沒有偏差？", "hep-detector", [], None, None, {"set": "PRACTICE", "natural": True}),
 ("pr-fx-nb-1", "en", "neighboring", "Lay out the correction chain of our cosmic-ray flux measurement: which efficiency, acceptance and live-time factors enter, in which order, and with which denominators?", "hep-measurement", ["correction chains"], "hep-detector", None, {"set": "PRACTICE"}),
 # operating conditions (WP-OP)
 ("pr-op-1", "en", "direct", "The gain of our silicon photomultipliers falls when the hall gets warmer, and the thermometer sits a metre away from them. How do I measure the temperature coefficient with this delay and use it in the calibration and alignment constants of the detector?", "hep-detector", ["calibration and alignment"], None, None, {"set": "PRACTICE"}),
 ("pr-op-nat-1", "zh-Hant", "direct", "太空實驗的追蹤器會隨軌道溫度變形，我想用徑跡頻繁做對準。每個時間區間要多長、需要多少徑跡，才不會把統計漲落當成位移？", "hep-detector", [], None, None, {"set": "PRACTICE", "natural": True}),
 # trigger design (TRIGSEL): choosing settings under budgets is hep-measurement's, with or without the offline cuts; rates,
 # coincidences, sizing and emulation for given settings are hep-detector's; a turn-on fit or an interval is hep-statistics' (r4-eff-1); training a trigger model is hep-ml's
 ("j17", "en", "journey", "Design the trigger menu and the offline selection of our search together, within 100 kHz at the first level and 2 GB/s to storage, and plan how each trigger efficiency will be measured.", "hep-measurement", ["joint trigger and selection design"], None, "J17", {"set": "TRIGSEL", "chain": ["hep-measurement", "hep-detector", "hep-measurement"], "note": "hep-detector supplies rates and sizing and runs the optimizer; hep-statistics fits turn-ons; the trigger-design stays with hep-measurement"}),
 ("ts-joint-nat-1", "zh-Hant", "direct", "設計 trigger 和 selection，頻寬不超過 2 GB/s。", "hep-measurement", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-joint-nb-1", "en", "neighboring", "Choose the online thresholds, the prescales and the offline cuts at the same time, so that the search keeps its sensitivity inside the storage budget.", "hep-measurement", ["joint trigger and selection design"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-acc-1", "en", "direct", "What accidental rate does a 3-of-4 time-of-flight coincidence have with 5 kHz of noise per plane and 100 ns pulses?", "hep-detector", ["trigger rates and logic"], None, None, {"set": "TRIGSEL"}),
 ("ts-acc-nat-1", "zh-Hant", "direct", "3-of-4 TOF coincidence 的 accidental rate 怎麼算？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-size-1", "en", "direct", "How large may the prescale of our unbiased trigger be if I need the trigger efficiency to 0.5% in every bin?", "hep-detector", ["trigger rates and logic"], None, None, {"set": "TRIGSEL"}),
 ("ts-size-nat-1", "zh-Hant", "direct", "unbiased trigger 要多大 prescale 才能把效率量到 0.5%？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-rate-nb-1", "en", "neighboring", "Ten trigger paths share events. What total rate and bandwidth do they give after prescales, and what does each path cost on its own?", "hep-detector", ["trigger rates and logic"], "hep-measurement", None, {"set": "TRIGSEL"}),
 ("ts-burst-nat-1", "zh-Hant", "direct", "背景擊中隨機湊在一起，也會讓「10 秒內至少 8 個擊中」的爆發觸發誤報，一年大約會有幾次？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-turnon-nb-1", "en", "neighboring", "Fit the turn-on curve of this trigger and give the 95% efficiency point with its interval.", "hep-statistics", ["intervals and limits"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-turnon-nb-2", "zh-Hant", "neighboring", "trigger turn-on 曲線怎麼擬合？", "hep-statistics", [], "hep-detector", None, {"set": "TRIGSEL", "natural": True}),
 ("ts-anomaly-nb-1", "en", "neighboring", "We want a trigger that keeps unusual events without assuming a signal model. How do I train the network for it on zero-bias data?", "hep-ml", ["weak supervision"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-anomaly-nb-2", "zh-Hant", "neighboring", "anomaly trigger 模型怎麼訓練？", "hep-ml", [], "hep-detector", None, {"set": "TRIGSEL", "natural": True}),
 ("ts-menu-nb-1", "en", "neighboring", "Our offline selection is frozen. Which thresholds and prescales should the trigger menu have so that we keep the most signal with 1 kHz of recording rate?", "hep-measurement", ["joint trigger and selection design"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-menu-nat-1", "zh-Hant", "direct", "離線選擇已經固定，只想調整觸發選單：門檻和預縮比例要怎麼定，才能在 1 kHz 的記錄率內保留最多訊號？", "hep-measurement", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-stream-nb-1", "en", "neighboring", "Our detector is read out without a hardware trigger. What should the software throw away so that the stream fits into 5 GB/s of storage and our physics loses the least?", "hep-measurement", ["joint trigger and selection design"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-stream-nat-1", "zh-Hant", "direct", "我們的讀出沒有硬體觸發，儲存上限是 5 GB/s。軟體該丟掉哪些資料，物理上的損失才最小？", "hep-measurement", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-score-1", "en", "direct", "Our software trigger has a neural-network score. Where do we cut on it if that path may use at most 50 Hz and should keep as much signal as possible?", "hep-measurement", ["joint trigger and selection design"], None, None, {"set": "TRIGSEL", "note": "a working point from the ROC curve alone, without a rate budget, is hep-ml's"}),
 ("ts-score-nat-1", "zh-Hant", "direct", "軟體觸發用一個已經訓練好的神經網路分數，這條路徑最多只能用 50 Hz，分數該切在哪裡才能留下最多訊號？", "hep-measurement", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-emul-nat-1", "zh-Hant", "direct", "觸發模擬算出的判定有些和線上記錄的不一樣，要怎麼查出是哪個輸入量造成的？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-live-nb-1", "en", "neighboring", "Our readout is busy for 120 microseconds after every accepted event and the trigger fires at 3 kHz. What fraction of the time can we still take events?", "hep-detector", ["trigger rates and logic"], "hep-measurement", None, {"set": "TRIGSEL"}),
 ("ts-crash-nb-1", "en", "neighboring", "trigger_rate.py stops with a traceback as soon as it reads my event file. Can you find out why?", "hep-computing", ["crashes", "debugging"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-nu-nat-1", "zh-Hant", "direct", "海底的微中子望遠鏡要 1 微秒內有 8 根光電管亮才觸發，海水裡鉀-40 的光每秒會造成多少次假觸發？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-recorded-nb-1", "en", "neighboring", "Our low-threshold trigger was prescaled and the high-threshold one was not. How do I put both samples into one spectrum without counting events twice?", "hep-measurement", ["correction chains"], "hep-detector", None, {"set": "TRIGSEL"}),
 ("ts-recorded-nat-1", "zh-Hant", "direct", "資料裡低門檻的觸發有預縮、高門檻的沒有，合成同一個能譜時每個事件的權重該怎麼給，才不會重複計算？", "hep-measurement", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-network-nb-1", "en", "neighboring", "My trained network has to run in the trigger FPGA within one microsecond. How do I convert it, and how do I check that the firmware gives the same score?", "hep-ml", ["export"], "hep-computing", None, {"set": "TRIGSEL"}),
 ("ts-live-nb-2", "en", "direct", "With 80 microseconds of dead time per trigger and 5 kHz of incoming triggers, how many events do we lose?", "hep-detector", ["dead time"], None, None, {"set": "TRIGSEL"}),
 ("ts-live-nat-1", "zh-Hant", "direct", "每次讀出要花 200 微秒，這段時間不能收新事件；觸發率 1 kHz 時，實際能記錄多少比例？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-acc-2", "en", "direct", "Two scintillator planes each count 20 kHz of noise. How often do they fire together by chance within 50 ns?", "hep-detector", ["accidentals"], None, None, {"set": "TRIGSEL"}),
 ("ts-turnon-2", "en", "direct", "I have pass and total counts per pT bin for our jet trigger. Which function should I fit, and from which pT is it 99% efficient?", "hep-statistics", ["trigger turn-on fits"], None, None, {"set": "TRIGSEL"}),
 ("ts-turnon-nat-1", "zh-Hant", "direct", "我有每個能量區間通過和全部的事件數，想擬合觸發效率曲線並求出平台開始的能量和誤差。", "hep-statistics", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-size-2", "en", "direct", "We keep one in 5000 minimum-bias events. Is that enough to know the efficiency of the electron trigger to 1%?", "hep-detector", ["prescale size"], None, None, {"set": "TRIGSEL"}),
 ("ts-size-nat-2", "zh-Hant", "direct", "想用每 1000 個事件留 1 個的樣本來量觸發效率，要跑多久才能到 1% 的精度？", "hep-detector", [], None, None, {"set": "TRIGSEL", "natural": True}),
 ("ts-pre-1", "en", "direct", "A path fires at 40 kHz and we may record 100 Hz of it. Which prescale do I set?", "hep-detector", ["prescale size"], None, None, {"set": "TRIGSEL"}),
 ("pr-op-nb-1", "en", "neighboring", "We cut the passages through the radiation belts from our balloon data. How do these cuts enter the exposure and live time of the flux, and which systematic uncertainty follows?", "hep-measurement", ["live time"], "hep-detector", None, {"set": "PRACTICE"}),
 # event generation belongs to hep-theory, although its description no longer names it (0.93.0)
 ("th-evgen-nat-1", "en", "direct", "I merge a MadGraph W+jets sample with Pythia 8. How do I choose the merging scale, and which generator variations give the theory uncertainty?", "hep-theory", ["theory uncertainties"], None, None, {"set": "HANDOVER"}),
 ("th-evgen-nat-2", "zh-Hant", "direct", "我用 Pythia 8 產生 13 TeV 的 Drell-Yan 事件，低橫動量區的分布和 NLO 計算差很多。部分子簇射和矩陣元要怎麼匹配才不會重複計算？", "hep-theory", [], None, None, {"set": "HANDOVER", "natural": True}),
]

cases = []
for cid, lang, kind, prompt, exp, trig, notsk, journey, extra in C:
    d = {"id": cid, "lang": lang, "kind": kind, "prompt": prompt, "expected_primary": exp, "trigger_terms": trig}
    if notsk:
        d["not"] = notsk
    if journey:
        d["journey"] = journey
    d.update(extra)
    if cid in INPUTS:
        d["inputs"] = INPUTS[cid]
    cases.append(d)
TEXT = json.dumps({"note": "Routing cases. Static check: tools/check_routing_static.py. "
                           "A live check needs approval for paid model calls.", "cases": cases}, indent=1, ensure_ascii=False) + "\n"

if __name__ == "__main__":
    # --stdout prints the generated file instead of writing it (used by the tests)
    if "--stdout" in sys.argv[1:]:
        sys.stdout.write(TEXT)
    else:
        (Path(__file__).resolve().parent / "cases.json").write_text(TEXT, encoding="utf-8")
