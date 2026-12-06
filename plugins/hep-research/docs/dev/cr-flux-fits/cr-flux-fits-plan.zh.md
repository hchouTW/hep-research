# hep-research 的 AMS-02 宇宙線通量擬合能力：核、反質子、正電子與時間變化

| 項目 | 內容 |
|---|---|
| 版本 | r15（定稿），2026-11-14（以 hep-research 0.66.1 核對） |
| 基準 | hep-research 0.66.1、contracts 3.27.0、`CORE_VERSION` 1.13.1、adapter `cr-propagation` 0.3.0（usine、dragon2 provider 0.3.0，emulator 1.0.0） |
| 與既有計畫的關係 | `docs/dev/cr-propagation/cr-propagation-plan.zh.md`（r3）的姊妹計畫：r3 只做次級核比值與放射性鐘；本計畫把同一套 provider、likelihood 與簡併工具延伸到初級核、反質子、正電子與時間序列。執行自成一體：Technical Approach §0 是本計畫的自主執行協定，改寫自 r3 §0 與執行 r3 campaign 的 r4 工作流 `docs/dev/cr-propagation/workflow-r4.md`，並在開頭列出所用的 r3 與 r4 檔案；附錄 A 修訂 r3 的文字 |
| 執行方式 | 在兩個檢查點之間自主執行：CP0（維護者一次回答決策紀錄，§0.2）與 CP1（維護者審閱並合併，§0.11）。角色：orchestrator（主 session）、worker 與獨立的 verifier（子 agent）。在有 Slurm 的 Linux 叢集上執行（D2）：WP 依 wave 平行，各自使用獨立的 git worktree；每個 WP 內的執行以分割的 campaign 平行進行（D15、§0.13） |
| Campaign 檔案 | 由 P0 寫入 `docs/dev/cr-flux-fits/`（新增（new））：`workflow.json`、`decisions.md`、`acceptance.json`、`status.json`、`escalations.md`、`approvals.md`、`workflow_check.py`；RC 時另有 `campaign-report.md` 與 `pr-draft.md` |
| 語言 | 繁體中文原文；英文版 `cr-flux-fits-plan.md` 同步編修，兩版若不一致須回報，不得自行擇一 |
| 讀者 | orchestrator（Claude 主 session）及其 worker 與 verifier 子 agent；審閱的研究者 |

所有路徑皆相對於外掛根目錄 `plugins/hep-research/`。

**目錄**

- [Background](#background)
  - [如何執行本文件（先讀）](#如何執行本文件先讀)
  - [名詞](#名詞)
  - [現況 [C]](#現況-c)
  - [r3 F1 收斂：本計畫的前置條件 [C]](#r3-f1-收斂本計畫的前置條件-c)
  - [為何要另立計畫](#為何要另立計畫)
- [Objective](#objective)
  - [階段表](#階段表)
- [Scope](#scope)
  - [In Scope](#in-scope)
  - [Out of Scope](#out-of-scope)
- [Repository Context](#repository-context)
  - [由檢查強制的規則 [C]](#由檢查強制的規則-c)
  - [物理與數值規則（本計畫新增，編號接續 r3）](#物理與數值規則本計畫新增編號接續-r3)
  - [正準參數名稱（N13；新增，須過命名閘門）](#正準參數名稱n13新增須過命名閘門)
  - [新元件的檔案歸屬](#新元件的檔案歸屬)
- [Technical Approach](#technical-approach)
  - [§0 自主執行協定](#0-自主執行協定)
    - §0.1 前置條件 · §0.2 CP0 決策紀錄 · §0.3 P0 啟動 · §0.4 ENV · §0.5 分支、worktree、合併與共用檔 · §0.6 主迴圈 · §0.7 上限 · §0.8 訊息 · §0.9 停止、備援與升級佇列 · §0.10 續行 · §0.11 RC 與 CP1 · §0.12 慣例 · §0.13 Slurm 平行執行
  - [§1 架構](#1-架構)
    - WP 卡片：[§F1C](#f1c-r3-f1-收斂第一個-wpgate-f) · [§G1](#g1-fit-端逐同位素調變) · [§G2](#g2-文字更正與-r3-修訂) · [§G3](#g3-觀測量與軸) · [§H1](#h1-資料轉錄與最新結果) · [§H2](#h2-模型提供的共變異數) · [§M1](#m1-調變模型庫) · [§N1](#n1-共用-lis-與-voyager-錨點) · [§N2](#n2-初級-provider-與硬化) · [§P1](#p1-p̄-源項與傳播) · [§P2](#p2-p̄p-擬合與-dm-搜尋) · [§E1](#e1-e-現象學擬合) · [§E2](#e2-輕子-provider-與額外源選用) · [§T1](#t1-時間序列擬合工具) · [§T2](#t2-電荷符號與極性反轉) · [§R](#r-重現目標與容許誤差q6-已答) · [§V1](#v1-capability-map-與路由)
- [Deliverables](#deliverables)
- [Acceptance Criteria](#acceptance-criteria)
  - [工作流（WF）與 ENV](#工作流wf與-env)
  - [所有 WP（ALL）](#所有-wpall)
  - [F1C](#f1c)
  - [G](#g)
  - [H](#h)
  - [M、N、P、E、T（建議預設）](#mnpet建議預設)
  - [R、V](#rv)
- [Validation](#validation)
- [Open Questions](#open-questions)
- [References](#references)
  - [Repository（以 0.66.1 讀取）](#repository以-0661-讀取)
  - [外部（2026-11-13 查閱；[V] 項開工時以 hep-citations 重新核對）](#外部2026-11-13-查閱v-項開工時以-hep-citations-重新核對)
  - [附錄 A：對 r3 的修訂（G2 寫入）](#附錄-a對-r3-的修訂g2-寫入)
  - [Version history](#version-history)

## Background

#### 如何執行本文件（先讀）

本文件寫給 agent 自主執行：兩個檢查點之間不需要人介入。**CP0**：維護者一次回答決策紀錄（技術做法 §0.2）；**CP1**：維護者審閱結果並合併（§0.11）。其間一切依 §0 進行。設計沿用執行 r3 campaign 的 r4 工作流（`docs/dev/cr-propagation/workflow-r4.md` [C]）；所需規則本文件都已重述，不必另讀 r4。

若你是**主 session（orchestrator）**：

1. 檢查 §0.1 的前提（git repo、外掛根目錄、主機）。任一不成立就停止，詢問 D1 或 D2。
2. 讀 CP0 決策紀錄（§0.2）。D1（repo 路徑）、D15 的例外與 D16（Slurm 站點參數與共用路徑）沒有預設，D2 的叢集則有預設（NSTCCore）須由維護者確認：若未提供，就把這四項一起問一次，之後到 CP1 前不再問任何問題。D10 與 Q10 雖待決，但都有明確的預設，所以不詢問。在 CP0，維護者也審閱整份紀錄，包括 D7 的 2600 次上限。途中出現的新問題寫入升級佇列（§0.9），不問使用者。
3. 執行 P0（§0.3）：建立整合 worktree、寫入 campaign 檔案、凍結驗收清單。
4. 派出 ENV（§0.4），在叢集上建置 USINE 與 DRAGON2 並探測主機能力。
5. 執行 §0.6 的主迴圈：依 wave 平行執行 WP，各 WP 內的執行在 Slurm 上平行化（§0.13），直到每個 WP 都到終止狀態，或達到 §0.7 的上限。
6. 執行 RC（§0.11），寫 campaign 報告與 pull request 草稿，通知維護者（D13）後停止。

若你是 **worker**：你會收到指派訊息（§0.8）。讀背景以了解既有內容，不要重做。依技術做法中你的 WP 卡片逐步執行，達成其驗收與 `ALL-` 驗收，執行驗證，並以 §0.8 的格式回報。orchestrator 已為你建好 worktree；程式碼只在其中修改。此外你可以建立自己的執行 worktree `<toplevel>/.claude/worktrees/crflux-<wp>-run<k>`、寫入 `$CRFLUX_OUT/<wp>/`（絕不寫 `$CRFLUX_OUT/approvals/` 或 `answers.md`），以及（僅 ENV 與 F1C 的 patch 版 USINE）建置到其 D16 prefix。絕不提交 Slurm 作業，也不等待作業：凍結你的 campaign，寫續行紀錄並回報 WAITING_JOBS（§0.13）；之後會帶著結果讓你續做。慣例、公式與單位只取自 Repository Context 的物理規則與其引用來源，絕不憑記憶；每個文獻數值都先以 hep-citations 查核。

若你是 **verifier**：你只會收到 WP 卡片、其凍結的驗收條目與分支名稱（§0.8）。在 orchestrator 為你建於 worker HEAD 的分離 worktree 中工作，依 worker 記錄的輸出自己執行檢查，回報 PASS 或 REWORK 並附證據；絕不修改程式碼，也絕不執行計算。若某項檢查需要 worker 未記錄的執行，回報 REWORK 並指名該執行；worker 在下次派工時記錄它，verifier 絕不自己執行。

若你是 **提交核准者**：你會收到一個提交請求（請求 id、bundle digest、設定雜湊、種類 `pilot`、`full` 或 `resubmit`、chunk id、執行 worktree commit、campaign 種類、每 chunk 執行數）、其 campaign 設定與 WP id，並可讀取整合分支（`workflow.json`、`decisions.md`、`approvals.md`、派工表）、`status.json` 的執行總量與該 WP 的執行 worktree。逐項檢查核准政策（§0.13），寫判定檔 `$CRFLUX_OUT/approvals/<request id>.json`（APPROVE 或 REJECT，附每一項的結果）後停止；絕不提交、絕不修改 bundle、絕不評估物理。

**開始前：** 若 `origin/main` 已超過 0.66.1，閱讀新的 CHANGELOG 條目，重新核對本文件每個 [C] 項目並回報差異；若某 WP 依賴的項目不同，該 WP 在任何修改前成為 `repo-mismatch` 類型的升級項目（§0.9）；若發布版本未改變任何這些項目，則不需停止。

#### 名詞

| 名詞 | 意義 |
|---|---|
| [C] 已確認 | 在 0.66.1 的 repo 或已讀來源中直接讀到 |
| [I] 推論 | 由 [C] 推得，執行前須驗證 |
| [V] 待查證 | 文獻事實，WP 開工時須以 hep-citations 核對 |
| LIS | 局部星際譜，所有時段與電荷符號共用 |
| 時段 | 一個資料取樣區間（例如一個 Bartels rotation，27 天） |
| 重現目標 | 用公開資料重現一個已發表結果，容許誤差由使用者事先確認（同 r3 F1） |
| WP | 工作包：Technical Approach 中的一張卡片，一個 worktree、一個分支、一次 verifier 判定 |
| CP0、CP1 | 兩個人為檢查點：執行前回答的決策紀錄（§0.2），以及 RC 後的審閱與合併（§0.11） |
| orchestrator、worker、verifier | 派工與合併的主 session；實作一個 WP 的子 agent；檢查它的獨立子 agent（§0.2 角色） |
| Gate F | 由 F1C-1 至 F1C-6 開啟：除 ENV、F1C、F1Cb 外，F1C 合併前不核准任何經外部程式 provider（USINE、DRAGON2）擬合的 campaign；其 run worktree 必須以 F1C 的合併 commit 為祖先（核准條件第 8 項；模式 A 由 worker 在執行前自行檢查，orchestrator 再檢查；由 WF-14 檢查） |
| Wave | WP 在前置關係圖中的深度（派工表，§0.4）；同一 wave 的 WP 可平行執行 |
| 整合分支 | `worktree-crflux-integration`：每個通過驗證的 WP 合併到這裡；`main` 只在 CP1 修改 |

#### 現況 [C]

| 主題 | 已有 | 缺口 |
|---|---|---|
| 次級核傳播擬合 | r3 campaign 合併 20/24 WP：`cr-provider/1`、closed form / USINE / DRAGON2 / emulator provider、`propagation_fit.py`（共用 LIS、每時段 `phi_<period>_gv`、截面 nuisance、共變異數模型替代、物件式簡併）、`degeneracy.py` | F1（Génolini 2019 重現）無一擬合達收斂判準，F1-1 未達，F3（進 v1）未做；GALPROP `unavailable`。由 F1C 先解決 |
| provider 可觀測量 | `adapter.json` 宣告的 observables 只有 `B/C`、`Be/B`、`10Be/9Be` | 無初級通量（p、He、C、O…）、無 p̄、p̄/p、e⁺、e⁺/(e⁺+e⁻) |
| AMS 資料 | `profiles/experiments/ams-02/datasets/` 七個 dataset-record（p 2015、B/C 2016、p̄/p 2016、e⁺ 2019、e⁺ fraction 2013/2014、He 同位素 2019） | 全部是 metadata：`unresolved_inputs` 寫明「data values, uncertainties and covariance: transcribe … before use」；p̄ 記錄為 2016 版（1–450 GV，C06）；已有更新結果：review 的時間積分 p̄ 通量 1–525 GV（C74），以及 PRL 134, 051002 (2025) 每 Bartels rotation 的 p̄、p、e⁻、e⁺ 表（C07） |
| 初級譜形 | `skills/hep-measurement/scripts/cr_spectrum_powerlaw_fit.py`（single / broken / smooth-broken，log-log 閉式，僅 index）、`covariance_fit.py break-scan`（toy 校正，非 Wilks） | 無與調變、LIS、共變異數一起的初級擬合 |
| 反質子 | `profiles/theory/cr-secondary-antiprotons`：源項 q(T)，TOY 截面；di Mauro 2014 pp 參數化外部基準 12/15 重現 | 只是源項，不能驅動傳播擬合（其 index.md 明言）；無 p̄ 傳播、三級、能損；無 DM 搜尋流程 |
| 正電子 | `skills/hep-theory/scripts/lepton_energy_losses.py`；`cosmic-ray-new-physics.md`（DM、pulsar 解釋規範）；`anthropic-skills:charge-confusion-analysis` | 無 e⁺ 擬合工具；無含能損的輕子 provider；r3 Out of Scope 明列輕子 |
| 太陽調變 | `solar_modulation_force_field.py`（含 `--lis-table`，tool contract）；provider 端逐同位素調變（USINE，K2，宣告式例外）；`bartels_rotation.py`；`solar-modulation-models.md`（energy-dependent FF、Cholis 2016、Kuhlen–Mertsch 2019、數值模型，只有文字） | **fit 端逐同位素調變「已文件化、未實作」**（0.45.0 known issue）；除 force field 外沒有任何調變模型程式；無電荷符號相依模型 |
| 時間序列 | `time-series-inference.md`（時段共變異數、Peelle、聯合擬合、多 era）、`periodicity_scan.py`（含 red-noise surrogate）、`time_structure.py`、AMS profile `time-dependent-analysis.md` | 聯合多時段擬合只能經 `covariance_fit.py --allow-plugin` 手寫 plug-in；上百時段 × 共用 LIS 無專用工具；AMS 跨時段系統誤差相關性在 ledger 中為 [Unknown] |
| 文字 | `skills/hep-theory/references/cosmic-ray-propagation.md` 的「Tool coverage」 | 已過時：仍寫 USINE `proposed`、「No propagation code is used in a fit to real data」，與 0.43.0 起的 USINE、F1 狀態不符 |

#### r3 F1 收斂：本計畫的前置條件 [C]

維護者於 2026-11-13 決定：r3 F1 必須先收斂，本計畫的擬合才能進行（Q4）。紀錄現況（VALIDATION.md CRPROP-F1、CRPROP-K1）：USINE V3.5 輸出的表只有 6 位有效數字，-2 ln L 因此帶數值雜訊。在 K1 的 noise-aware 規則下（EDM ≤ max(1e-5, σ_f)，步長最多一個條件 σ），BIG、SLIM、QUAINT-Vc0 都不收斂：EDM 分別為 0.0103、0.0147、0.0113，門檻分別為 0.00172、0.00240、0.00342；三者的 δ 與 K10 都在 D9 窗內。K1 的歸因：觀測到的 EDM 是其 ±0.04σ stencil 所量白雜訊底所預測的 EDM 雜訊貢獻（σ_f²V/4，V 為被判定座標之變異膨脹因子總和：BIG、SLIM、QUAINT-Vc0 分別為 1.17e-3、2.5e-4、9.7e-4；VALIDATION.md CRPROP-K1 對 BIG 印為 1.1e-4，是差 10 倍的算術筆誤）的約 9–58 倍，也是接受門檻的 3–6 倍，主因是在該尺度上平滑、被 stencil 的二次式吸收的數值誤差，或是這些強相關擬合（變異膨脹因子 176–1575）中心差分的截斷誤差，或兩者兼有。SLIM 的完整 Newton 步讓 -2 ln L 上升 0.019，而 EDM 原本預測會下降 0.029。K1 的預算（600 次中用了 548 次）不足以區分兩種原因。另外，-2 ln L 為 83–90，論文約為 62（資料檔未隨附、USINE V3.4 對 V3.5、C/N/O 歸一化；CRPROP-F1）；這不屬於 D9，但須歸因。

#### 為何要另立計畫

r3 的設計（provider 協定、分層求值、P1–P15）是對的，但四個新主題各有 r3 未處理的物理與統計問題：

- **初級核**：LIS 與調變勢 φ 在低剛度強烈簡併（`solar-modulation-models.md`：φ 沒有絕對意義，只在給定 LIS 時才有定義）；需要日球層外的錨點（Voyager 1）或固定 LIS 慣例；~200 GV 硬化的斷點檢定是 Davies 問題。
- **反質子**：產生截面不確定度與資料系統誤差相關性主導結論；Heisig、Korsmeier、Winkler 2020 顯示把 AMS 系統誤差相關性（偵測器內吸收截面）納入後，10–20 GV 的 DM 偏好不再顯著；其摘要指出納入所有系統誤差後全域顯著性低於 1σ（2026-11-13 讀取；數值見 §R）。故共變異數模型必須是一級的模型替代，不是附註。
- **正電子**：能損使傳播距離僅數 kpc，結果取決於局部源分布；AMS 的「diffuse + source term with cutoff」參數化中，cutoff 的顯著性檢定在 1/E_s = 0 邊界上，且 source 振幅為 0 時 E_s 不可識別（Davies）；AMS 在 0.5–1000 GeV 報 E_s = 810 (+310/−180) GeV，並以 Δχ² 等高線映射得 1/E_s = 0 位於 4.07σ，屬 Wilks 型讀法（AMS profile C97 [C]）；在邊界上以 toy 校正可能得到不同數字。
- **時間變化**：低於約 10 GV 調變依電荷符號而異（AMS profile C07、C41）；上百個時段使參數數目線性增長，不能每時段呼叫傳播程式；跨時段系統誤差相關性在 AMS ledger 中為 [Unknown]（已讀文字中未見）。

## Objective

外掛能以公開 AMS-02 資料，在單一 likelihood 架構下擬合初級核、反質子、正電子通量與其時間變化：共用 LIS、可替換的調變模型（含電荷符號相依）、逐時段參數、截面與資料共變異數的模型替代，並以 toy 校正非標準檢定（邊界、Davies、look-elsewhere）。

**完成定義（逐軌道；每條軌道都完成或附原因記為 `unavailable` 時，本計畫即完成，V1 只列入通過的軌道）：**

1. fit 端逐同位素調變已實作，且與 provider 端調變在同一測試點一致；調變模型至少有 force field、energy-dependent FF、一個電荷符號相依模型三種，以同一 tool contract 呼叫。
2. 初級核（p、He，再加 C、O）、p̄/p、e⁺ 各有一個 provider 或 profile 預測進入 `propagation_fit.py`（或其時間序列延伸；E1 的 top-of-atmosphere 參數化則進入 `covariance_fit.py`），每個都通過 comparison gate。
3. 時間序列擬合工具能在 ≥ 100 個時段上以共用 LIS 擬合，逐時段參數以剖面化求解，成本不隨時段數乘上傳播呼叫數。
4. 四條軌道各有一個重現目標，通過 §R 容許誤差表；附完整歸因的部分重現只作記錄，不計入。
5. 經使用者同意，capability map 以各自的列記錄新能力；進 v1 的範圍逐軌道決定，不與 r3 F3 綁在一起。
6. 先關閉 r3 F1：BIG、SLIM、QUAINT-Vc0 在重擬前固定的規則下收斂，D9 窗不變（F1C）。

#### 階段表

| WP | 內容 | 前置（已合併） | 週 | 軌道 | 版本影響 |
|---|---|---|---|---|---|
| P0 | 啟動：整合 worktree、campaign 檔案、凍結的驗收清單（§0.3） | — | 0 | campaign | — |
| ENV | 在叢集上建置 USINE 與 DRAGON2、跨主機檢查、能力探測（§0.4） | P0 | 0 | campaign | adapter 的 `environment` 欄位 |
| F1C | r3 F1 收斂：診斷、從源頭消除雜訊、白化判定、重擬（步驟 1–5） | P0, ENV | 1–3 | 前置 | 若輸出改變，provider `usine` 0.4.0 |
| F1Cb | F1C 步驟 6：χ² 差距歸因（F1C-7） | F1C, H1 | 5 | 前置 | — |
| G1 | fit 端逐同位素調變實作 | G3 | 4–5 | 共用 | — |
| G2 | 過時文字更正、r3 修訂附錄 | P0 | 1 | 共用 | — |
| G3 | 觀測量與軸的宣告擴充 | P0, ENV | 1–3 | 共用 | contracts `CV-G3`（minor）、`CORE_VERSION` minor（同意 D3）、provider `usine` minor（`isotopic-lis`） |
| H1 | AMS 資料轉錄與最新結果檢查 | P0（D4） | 1–4 | 資料 | profile minor |
| H2 | 模型提供的共變異數 | H1 | 5–6 | 資料 | — |
| M1 | 調變模型庫與 tool contract | G1 | 6–8 | 時間 | 新 tool contract：M1 合併時若 `CV-G3` 尚未發布則共用，否則另取 minor `CV-M1` |
| N1 | 共用 LIS 參數化與 Voyager 錨點 | G1, G3, H1 | 6–8 | 核 | profile minor（Voyager 記錄） |
| N2 | 初級 provider 輸出與硬化斷點 | N1, H2, F1C | 9–11 | 核 | adapter minor |
| P1 | p̄ 源項升級與傳播 provider | G3, H1 | 5–8 | 反質子 | profile minor、adapter minor |
| P2 | p̄/p 擬合與 DM 模板搜尋 | P1, H2, N2, F1C, M1 | 12–14 | 反質子 | — |
| E1 | e⁺ 現象學擬合（AMS 參數化） | G3, H1, H2 | 7–8 | 正電子 | — |
| E2 | 含能損的輕子 provider 與額外源模板 | E1, F1C（D11） | 9–13 | 正電子 | adapter minor |
| T1 | 時間序列擬合工具 | G1, M1, H2, N1（Gate F 關閉時 provider 模式一律拒絕，T1-6；T1 內不執行 provider 模式） | 9–12 | 時間 | — |
| T2 | 電荷符號比較與極性反轉 | T1, M1 | 13–14 | 時間 | — |
| R1 | 質子平滑斷點（C78） | H1, F1C | 5–6 | 核 | — |
| R2 | Heisig et al. 2020 Setup 1 | P2（否則 `unavailable`，§0.6） | 15–17 | 反質子 | — |
| R3 | 正電子 cutoff（C97） | E1, F1C | 9–10 | 正電子 | — |
| R4 | e⁺/e⁻ 極性過渡（C90） | T2, F1C | 15–16 | 時間 | — |
| V1 | capability map 與路由 | 終止：R1–R4 與 F1Cb（至少一條 R 軌道通過且 F1C-7 達成時執行，否則 skipped；同意 D12） | 18 | 共用 | — |

Gate F = F1C：凡經外部程式 provider 擬合的 WP（N2、P2、E2，以及任何以 provider 模式執行 N1 或 T1 程式碼的情況；N1 與 T1 本身以樣條模式合併，不執行 provider 模式）與所有 R WP（每個 R 列都直接或經 P2 列有 F1C）都須等它；資料、合約、調變模型庫與閉式工作（G、H、M1、N1、不含 R3 的 E1）可同時進行。Gate G = G1–G3；Gate H = H1、H2；Gate N = N1、N2；Gate P = P1、P2；Gate E = E1（E2 選用）；Gate T = M1、T1、T2。四條軌道在 Gate G、H（provider 擬合另需 Gate F）之後可平行。週數是所有前置合併後的最早開始與完成（依本表重新計算）。週數從 ENV 結束起算（第 0 週，長度取決於叢集上的建置）。關鍵路徑為 G3 → G1 → N1 → N2 → P2 → R2（H1 平行）：約 17 週，V1 在第 18 週，第 19 週為緩衝；E2 與其他 R WP 平行進行。

## Scope

### In Scope

- AMS-02 公開資料的初級核通量（p、He、C、O；選用 Ne、Mg、Si、Fe）、p̄ 通量與 p̄/p、e⁺ 通量與正電子分率，時間積分與每 Bartels rotation 版本；以及錨點或重現目標所需的非 AMS 公開資料（N1 的 Voyager 1 p、He；R2 的 AMS/PAMELA p̄ 比值），各標來源。
- fit 端調變、調變模型庫、時間序列擬合、電荷符號比較。
- 共用 LIS（含 Voyager 1 日球層外資料作錨點）、斷點檢定、DM 與 pulsar 額外源模板，作為宣告式模型族。
- 模型提供的共變異數（依系統誤差分解與相關長度），第三方共變異數（標示 `user-supplied` 或第三方來源）作為模型替代。
- 對 r3 文字的修訂（附錄 A）。

### Out of Scope

- 非公開 AMS 資料（只能經 `ams02-research:profile`）；本計畫任何 WP 不讀取存取受控資料。
- 數值日球層傳輸程式（HelMod 等）的安裝與執行；只保留 provider 介面的位置。
- 擴散 γ 射線、無線電、各向異性、反氘與反氦。
- 解釋性結論（「p̄ 超出是 DM」「e⁺ 來自 pulsar」）：工具只產生帶模型族與檢定校正的統計結果，解釋依 `cosmic-ray-new-physics.md`「Before stating an interpretation」。
- 外掛版本、host manifests、release manifests（使用者於發行時設定）。

## Repository Context

#### 由檢查強制的規則 [C]

r3 的 R1–R15 全部沿用（layering、core 准入、adapter 狀態、缺工具產生 `failed`、驗證與 comparison gate、狀態標籤、無共變異數 exit 3、截面集為模型替代、先寫準則、生成檔、schema 變更、CLI、打包、命名、入口預算）。0.42.0 之後新增且本計畫須遵守的 [C]：

- contracts 3.16.0 起，`cr-provider/1` 宣告的 modulation conformance 結果必須帶 `provider_version`（`validate.CONFORMANCE_VERSION_FROM`）；調變實作一改就重跑 gate。
- core/provider 拒絕帶兩個調變參數的點（`invalid-request`）與未宣告的 top-of-atmosphere 預測（invalid response）；`propagation_fit.py` 拒絕它未要求的 top-of-atmosphere 預測（`double-modulation`）。
- `propagation_fit.py` 對未收斂擬合給 `not-converged`，不寫 statistical-result；`enters_squared` 只用於 toy 與族校正的重試。

#### 物理與數值規則（本計畫新增，編號接續 r3）

- **P16 LIS 與 φ。** φ 只在給定 LIS 時有意義；不同 LIS 的 φ 不得混用或平均。初級 LIS 由日球層外錨點（Voyager 1，低能）與高能 AMS 資料共同約束；沒有錨點時須固定一個 LIS 慣例並記錄。
- **P17 逐同位素調變（r3 P4 延伸）。** 調變在 fit 端或 provider 端只能二擇一；fit 端調變對每個同位素以其 Z、A 作用，再加總成元素；比值絕不直接調變。
- **P18 電荷符號。** 同一時段內，正負電荷粒子可有不同調變參數；以 qA 的符號（極性時期）分段；反轉期間（約 2012–2014）是模型替代，不是單一模型的內插。
- **P19 能量變數。** e⁺ 與 e⁻ 時間積分通量以能量分 bin（AMS profile C24、C25）；日 e± 通量以剛度，1.00–41.9 GV（C40、C41）；79 個 rotation 的輕子通量（2011 年 5 月至 2017 年 5 月）以能量，1–50 GeV（C39、C48、C89）；p̄ 以剛度（C06、C07）。擬合在資料的軸上進行，轉換只經共用 kinematics 模組。表中的代表橫座標（輕子為對 E⁻³ 譜的 Ẽ，C95；質子為對 R⁻²·⁷ 的 R̃，C79）只用於畫圖；擬合用 bin 積分（r3 P2）。
- **P20 輕子能損。** e± 的傳播必須含同步輻射與逆康普頓（Klein–Nishina）損失；損失時間短於擴散時間的能區，結果依局部源與局部磁場，須作模型替代。
- **P21 p̄ 源項。** 產生截面包含 pp、pHe、Hep、HeHe、反中子與超子貢獻，依 profile `theory:cr-secondary-antiprotons` 慣例；截面參數化（di Mauro 2014、Winkler 2017、Korsmeier 2018、AAfrag）是模型替代，其參數不確定度依 hep-theory 處方進入 nuisance（r3 R8）[V]。三級 p̄ 與 p̄ 能損必須開啟或明列為近似。
- **P22 資料共變異數。** AMS 不發布完整共變異數 [I，依 Heisig 2020、F1 經驗]；以系統誤差分解建模，相關長度依 Derome 2019 的處方（它是 B/C 研究，用於其他物種時為假設）［V：其摘要描述以能量相關長度建構的 AMS-02 系統誤差共變異數矩陣；是否每個來源各一個或共用一個，由 H2 以 hep-citations 確認，確認前 H2 (1) 用一個共同長度］，相關長度為模型替代並掃描；吸收截面類系統誤差跨剛度強相關。第三方共變異數（如 Heisig 2020 附檔）只作模型替代並標示來源，但在重現（R2）中例外，因為它是被重現論文本身的輸入（Q3）。
- **P23 時段系統誤差。** 系統誤差分時間無關（跨所有時段相關，以顯式 nuisance 進入，不放進共變異數，避免 Peelle 偏差：`time-series-inference.md`）與時間相關兩類；時間相關部分的跨時段相關長度 τ 在 AMS ledger 中為 [Unknown]（已讀文字中未見），為模型替代。
- **P24 非標準推論（r3 P8 延伸）。** 需 toy 校正的是兩類不同問題：虛無假設在邊界上（Chernoff：e⁺ cutoff，在 1/E_s ≥ 0 下檢定 1/E_s = 0；DM 振幅 ≥ 0），以及參數在虛無假設下不可識別（Davies：檢定斷點存在時的斷點位置；檢定源項本身 C_s = 0 時的 E_s 與 γ_s；質量掃描中的 DM 質量，即 look-elsewhere，用 Gross–Vitells 或全 toy）。T2 的各族不是巢狀的（邏輯函數在 Δt → 0 的極限是兩時期的階梯模型，而不是含過渡段的參考模型，且此時 t_1/2 仍可識別），所以它們的比較是非巢狀檢定：依序在每個族下產生 toy 來校正 likelihood 比。「兩個時期、無過渡段」與邏輯函數這一對在 Δt = 0 邊界上是巢狀的（Chernoff），依此校正。週期搜尋依 `time-series-inference.md`。
- **P25 解釋門檻。** 任何「超出」先在所有存活的截面集 × 共變異數模型 × 傳播族 × 調變模型上重算。截面集、傳播族或調變模型「存活」指：通過 comparison gate，且相對該軸最佳模型的 toy 校正 Δχ² 的 p > 0.05。共變異數模型不以 Δχ² 判定（資料相同，不同的是 χ² 的尺度，所以 Δχ² 總會淘汰含相關誤差的模型，例如 R2 的 137.6 對 81.7）；它在 H2-2 提交的共變異數集合上通過 H2 的驗證即存活。兩條規則都在執行前提交（R9）。四個軸每個都至少要提供兩個模型（傳播：至少 BIG 與 SLIM；調變：force field 與一個 M1 替代模型），且每軸至少存活兩個；否則該結果在該軸標為單一模型，且不陳述任何偏好。只有在每個存活組合中，全域（已修正 look-elsewhere）顯著性都至少 3σ，或達到執行前提交的更高門檻，才能稱為對該模型集的偏好，並列出組合表。

#### 正準參數名稱（N13；新增，須過命名閘門）

| 量 | 名稱 | 單位 |
|---|---|---|
| LIS 樣條節點值（物種 s，節點 k） | `lis_<s>_knot_<k>` | — （ln 通量） |
| 調變勢（時段 p） | `phi_<period>_gv`（沿用）。時段欄只放時間標籤，絕不編入電荷符號（`propagation_fit.py` 由資料集的 period 組出名稱，`2013_pos` 這種標籤會被讀成另一個時段；core/provider 只比對一個會接受它的樣式，所以 G3 為時段欄加入白名單語法，在 `core/provider/` 實作為單一函數，凡有時段標籤進入之處都呼叫它：`propagation_fit.py`（provider 端與 fit 端路徑）與 `modulation_series_fit.py`（樣條模式，不呼叫 provider）。允許的形式：Bartels rotation `br<NNNN>`；年份 `YYYY`；年份區間 `YYYY_YYYY`（如 USINE 宣告的 `phi_2011_2016_gv`）；日期區間 `YYYY_MM[_DD]_to_YYYY_MM[_DD]`；以及僅限合成設定（狀態 `synthetic`）的 `p<N>`。其他一律拒絕；使用其他標籤的測試 fixture 在 G3 中改名。電荷符號由 `charge_sign` 逐項攜帶，見 G3）。電荷相依性經調變模型自身的參數與資料集欄位 `charge_sign`（G3）進入，其名稱在 M1 依命名閘門決定 | GV |
| Cholis 2016 形式參數 | `phi0_gv`, `phi1_gv`, `R0_mod_gv` | GV |
| 日球層輸入延遲 | `helio_lag_days` | day |
| e⁺ 擴散項 | `C_d`, `gamma_d` | m⁻² sr⁻¹ s⁻¹ GeV⁻¹（通量單位，因 E₁ 與 Ê 以 GeV 計）；— |
| e⁺ 源項 | `C_s`, `gamma_s`, `inv_E_s_per_gev`（擬合座標 1/E_s，允許 0） | m⁻² sr⁻¹ s⁻¹ GeV⁻¹；—；GeV⁻¹ |
| 能量尺度 nuisance；剛度尺度 nuisance | `energy_scale`；`rigidity_scale`（所有物種共用一個參數，高斯先驗寬度取 H1 轉錄值） | —；— |
| E1 內建的能量位移（Ê = E + 位移） | `ehat_shift_gev`：屬於參數化本身，對 core/provider 與 `propagation_fit.py` 都不是調變參數 | GeV |
| 時間相關系統誤差的跨時段相關長度 | `tau_corr_days` | 天（不是 C90 的延遲幅度，後者在 §R 寫作 τ_C90） |
| 元素 X 相對參考元素的源豐度 | `abund_<X>` | — |
| 模型 m 的電荷符號相依調變項（時段 p、符號 s） | `<m>_<param>_<period>_<s>_gv`，s ∈ {`pos`, `neg`}；前綴 `<m>_` 使它不落入 `phi_<period>_gv` 樣式；確切名稱在 M1 決定，由 M1-7 檢查 | GV |
| DM 質量、截面 | `dm_mass_gev`, `sigma_v_cm3_s` | GeV；cm³/s |

命名閘門若拒絕任一名稱，停止並回報，不得自行換名。

#### 新元件的檔案歸屬

| 新元件 | 位置 | 負責 |
|---|---|---|
| fit 端調變 | `skills/hep-statistics/scripts/propagation_fit.py`（以 subprocess 呼叫調變 tool contract） | hep-statistics（G1） |
| 調變模型庫 | 新增（new）`skills/hep-measurement/scripts/solar_modulation_models.py`；force field 腳本保留不動 | hep-measurement，物理由 hep-theory 背書（M1） |
| 調變 tool contract | 新增（new）`contracts/tool_contracts/solar_modulation_models.json` | contracts（M1） |
| 觀測量與軸宣告 | `contracts/schemas/cr_provider.json`、`ext_prediction.json` 的新可選欄位；新要求只適用於使用了新欄位的宣告 | contracts（G3） |
| 時段語法與 `isotopic-lis` 檢查；USINE 的 `isotopic-lis` | `core/provider/`；`adapters/cr-propagation/assets/usine_provider.py`；`cr-secondary-ratio` 的閉式 provider | hep-computing（G3；`CORE_VERSION` minor 須同意，r3 §0.6） |
| 資料轉錄 | `profiles/experiments/ams-02/datasets/*.json`（新版本，舊版保留） | ams-02 profile（H1） |
| 共變異數建模 | `skills/hep-statistics/scripts/build_covariance.py` 新子命令或設定 | hep-statistics（H2） |
| 初級、p̄ 與輕子 provider 輸出 | `adapters/cr-propagation/assets/usine_*`、`dragon2_*` | hep-computing（N2、P1、E2） |
| 非 AMS 資料記錄（Voyager 1 的 p、He；AMS/PAMELA p̄ 比值） | `profiles/experiments/ams-02/datasets/` 下的新記錄，標示來源；Voyager 由 N1 轉錄，PAMELA 由 H1 轉錄 | ams-02 profile（N1、H1） |
| p̄ 源項升級 | `profiles/theory/cr-secondary-antiprotons/` | hep-theory（P1） |
| e⁺ 現象學模型 | 新增（new）profile `profiles/theory/cr-positron-phenomenology/`（供 `covariance_fit.py` 使用的閉式模型函數；無 provider 宣告） | hep-theory（E1） |
| 時間序列擬合 | 新增（new）`skills/hep-statistics/scripts/modulation_series_fit.py` | hep-statistics（T1） |

## Technical Approach

#### §0 自主執行協定

本協定使用的 r3 與 r4 檔案（皆 [C]，除另註明外都在 `docs/dev/cr-propagation/` 下）：`workflow_check.py`（由 P0 複製）、`workflow.json` 的欄位名稱、`decisions.md` A1.1（USINE 來源），以及 `tests/adapters/fixtures/cr_propagation/` 下的建置紀錄與 fixture；物理規則 R1–R15 與 P1–P15 取自 r3 的計畫。所有 campaign 檔案放在整合分支的 `docs/dev/cr-flux-fits/`（新增（new））；執行輸出放在 D16 共用檔案系統上的 `$CRFLUX_OUT/<wp>/`，絕不放進 repo，也絕不放在計算節點之間不共用的本機 `$TMPDIR`。

**§0.1 前提（主 session）。** cwd 位於原始碼 git repo 內：`git rev-parse --show-toplevel` 成功，且 `<toplevel>/plugins/hep-research/.claude-plugin/plugin.json` 存在。已安裝的外掛副本（例如 `/mnt/skills/plugin-files/` 或 `~/.claude/plugins/` 之下）不是 git repo 且唯讀；若位於那裡，詢問 D1 並停止。本文件中的 repo 路徑都相對於外掛根目錄 `<toplevel>/plugins/hep-research/`，指令也在那裡執行；worktree 位於 `<toplevel>/.claude/worktrees/`，每個都含整個 repo，因此 worktree 中的檔案是 `<worktree>/plugins/hep-research/<path>`。模式 B 中 session 在 D16 所指定、D2 叢集的登錄主機上執行；模式 A 中則在維護者於 session 開始前啟動的 D16 Slurm 配置內執行（D15）；兩者都在 `tmux` 或 `screen` 中；`requires` 列出主機缺少之能力的 WP 等待（`waiting-capability`）。

**§0.2 CP0 決策紀錄。** P0 把答案（D1–D16）寫入 `docs/dev/cr-flux-fits/decisions.md`（新增（new）），每項附日期與依據；之後每個 agent 只依此紀錄行事。

| # | 決策 | 答案或預設 | 依據 |
|---|---|---|---|
| D1 | 原始碼 repo 位置（Q1） | **須確認**：`hchouTW/hep-research` 的 checkout（`.claude-plugin/plugin.json` 的 `repository` 欄位）；沒有預設路徑，未提供就不開始 | — |
| D2 | 執行主機 | 有 Slurm 的 Linux 叢集，經 Claude Code；環境標籤 env-slurm。**須確認：**哪一個叢集。預設：`adapters/batch-schedulers` 完成驗證的站點 NSTCCore（ASGC/TWGrid）：Slurm 24.05.1，login 與計算節點為 AlmaLinux 9，campaign 目錄位於 Ceph 群組空間（`adapters/batch-schedulers/adapter.json` [C]）。repo checkout、每個 worktree、`CRFLUX_OUT` 以及 USINE 與 DRAGON2 的安裝都位於計算節點可掛載的檔案系統（D16）。r3 在 env-E2（macOS arm64）上的建置不沿用：ENV 在此叢集上建置兩個程式（§0.4）。雲端工作區無法建置 USINE，也連不到資料主機（r4 的實測） | 預設；叢集須確認 |
| D3 | 常設授權 | 授權，限於：載入站點的 environment modules（modules 缺少的建置相依套件列為升級 `consent`，不自行安裝）；在 repo 外、D16 的共用 prefix 中 clone、建置並執行 USINE 與 DRAGON2；依 D15 所允許的方式平行執行；在 D16 期限或輪數上限時取消本 campaign 自己的 Slurm 作業（`cancel --approve-cancel`）；在整合分支與 `worktree-crflux-*` 分支上 commit 與合併；未發布的 contracts minor `CV-G3`（若 `CV-G3` 在 M1 合併前已發布，則另加 `CV-M1`）、G3 的 `CORE_VERSION` minor、階段表中的 provider、adapter 與 profile minor；D4 的網路讀取。**不授權：** push、pull request、任何 `gh` 寫入、任何對 `main` 的修改、`--force` 或改寫已回報的 commit、刪除含未合併變更的 worktree 或分支、在 D12 以外改變 v1 範圍、付費的 live routing 執行 | 預設 |
| D4 | 網路讀取（Q2） | 授權，唯讀，每次在該 WP 的 `VALIDATION.md` 段落記錄 URL 與存取日期：AMS 資料表（ams02.space）、HEPData、CRDB（只作交叉核對，標為次要）、arXiv 全文與附加檔（Heisig 2020 共變異數）、經 hep-citations 的 INSPIRE 與 ADS、Cummings et al. 2016（ApJ 831, 18）的 Voyager 1 表及其勘誤（ApJ 992, 218，2025，doi 10.3847/1538-4357/ae0c98），由 N1 記錄其所用數值是否受影響；以及 RC 時對來源 repo D1 的唯讀 `git fetch`；以及供 ENV 從 `https://gitlab.com/dmaurin/USINE.git` clone USINE、從 `https://github.com/cosmicrays/DRAGON2-Beta_version` clone DRAGON2。來源順序：官方 AMS 資料表 > Supplemental Material > HEPData > CRDB | 預設 |
| D5 | USINE | `https://gitlab.com/dmaurin/USINE.git` 的 tag `V3.5`（commit fb53006d），即 r3 所用的來源（`docs/dev/cr-propagation/decisions.md` A1.1 [C]），由 ENV 在 D2 叢集上以站點的 ROOT 6 建置；F1C 的輸出格式 patch 安裝在另一個 prefix，因此在 F1C 合併前其他 WP 仍使用未 patch 的版本。已同意：建置並修改 USINE V3.5（只改輸出格式，不改物理），F1C，2026-11-13（維護者）。此同意不涵蓋 push、合併、contracts 或 core 版本提升，或輸出格式以外的任何 USINE 修改 | 維護者，2026-11-13 |
| D6 | DRAGON2 | `cosmicrays/DRAGON2-Beta_version` commit cd588707，由 ENV 在 D2 叢集上依 r3 記錄的步驟（`tests/adapters/fixtures/cr_propagation/dragon2-build.computational-run.json` [C]）建置，不加任何 patch（r3 的 `dragon2-gas-fixed-r.patch` 是只用於另一個診斷用程式的 patch，`VALIDATION.md` 第 1484–1489 行 [C]），使用站點的 GCC、GSL 與 CFITSIO，序列執行 | 預設 |
| D7 | 計算預算 | F1C 與 F1Cb 合計：USINE 最多 2600 次，依 D15 與 D16 允許的方式平行執行（Q4；2026-11-13 記為確認；若維護者反對，議定前最多 1600 次）。P2 與 R2：P2 第一個 commit 依基準測試推導出的預算（基準測試 campaign 本身只對照 5000 上限檢查）；暫定上限 5000 次 provider 執行。其他執行外部程式的 WP：在凍結第一個外部程式 campaign 之前，第一個 commit 記錄推導出的執行次數，上限 1000 次；基準測試的執行也計入上限。推導出的預算超過上限即升級（`budget`）：除非維護者在 `$CRFLUX_OUT/answers.md` 回覆（§0.6 提前回覆），否則該 WP 為 `blocked`，其他 WP 繼續 | 維護者（F1C 上限）；預設（其餘） |
| D8 | 容許誤差 | §R 的表（維護者，2026-11-13）與驗收中的「建議預設」採為凍結值；CP1 前只能以新增更嚴格條目的方式收緊（既有條目絕不修改），不可放寬 | 維護者（§R）；預設（其餘） |
| D9 | 基底例外 | WP 從整合分支 HEAD 而非 `main` 建立；每個 WP 在其 `VALIDATION.md` 段落的環境欄記錄此例外；RC 在 CP1 前擷取並把最新 `main` 合併進整合分支（§0.11；絕不 rebase，否則會改寫已回報的 commit）並重跑所有檢查 | 預設 |
| D10 | F1C 以 BLOCKED 結束 | F1C 為 `blocked`，Gate F 保持關閉；需要 F1C 的 WP 經傳遞結束（§0.6）：F1Cb、N2、P2 與 E2 為 `skipped`，各 R 軌道為 `unavailable`；其他 WP 繼續，由 RC 報告此項；維護者在 CP1 決定，或在收到通知（D13）後以提前回覆決定。**待決：**決定本身 | 預設行為；決定待決 |
| D11 | E2（選用）與其程式（Q5） | `env-dragon2` 存在時以 DRAGON2 納入；否則 E2 為 `unavailable`，E 軌道以 E1 完成 | 預設 |
| D12 | V1 | 條件式同意：至少一條 R 軌道通過且 F1C-7 達成時，V1 在整合分支準備 capability map 的列與 routing 案例；是否進入 v1 及付費 live routing 執行在 CP1 決定（Q9） | 預設 |
| D13 | 通知 | 關鍵 WP 的每次升級、核准者的拒絕達到上限時，以及 RC 完成時通知維護者；其餘在 CP1 回報 | 預設 |
| D14 | 審查 | r11 版已通過獨立審查 R7d384d906f（2026-11-13 關閉，Q8）；r12–r14 新增或改寫的部分（本 §0、派工表、卡片欄位清單、WF、ENV 與 ALL 驗收）已經獨立審查 R2a113559d8 檢查（三輪，2026-11-14 關閉；其報告列出各輪與維護者接受缺漏的審查紀錄）；r15 套用其第 3 輪的發現，這些修改未再審查（維護者在輪數上限時的決定）。程式碼由 verifier 角色檢查（見下方角色）；物理較重的 WP（F1C、M1、N1、P1、P2、E1、T2、R1–R4）必須另加唯讀的物理審查員 | 預設 |
| D15 | 計算如何執行（Q11） | **模式 B，從登錄主機提交 job array（預設，維護者 2026-11-13 選定）：**所有 agent（orchestrator、worker、verifier、核准者）都在登錄主機的 Claude Code session 中執行，在那裡只做輕量工作；每次建置、外部程式執行、toy 批次與 live 測試都經 `adapters/batch-schedulers/batch_campaign.py` 以 Slurm job array 在計算節點執行，因此 campaign 可使用 D16 允許的所有節點。每次提交由提交核准者核准，它是獨立的 subagent（角色，§0.13），不再由維護者親自核准。**須確認（維護者以外掛擁有者身分，於 CP0）：**外掛的批次規則只允許在可丟棄的測試環境、以合成資料提交，且每次提交都須使用者核准，直到有通過認證的 trusted submitter 為止（`skills/hep-computing/SKILL.md`、`skills/hep-computing/references/batch-scheduling.md` 第 19–22 行、`adapters/batch-schedulers/batch_campaign.py` [C]）；模式 B 需要為本 campaign 記錄一項例外：(a) 允許公開的非合成資料，(b) 依 §0.13 的固定政策，把逐次核准委派給核准者角色，(c) 接受每個 WP 自己已 commit 的程式碼在 verifier 看過之前，於核准條件第 3 項的限制內在計算節點執行，(d) 以 D2 的共用正式叢集取代可丟棄的測試環境。它在 CP0 與 D1、D2、D16 一起詢問一次；若維護者不同意，campaign 改以模式 A 執行，因此執行期間沒有任何 bundle 會等待人。**(A) 備援，配置模式：**session 在 Slurm 配置內執行，`skills/hep-computing/scripts/local_partition.py` 依序執行一個 manifest 的 chunk 並鎖住其狀態目錄，因此平行度來自同時執行最多（配置核心數 − 2）個各自獨立的 `local_partition.py run` 程序，每個有自己的 manifest 與狀態目錄（每組 chunk 一個）；agent 不呼叫 `sbatch` 或 `salloc`；維護者在 CP0 啟動配置（大小與牆鐘時間見 D16），配置結束時執行即停止，並在維護者啟動的新配置中續行（§0.10），這是記錄的檢查點而非提問 | 預設 B（維護者）；例外須確認 |
| D16 | Slurm 站點參數與共用路徑（Q12） | **須確認：**承載 session 的登錄主機；每作業的時間與記憶體預設值（供試跑）與上限；每個 campaign 的期限（提交後的牆鐘時間）；計算節點是否能連外網（模式 A 需要它進行 D4，沒有就不能用模式 A；沒有 agent 會把 session 移到別的主機）；partition、account、QoS、`throttle`（同時執行的作業上限）、`limits.max_total_jobs`、`limits.max_core_hours`，皆為整個執行的總量（`adapters/batch-schedulers/assets/batch-config.example.json` 的欄位 [C]）；模式 A 的配置大小與牆鐘時間；repo checkout、`CRFLUX_OUT`、USINE 與 DRAGON2 prefix，以及 F1C patch 版 USINE prefix 的共用路徑；供簽署提前回覆用的維護者 SSH 公鑰（§0.6）。`resources.time_limit` 與 `memory_mb` 由每個 campaign 的試跑（`submit --pilot`）決定 | 須確認 |

**角色。**

| 角色 | 由誰擔任 | 做什麼 | 絕不 |
|---|---|---|---|
| orchestrator | 主 session（登錄主機） | 讀狀態檔，輪詢執行中的 campaign，維護核准佇列，提交已核准的 bundle，依派工表與能力派工，合併到整合分支，更新狀態與升級佇列，排定心跳，撰寫報告 | 寫 WP 程式碼；判定驗收 |
| worker | 一般子 agent（Agent 工具，非 fork 的 general-purpose 類型，不用 `isolation`），在 orchestrator 建好的 worktree 中啟動 | 在其 worktree `.claude/worktrees/crflux-<wp>` 實作一個 WP，執行自己的檢查與修正，凍結自己的 campaign，回傳分支與報告 | 合併、push、提交 Slurm 作業、修改凍結的驗收清單或 campaign 檔案 |
| verifier | 另一個沒看過 worker 對話的一般子 agent，在 orchestrator 於 worker HEAD 建立的分離 worktree `.claude/worktrees/crflux-<wp>-verify` 上 | 執行該 WP 凍結的驗收檢查、`ALL-` 檢查與差異範圍檢查；回報 PASS 或 REWORK 並附證據 | 修改程式碼；放寬驗收 |
| 物理審查員 | 唯讀子 agent，orchestrator 對 D14 所列的每個 WP 與 verifier 一起派出；兩者都回報 PASS 時 WP 才合併（WF-3） | 檢查物理較重 WP 的推導、單位、慣例與歸因（D14） | 修改程式碼 |
| 提交核准者 | 每個提交請求一個新 context 的 subagent，絕不是該 WP 的 worker、verifier 或 orchestrator，其 agent id 在派工時記入 `status.json` | 依 §0.13 的核准政策檢查一個凍結的 bundle，把判定（APPROVE 或 REJECT，附每一項的結果與自己的 agent id）寫入 `$CRFLUX_OUT/approvals/<request id>.json`；orchestrator 只接受它派給該 agent 的請求、且在派工之後寫成的判定，並抄入 `approvals.md` | 提交、修改 bundle 或其 WP、核准政策以外的任何東西 |
| env worker | ENV 的 worker，在 `.claude/worktrees/crflux-env` | clone USINE 與 DRAGON2，凍結其建置 campaign，新增 `tools/crflux_job.py`，探測能力，寫能力檔、環境 manifest 與 env-slurm 的註冊 | 修改 ENV 檔案以外的外掛程式碼 |

**§0.3 P0 啟動（orchestrator）。** 在 D1 的 repo 中：

1. 從 `origin/main` 建立整合 worktree `.claude/worktrees/crflux-integration`，分支 `worktree-crflux-integration`。
2. 把本文件與其英文版 commit 為 `docs/dev/cr-flux-fits/cr-flux-fits-plan.zh.md` 與 `cr-flux-fits-plan.md`（新增（new））。
3. 依下方派工表寫 `workflow.json`（新增（new）），欄位名稱同 `docs/dev/cr-propagation/workflow.json` [C]（每個 WP：`id`、`title`、`role`（P0 與 RC 為 `orchestrator`，ENV 為 `env-worker`，其餘省略）、`wave`、`card`、`deps`（須已合併）、`soft_deps`（須已終止：V1 的 R1–R4 與 F1Cb；RC 的所有 WP）、`requires`、`conditional_requires`（能力與條件，取自派工表「能力」欄的附註：P1 改用 DRAGON2 備援時 P1、P2、R2 的 `env-dragon2`；P1 的報告記錄該備援時，orchestrator 把它加入 `requires`；N2 的 `env-dragon2` 永不必要，只有 N2-6 使用）、`optional`、`critical`、`files`、`acceptance`、`merge_after`、`merge_before`、`fallback`、`source`；最上層：`capabilities`、`common_files`、含 `append_only`、`generated` 與 `orchestrator_only` 的 `shared_files`、`adapter_merge_order`），附 §0.4 的能力清單、§0.7 的上限與 `adapter_merge_order` ENV → F1C → G3 → P1 → N2 → E2。WP 的 `files` 是其卡片列出的路徑，加上 §0.5 只分配給該 WP 的共用檔（AMS-02 資料集紀錄給 WP H1，N1 只分得其卡片所列的 Voyager 紀錄檔，`contracts/*` 給 G3 與 M1，`core/provider/**` 與 `core/__init__.py`（定義 `CORE_VERSION`）給 G3（資料夾一律寫成 `<dir>/**` glob，同 r3，因為檢查器以樣式比對），`adapters/cr-propagation/adapter.json` 給 ENV、F1C、G3、P1、N2 與 E2）；`common_files` 放每個 WP 都可修改的檔案：照抄 `docs/dev/cr-propagation/workflow.json` 中 r3 的 `common_files` 清單（`CHANGELOG.md`、`README.md`、`VALIDATION.md`、`skills/*/README.md`、`skills/*/SKILL.md`、`adapters/*/README.md`、`tests/skills/test_cli_robustness.py`、`docs/reference-inventory.json` 、`docs/reference-inventory.md` 與 `docs/capability-matrix.md`；最後一項是新增的，因為 `tools/check_wiring.py` 會對照新腳本檢查它）；`orchestrator_only` 放 §0.3 的 campaign 檔案，包括 `approvals.md`；本文件未寫明的值在 `source` 中標為 `derived`。
4. 寫 `decisions.md`（D1–D16 及答案）、`escalations.md`（空佇列，欄位見 §0.9）、`approvals.md`（§0.13 的空核准佇列）與 `status.json`（每個 WP 為 `pending`，cycle 0）（皆為新增（new）），以及 `$CRFLUX_OUT/capabilities.json`：`repo` 為 `present`（§0.1 的檢查），其餘能力為 `unknown`。
5. 由驗收產生 `acceptance.json`（新增（new））：每條驗收一個條目，含 `id`、`wp`、`kind`（`command`：執行並比對輸出；`artifact`：檢查檔案或欄位；`judgment`：verifier 讀證據後判定，並引用檔案與行號）、`criterion`（原文照錄）、`command`、`expect`、`tolerance`、`evidence_path`。把它的 sha256 記在 `VALIDATION.md` 新段落 `## CRFLUX-ACCEPTANCE — <date> (environment env-slurm)`。這就是每個 WP 的 R9「先寫驗收」。此後只能新增條目（複製的檢查器拒絕對既有條目的任何修改，所以收緊就是新增一條更嚴格、帶有 `supersedes: <id>` 的條目；指派與 verifier 訊息帶有派工當時該 WP 的條目，被取代者加註）；修改或刪除須等 CP1。
6. 只做三處修改，把 `docs/dev/cr-propagation/workflow_check.py` 複製為 `docs/dev/cr-flux-fits/workflow_check.py`（新增（new）），只改 `BRANCH_DOCS`、每個 `CRPROP-ACCEPTANCE` 字串（改為 `CRFLUX-ACCEPTANCE`）與訊息文字「before H1」（改為「before CP1」），並執行 `python3 docs/dev/cr-flux-fits/workflow_check.py dag`（WF-1）。（其 `TERMINAL_STATES` 未被使用，所以 §0.6 的 WP 狀態只存在 `status.json`。）
7. 以訊息 `crflux(p0): bootstrap` commit，然後執行 `python3 docs/dev/cr-flux-fits/workflow_check.py acceptance`（WF-2），它讀取 `acceptance.json` 的第一個 commit；P0 直接 commit 在整合分支上，因此由 verifier 檢查該 commit（WF-1、WF-2），PASS 後 orchestrator 不需合併即把 P0 記為 `merged`。

**§0.4 ENV：建置與能力探測（env worker）。** 在 D2 叢集上依序：

0. P0 寫入的 `capabilities.json` 中 `repo` 為 `present`，因此只需要 `repo` 的 WP（ENV、G2、H1）在 ENV 記錄其餘能力之前就派出。
1. 探測並記錄 `shared-fs`（在 D16 路徑下，計算節點上的作業寫入的檔案在 login 節點可見，反之亦然）與 `compute`：模式 A 時 session 位於配置內（已設 `SLURM_JOB_ID`，記錄 `SLURM_CPUS_ON_NODE`）；模式 B 時 `sbatch` 與 `squeue` 可從登錄主機使用，`batch_campaign.py check-config` 接受以 `adapters/batch-schedulers/assets/batch-config.example.json` 加上 D16 數值建成的 campaign 設定，且一個單 chunk 的合成試跑（`submit --pilot`）在計算節點上完成。另記錄 `sinfo`，以及允許時的 `sacctmgr show qos`。
2. 新增作業入口 `tools/crflux_job.py`（新增（new））：一個打包的 worker，讀取站點檔 `crflux-site.json`（由 worker 寫入每個執行 worktree，絕不 commit：USINE 與 DRAGON2 安裝的 D16 路徑及各程式的 sha256、`HEP_*` 變數與 live 測試開關），核對每個程式的 sha256，載入站點檔所列的站點 module（或 source 一個有雜湊的環境腳本，ENV 把它記為 campaign 的 env-lock），設定這些變數，再執行其參數指名的外掛工具；`tools/crflux_job.py build usine|dragon2|usine-patched` 則對站點檔指名的原始碼與 prefix 執行 D5 或 D6 記錄的建置步驟。作業只能經由此路徑使用外部程式，因為作業以最小環境啟動，且 bundle 拒絕其外的絕對路徑。接著依 r3 記錄的建置步驟（`tests/adapters/fixtures/cr_propagation/env/usine-build.computational-run.json` 與 `tests/adapters/fixtures/cr_propagation/dragon2-build.computational-run.json` [C]），以站點的編譯器與 ROOT 6 取代 Homebrew，把 USINE V3.5（D5）與 DRAGON2 cd588707（D6）建置到 D16 的共用 prefix；記錄 module 清單、編譯器與 ROOT 版本及每個指令。clone 在登錄主機上進行（D4）；建置則以作業在計算節點上離線執行，絕不在 login 節點。
3. 建置後試跑與跨主機檢查：先做單 chunk 試跑，由 `tools/crflux_job.py` 以已安裝的 USINE 執行 r3 記錄的第一個執行；接著以 `HEP_USINE_LIVE_TEST=1` 與 `HEP_DRAGON2_LIVE_TEST=1` 重跑 r3 記錄的執行（`tests.adapters.test_cr_propagation`，經 `tools/crflux_job.py`），並記錄與 `tests/adapters/fixtures/cr_propagation/` 中 env-E2 fixture 的每個差異；live 測試自身的容許誤差不放寬，未達標即升級（`tolerance-miss`）並附差異大小，此時 `env-usine`（或 `env-dragon2`）為 `partial`，F1C、G3 與 provider WP 停在 `waiting-capability`，直到維護者在 `$CRFLUX_OUT/answers.md` 中決定，或 §0.6 的死鎖規則把它們標為 `blocked`。
4. 在 `VALIDATION.md` 新段落 `## CRFLUX-ENV — <date> (environment env-slurm)` 註冊此環境，並加入 `adapters/cr-propagation/adapter.json` 的 `environment` 欄位（adapter 合併順序中最先合併）。
5. 寫 `$CRFLUX_OUT/capabilities.json`，每項能力標為 `present`、`absent` 或 `partial`，並附顯示其狀態的指令與輸出：`repo`（§0.1 的原始碼 git repo）；`net-code`（兩個 clone 所需的 gitlab.com 與 github.com 可連線）；`shared-fs`；`compute`；`env-root`（USINE 建置與 F1C 的 ROOT 輸出路線所需的 ROOT 6）；`env-usine`（USINE V3.5 可執行：已設 `HEP_USINE_BIN` 與 `HEP_USINE_DATA`，`tools/provider_registry.py` 的一次 conformance 執行通過，且步驟 3 的跨主機檢查通過或其差異已由維護者決定；否則為 `partial`）；`env-dragon2`（DRAGON2 同上；DRAGON2 建置失敗時為 `absent`，不使 ENV 失敗）；`net-data`（AMS 資料表、HEPData 與 Voyager 表）；`net-arxiv`（arXiv 全文與附加檔）；`net-literature`（經 hep-citations 的 INSPIRE 或 ADS）。每個建好的程式都有 `computational-run` 紀錄與環境 manifest（`skills/hep-computing/scripts/environment_manifest.py`）。

**派工表**（wave 由兩種前置共同計算；「前置（已合併）」須已合併，「終止」前置只須以任何終止狀態結束；「關鍵」指缺少該 WP 的合併時 R2 無法完成，即 R2 及其須合併前置的所有上游，與備援欄無關；各 WP 卡片重複這些欄位）。

| WP | Wave | 前置（已合併；終止） | 能力 | 關鍵 | 備援 | 卡片 | 驗收 |
|---|---|---|---|---|---|---|---|
| P0 | 0 | — | `repo` | 是 | 無：停止並回報 | §0.3 | WF-1, WF-2 |
| ENV | 1 | P0 | `repo` | 是 | 無：若 USINE 無法建置或探測在 §0.7 上限後仍失敗，ENV 為 `blocked`，F1C、G3 與所有需要它們的 WP 經傳遞結束（§0.6）；DRAGON2 建置失敗只使 `env-dragon2` 為 `absent`；P0 已記錄 `repo` 為 `present`，所以 ENV 立即派出 | §0.4 | ENV-1 to ENV-3 |
| F1C | 2 | P0, ENV | `repo`, `env-usine`, `compute` | 是 | 無：F1C `blocked` 時 Gate F 保持關閉，需要 F1C 的 WP 經傳遞結束（§0.6：F1Cb、N2、P2、E2 為 `skipped`，R 軌道為 `unavailable`），RC 把 D10 列入報告供 CP1 決定 | §F1C | F1C-1 to F1C-6 |
| G2 | 1 | P0 | `repo` | 否 | 無：G2 `blocked` 時於 CP1 回報；RC 照常執行，因為它的前置只須已終止 | §G2 | G2-1, G2-2 |
| G3 | 2 | P0, ENV | `repo`, `env-usine`, `compute` | 是 | 無（關鍵） | §G3 | G3-1 to G3-6 |
| H1 | 1 | P0 | `repo`, `net-data`, `net-literature` | 是 | 無法轉錄的項目寫入 `unresolved_inputs`，並依下游 WP 列出；卡片需要此類項目的 WP 在該步驟停止並升級（`blocked`；R 軌道為 `unavailable`） | §H1 | H1-1 to H1-6 |
| G1 | 3 | G3 | `repo`, `env-usine`, `compute` | 是 | 無（關鍵） | §G1 | G1-1 to G1-3 |
| H2 | 2 | H1 | `repo`, `net-arxiv`, `net-literature` | 是 | 取不到 Heisig 2020 共變異數：H2 不含它們照常合併，R2 在需要它們的步驟成為 `unavailable` | §H2 | H2-1 to H2-3 |
| P1 | 3 | G3, H1 | `repo`, `env-usine`, `net-arxiv`, `net-literature`, `compute`；其 DRAGON2 備援另需 `env-dragon2` | 是 | USINE V3.5 無反核模組：改用 DRAGON2（P2 與 R2 隨之另需 `env-dragon2`），否則 P1 `unavailable`，P2、R2 經傳遞跟隨；無能量基底：P1 照常合併，P2 走備援分支 | §P1 | P1-1 to P1-7 |
| F1Cb | 3 | F1C, H1 | `repo`, `env-usine`, `compute` | 否 | 無：升級（`blocked`）；V1 因需要 F1C-7 而 skipped | §F1C 步驟 6 | F1C-7 |
| R1 | 3 | H1, F1C | `repo` | 否 | 附歸因的部分重現（不計入 V1） | §R | R-1 to R-4 |
| M1 | 4 | G1 | `repo`, `net-literature` | 是 | 無（Kuhlen–Mertsch 為選用） | §M1 | M1-1 to M1-7 |
| N1 | 4 | G1, G3, H1 | `repo`, `net-data`, `compute` | 是 | 取不到 Voyager 資料：固定一個 LIS 約定並記錄（P16）；N1-2 因而以允許的失敗（§0.6）不通過，verifier 引用資料無法取得的證據，並回報 | §N1 | N1-1 to N1-4 |
| E1 | 3 | G3, H1, H2 | `repo`, `compute` | 否 | 無 | §E1 | E1-1 to E1-3 |
| N2 | 5 | N1, H2, F1C | `repo`, `env-usine`, `compute`；`env-dragon2` 只用於 N2-6（選用） | 是 | 沒有 DRAGON2 或其為 partial，或其 `isotopic-lis` 因 verifier 以證據歸於 DRAGON2 的原因失敗：N2-6 為允許的失敗（§0.6）並回報；USINE 擬合繼續，N2 照常合併 | §N2 | N2-1 to N2-6 |
| T1 | 5 | G1, M1, H2, N1 | `repo`, `compute` | 否 | 無（provider 模式已實作，Gate F 前一律拒絕（T1-6），但不在此執行） | §T1 | T1-1 to T1-6 |
| R3 | 4 | E1, F1C | `repo`, `compute` | 否 | 附歸因的部分重現 | §R | R-1 to R-4 |
| E2 | 4 | E1, F1C | `repo`, `env-dragon2`, `compute` | 否（選用） | 選用：沒有 DRAGON2 輕子傳播時為 `unavailable`（D11） | §E2 | E2-1, E2-2 |
| P2 | 6 | P1, H2, N2, F1C, M1 | `repo`, `env-usine`, `compute`；P1 改用 DRAGON2 時另需 `env-dragon2`（`conditional_requires`） | 是 | P1 無能量基底：走直接執行的備援分支；推導出的預算超過 5000 次（P2 與 R2 合計）為升級（`budget`）：除非提前回覆設定其上限（§0.6，同時把 R2 退回 `pending`），否則 P2 為 `blocked` | §P2 | P2-1 to P2-6 |
| T2 | 6 | T1, M1 | `repo`, `compute` | 否 | 無 | §T2 | T2-1 to T2-5 |
| R2 | 7 | P2 | `repo`, `env-usine`, `compute`；P1 改用 DRAGON2 時另需 `env-dragon2` | 是 | `unavailable` 或附歸因的部分重現 | §R | R-1 to R-4 |
| R4 | 7 | T2, F1C | `repo` | 否 | 附歸因的部分重現 | §R | R-1 to R-4 |
| V1 | 8 | —；終止：R1、R2、R3、R4、F1Cb | `repo` | 否 | 沒有任何 R 軌道以通過狀態合併，或 F1C-7 未達成（F1Cb 未合併）：V1 `skipped`，於 CP1 回報，不等待回覆 | §V1 | V1-1 |
| RC | 9 | —；終止：其他所有 WP | `repo` | 否 | 無：停止並回報 | §0.11 | WF-3 to WF-15 |

**§0.5 分支、worktree、合併與共用檔。**

- 整合：`.claude/worktrees/crflux-integration`，分支 `worktree-crflux-integration`；只有 orchestrator 寫入。
- WP：WP 為 `ready` 時由 orchestrator 從整合分支 HEAD 建立 worktree（`git -C <toplevel>/.claude/worktrees/crflux-integration worktree add <toplevel>/.claude/worktrees/crflux-<wp> -b worktree-crflux-<wp>`，D9），並在其中啟動 worker；不使用 Agent 工具自己的 `isolation`，因為它會從主 checkout 以自己的名稱分支。絕不 `git stash`；只 commit 到 WP 分支。
- 合併：verifier 回報 PASS（D14 所列的 WP 另需物理審查員 PASS）後，orchestrator 在整合 worktree 執行 `git merge --no-ff worktree-crflux-<wp>`，再執行 `PYTHONDONTWRITEBYTECODE=1 python3 tools/run_all_checks.py --part static` 與 `python3 contracts/rule_registry.py impact <changed paths>` 指出的測試；失敗時中止或還原合併，WP 回到 REWORK。
- 合併順序：同時通過的 WP 依 wave 順序逐一合併，但修改 `adapters/cr-propagation/adapter.json` 的 WP 之間以下方的 adapter 順序為準；`adapters/cr-propagation/adapter.json` 的修改在同時可合併的 WP 之間依 ENV → F1C → G3 → P1 → N2 → E2（此順序優先於 wave 順序；兩者都就緒時 F1C 先於 G3；後合併者把整合分支 HEAD 合併進自己的分支、重跑 conformance gate 並回到 `verifying`），保留先前的 provider 條目。此順序只適用於同時可合併的 WP；尚未就緒或未合併即結束的 WP 絕不阻擋後面的 WP。
- orchestrator 機械式解決的衝突：`CHANGELOG.md` 與 `VALIDATION.md` 的附加段落（依合併順序兩者都保留）與產生檔（重跑產生工具）。其他衝突一律退回 worker，請它把整合分支 HEAD 合併進自己的分支（絕不 rebase），計為一輪重做。此後該 WP 在 `workflow_check.py diff` 的基底改為該整合 commit，因此不計入其他 WP 的檔案，且該 WP 重新驗證。
- 共用檔：每個 WP 都可附加 `CHANGELOG.md`（加在 Unreleased 下，條目以 `crflux <wp>:` 開頭）與 `VALIDATION.md`（附加一段 `## CRFLUX-<WP> — <date> (environment <label>)`）；`profiles/experiments/ams-02/datasets/*` 只由 WP H1 修改，但 N1 卡片所列的 Voyager 紀錄檔只由 N1 修改（在 N1 的 `files` 中逐一列名，絕不用 glob）；`contracts/*` 只由 G3 與 M1；`core/provider/` 與 `core/__init__.py`（`CORE_VERSION` 定義於此，供其 minor）只由 G3；`docs/dev/cr-flux-fits/` 的 campaign 檔案（包括 `approvals.md`）只由 orchestrator（核准者把判定檔寫在 repo 之外）。WP 不修改其卡片與這些規則以外的檔案（`workflow_check.py diff`）。
- contracts 版本：G3 設未發布的 contracts minor `CV-G3`；M1 若在其仍未發布時合併則共用，否則另取 `CV-M1`；正式版本號在 CP1 決定。
- worktree 內的工作規則：只在其中編輯、建置、測試與執行，git 指令使用明確路徑；絕不 `cd` 到主 checkout 或其他 worktree；以 WIP commit 取代裸 `git stash`。執行輸出（檢查的 `--out` 目錄、`hep-research-artifacts/`、provider 快取、外部執行目錄、emulator 訓練集）放在 D16 共用檔案系統上的 `$CRFLUX_OUT/<wp>/`，絕不放進 repo，也不加 `.gitignore` 條目來隱藏（R13）。外部安裝唯讀共用，只經 `HEP_USINE_BIN`、`HEP_USINE_DATA`、`HEP_DRAGON2_BIN`、`HEP_DRAGON2_DATA` 定位；這些變數與 ENV 記錄的站點 module 或有雜湊的環境腳本，只經執行 worktree 的站點檔與 `tools/crflux_job.py` 傳到 Slurm 作業（§0.13）。每個 commit 只做一件事，訊息 `crflux(<wp>): <verb> <object>`；絕不 `--amend` 已回報的 commit 或使用 `--no-verify`。fixture 放在 `tests/adapters/fixtures/cr_propagation/<tool>/`，絕對路徑換成 `<TOOL_HOME>` 或 `<RUN_DIR>`，移除主機與使用者名稱；每個檔案 ≤ 2 MiB，每個 WP 合計新增至多 2 MiB，否則停止並回報。
- verifier：由 orchestrator 在 worker 的 HEAD 建立分離 worktree `.claude/worktrees/crflux-<wp>-verify`，報告後移除。執行 worktree：`.claude/worktrees/crflux-<wp>-run<k>`（§0.13）。不會有兩個 agent 共用一個 worktree。
- 合併後 orchestrator 移除該 WP 的 worktree 及其執行與 verifier worktree；WP 分支與整合 worktree 保留到 CP1，使合併 commit 仍可追溯。

**§0.6 orchestrator 主迴圈**（模式：在固定 DAG 上的 Plan-and-Solve，每個 worker 或 verifier 結果以 ReAct 方式處理）。每一輪：

1. 讀整合分支上的 `status.json`、`escalations.md`、`approvals.md` 與 `decisions.md`，以及 `$CRFLUX_OUT/capabilities.json` 與 `$CRFLUX_OUT/answers.md`，並對每個執行中的 campaign 輪詢一次（模式 B 用 `batch_campaign.py status --config <C>`；模式 A 用 `local_partition.py status --manifest <M> --state <D>`）。
2. 收集完成的 worker 與 verifier 報告；更新每個 WP 的狀態。
3. 依 §0.5 合併 PASS 的 WP；重新計算哪些 WP 的前置都已合併。
4. 對每個 bundle 都已有結果（每個已提交的 campaign 已結束：完成、停在嘗試上限、超過 D16 期限（其餘 chunk 已取消），或模式 A 的背景執行已不存在（續行紀錄中每個 process id 的 `kill -0` 都失敗）；或請求被拒；或提交被拒絕（包括設定雜湊已不等於核准時的雜湊）或在 `reconcile` 後仍未確認；或某請求的 approver 兩次結束都沒有寫出 verdict 檔，視為被拒）的 `waiting-jobs` WP，以其續行紀錄與這些結果派 worker 續做（§0.13）。續行紀錄中沒有任何請求、模式 A 中也沒有任何執行的 `waiting-jobs` WP 不續做：它成為 `blocked`（原因「等待卻無工作」），並套用傳遞規則。對能力都 `present` 的每個 `ready` WP 派工，最多 6 個 worker 同時進行（最寬的 wave 有 5 個 WP），使用 §0.8 的指派訊息；對每個完成的 worker 派一個 verifier（與 worker 不同的 agent），D14 所列的 WP 另派一個物理審查員。
5. 依 §0.9 套用備援與升級，再套用下方的傳遞與死鎖規則。對續行紀錄中列出的每個新提交請求派一個提交核准者並記錄派工；把每個判定抄入 `approvals.md`；對每個已核准的請求，先確認設定雜湊仍相符，再以其種類的指令提交（試跑用 `batch_campaign.py submit --config <C> --submit --pilot --bundle <digest>`，完整 campaign 用 `submit --config <C> --submit --chunks <approved ids> --bundle <digest>`，失敗 chunk 用 `resubmit --config <C> --submit --bundle <digest>`，且須其 dry run 列出的正是核准的 chunk id），並把提交 id 記入 `approvals.md` 與該 WP 的狀態項。
6. 把狀態變更 commit 到整合分支（`crflux(status): <summary>`）；只有 orchestrator 寫狀態檔。
7. 若有工作進行中（有 worker、verifier 或核准者在執行、有 WP 為 `waiting-jobs`，或有 campaign 的 chunk 仍在排隊或執行），排定心跳（30 分鐘後的排程喚醒；核准者只在結束前算作執行中，步驟 4 會結束其核准者兩次結束都沒有判定的請求）並結束本輪。否則每個 WP 都已終止（由死鎖規則保證），執行 RC。

worker 報告狀態對應的 WP 狀態：DONE → `verifying`；WAITING_JOBS → `waiting-jobs`；PARTIAL、BLOCKED 與 NEEDS_CONSENT → `blocked` 並升級（`blocked` 或 `consent`）。WP 狀態：`pending` → `waiting-capability` 或 `ready` → `dispatched` →（`waiting-jobs` → `dispatched`）* → `verifying` → `merged`。當「前置（已合併）」中的每個前置都 `merged`，且每個「終止」前置都處於終止狀態時，WP 為 `ready`。worker 回報 WAITING_JOBS 時其 WP 進入 `waiting-jobs`；續做不計入派工上限，續做次數受該 WP 的執行預算（D7）與卡片的迴圈上限約束。REWORK 使 `verifying` 回到 `dispatched`；達到 §0.7 的上限，或需要人為決定的升級（不含允許失敗的通知，也不含 ENV 的 `tolerance-miss`，那是通知：ENV 照常合併，該能力維持 `partial` 直到有回覆），為 `blocked`；採用備援為 `skipped`（記錄所用備援）或 `unavailable`（軌道結果，附原因）。`merged`、`skipped`、`unavailable` 與 `blocked` 為終止狀態，下方的傳遞與死鎖規則使每個 WP 都到達其中之一。

- **傳遞。** 當某 WP 以 `blocked`、`skipped` 或 `unavailable` 結束，凡在「前置（已合併）」中需要它的 WP 都成為 `skipped`，原因為「prerequisite <id> <state>」（R 軌道為 `unavailable`），並遞迴進行；除非該前置的備援說明了依賴者如何繼續（P1 無能量基底時仍為 `merged`，P2 走其備援分支）。「終止」前置不傳遞：V1 與 RC 依其前置實際到達的狀態執行。
- **選用 WP。** 所需能力為 `absent` 的選用 WP 立即成為 `unavailable`（沒有 DRAGON2 時的 E2，D11）；能力為 `partial` 時則與其他 WP 一樣等待（`waiting-capability`）。
- **允許的失敗。** WP 的備援中指名允許失敗的驗收條目（N2-6 與 N1-2）在 verifier 引用證據（檔案與行號）證明備援的觸發條件成立時不妨礙 PASS，否則即為失敗：verifier 將其記為 `failed (allowed)`（其所需能力為 `absent` 或 `partial` 時記為 `not run (allowed)`），WP 照常合併，該失敗以不改變任何狀態的通知升級。
- **死鎖規則**（在步驟 5 最後套用，先派出核准者並提交已核准的請求）。當沒有 worker、verifier 或核准者在執行、沒有 WP 為 `waiting-jobs`、沒有 campaign 有排隊或執行中的 chunk，且沒有 WP 為 `ready` 時，仍在 `pending` 或 `waiting-capability` 的每個 WP 都成為 `blocked`，以缺少的合併或能力為原因，並套用傳遞。因此迴圈一定會到達 RC，CP1 收到所有待決的決定，D10 也在其中。
- **提前回覆。** 維護者可把待決升級的答案寫入 `$CRFLUX_OUT/answers.md`（在 repo 之外；`decisions.md` 仍只由 orchestrator 寫入）。答案必須以維護者的 SSH 金鑰簽署（`ssh-keygen -Y sign -n crflux-answer`），並能以 CP0 時記入 `decisions.md` 的公鑰驗證（D16）才算數；未簽署或驗證失敗者記錄下來，留待 CP1。orchestrator 在每一輪的步驟 1 讀取它並檢查每個簽章；對每個新答案，先記入 `decisions.md` 再套用：能力的決定寫入 `capabilities.json`（`present` 或 `absent`），預算的答案成為該 WP 的上限，並重新開啟該 WP（`blocked` → `ready`；若答案使它所需的能力成為 `absent`，則改為 `unavailable` 並套用傳遞規則），把因它而傳遞結束的 WP（`skipped` 或 `unavailable`，包括 R2）退回 `pending`。RC 不等待答案；未回答的升級在 CP1 決定，沒有 agent 會去詢問。

**§0.7 上限（maximum-iteration 上限）。**

| 迴圈 | 上限 | 達到時 |
|---|---|---|
| worker 對同一個失敗檢查的修正 | 3 次（同一錯誤連續 2 次相同嘗試也停止） | worker 回報 PARTIAL 並附原因 |
| verifier 回報 REWORK 後的重做 | 2 輪 | WP 成為 `blocked` 並升級 |
| 一個 WP 的派工次數 | 3 | `blocked` |
| 改變狀態的 orchestrator 輪數 | 200（沒有改變任何狀態的心跳喚醒不計；等待時間受 D16 的 campaign 期限限制） | 停止派工，取消執行中的 chunk（`cancel --approve-cancel`），把每個未終止的 WP 標為 `blocked`（原因：輪數上限），等到 `status` 顯示沒有排隊或執行中的 chunk（超過 D16 期限仍未結束的已取消作業記為仍在執行），再執行 RC |
| 同時進行的 worker | 6（最寬的 wave 有 5 個 WP；verifier 與核准者不計入） | 其餘等待 |
| campaign 每個 chunk 的嘗試 | 2（`max_attempts`；兩次以同樣方式失敗的 chunk 停止） | 該 chunk 為 `failed`；worker 回報，WP 升級 |
| 同時執行數 | 模式 A：最多（配置核心數 − 2）個 `local_partition.py run` 程序，由執行 campaign 的 WP 平分；模式 B：各 campaign 的 `throttle` 總和不超過 D16 的 `throttle` | 其餘 chunk 等待 |
| 心跳 | 30 分鐘（每次喚醒也輪詢 campaign） | — |
| 同一 campaign 被核准者拒絕的次數 | 2 | 該 WP 為 `blocked` 並升級（`consent`）；維護者在 CP1 或以提前回覆決定 |
| 計算 | D7（F1C 與 F1Cb 合計 2600 次 USINE；P2 與 R2 合計為 P2 核准的上限；其他 WP 1000 次後升級） | 停止該 WP 並升級（`budget`） |
| WP 內的迴圈 | 依各卡片（F1C 步驟 4：3 輪；P2：每質量點 5 次重啟，失敗 toy 超過 2% 停止；T1：外迴圈 50 次、20 次 sweep） | 依卡片 |

**§0.8 訊息。**

*指派訊息（orchestrator → worker）*：本文件的絕對路徑（唯讀）；WP id、標題、worktree 與分支；起始的整合 commit 與其前置的合併 commit；該 WP 凍結的驗收條目（id 與原文）；已同意的動作，依 D3–D5 與 D7 寫成 "Consented: <action>, <scope>, <date>"；`capabilities.json` 記錄的 `CRFLUX_OUT`、`HEP_USINE_BIN`、`HEP_USINE_DATA`、`HEP_DRAGON2_BIN`、`HEP_DRAGON2_DATA`；計算模式（D15）、D16 的 Slurm 參數與該 WP 可用的同時執行數；續做時附續行紀錄的路徑；採用的待決問題答案與預設（D 項目）；以下的報告格式。worker 只做列出的動作；其他一律以 `NEEDS_CONSENT` 回報。

*verifier 指示*：WP 卡片、其凍結的驗收條目、分支、HEAD 與基底 commit、verifier worktree 的路徑、worker 在 `$CRFLUX_OUT/<wp>/campaigns/` 下的執行輸出與其執行紀錄（不含 `report.md` 或 `resume.json`），以及執行 `python3 <toplevel>/.claude/worktrees/crflux-integration/plugins/hep-research/docs/dev/cr-flux-fits/workflow_check.py diff --work-package <WP> --base <base> --plugin-root <verifier worktree>/plugins/hep-research` 的指示。不含 worker 的對話或報告結論。

*worker 報告（最後一則訊息，同時寫入 `$CRFLUX_OUT/<wp>/report.md`；DONE 或 PARTIAL 報告之前須有最後的 commit `crflux(<wp>): done`）*：

```
WP: <id>   Status: DONE | PARTIAL | BLOCKED | NEEDS_CONSENT | WAITING_JOBS
Worktree: .claude/worktrees/crflux-<wp>   Branch: worktree-crflux-<wp>   HEAD: <sha>   base: <integration sha>
Files changed: <paths, marked added/modified>
Acceptance criteria: one line each (<ID> passed / failed / not run), with evidence
Checks: run_all_checks (passed/failed, --out path), check_relocation, check_wiring, check_naming
Run records: computational-run references, environment label, external-code runs used / cap (D7), nodes and Slurm job ids
Campaigns: config or manifest path, submission ids, chunk states; for WAITING_JOBS the resume note path and the next step
Decisions used: D-items and defaults applied; new open issues
Deviations from the card, with reasons
Escalate: none | type, evidence, suggested decision
Consent needed: (for NEEDS_CONSENT) action, scope, reason
Not done, and why
```

*verifier 報告*：`VERDICT: PASS | REWORK`，每個驗收條目一行，標 `pass`、`fail` 或 `not-run` 並附證據（`judgment` 條目須引用檔案與行號），以及 `diff` 檢查結果。

**§0.9 停止、備援與升級佇列。** worker 在下列情況停止並回報，不猜測：所需動作未獲同意；驗收數值在本文件與 D8 中都沒有；會修改卡片與 §0.5 以外的檔案；repository 與 Repository Context 不同；同一錯誤在 §0.7 上限後仍存在；某檢查在整合基底上就已失敗（回報，不修無關的失敗）；結果未達容許誤差且無法歸因；`VALIDATION.md` 的容許誤差需要放寬；步驟需要 D2 叢集或 session 缺少的計算能力（`BLOCKED: environment env-slurm required`）；某次執行必須在 login 節點上進行；命名閘門拒絕新名稱。orchestrator 隨即在 `escalations.md` 寫入一項：WP；類型（`capability`、`tolerance-miss`、`rule-conflict`、`repo-mismatch`、`budget`、`blocked`、`consent`）；證據；已嘗試的處理；受影響的下游 WP；建議的人為決定。它套用派工表中該 WP 的備援，並繼續推進所有不受影響的 WP；只有當關鍵 WP 沒有備援時關鍵路徑才停止。絕不為了讓結果通過而放寬容許誤差或改寫驗收；未達標時記錄並歸因。

**§0.10 續行。** session 結束後，新的主 session 先輪詢每個 campaign（Slurm 作業比 session 活得久），再檢查整合 worktree 存在、`status.json` 可讀、進行中 WP 的分支存在，並依狀態逐一核對每個 WP。有本次派工的完成標記（worker 報告位於 `$CRFLUX_OUT/<wp>/report.md`，且有最後的 commit `crflux(<wp>): done`，兩者都比 `status.json` 記錄的派工新）的 `dispatched`，報告為 DONE 時交給 verifier，為 PARTIAL 時連同其升級成為 `blocked`（§0.6）；續行紀錄比最後 commit 新的 `dispatched` 視為 `waiting-jobs`（worker 回報 DONE 或 PARTIAL 時會刪除其續行紀錄）；兩者皆無的 `dispatched` 從其最後的 commit 重新派工（保留進行中的 commit；計入派工上限）；沒有 verifier 報告的 `verifying` 派新的 verifier（不計為一輪重做）；分支已合併進整合分支 HEAD、但狀態未更新的 WP，重跑 §0.5 的合併後檢查後記為 `merged`，否則還原該合併（`git merge` 與狀態 commit 之間當機）。派工、重做與續做的計數都保存在 `status.json`。模式 B 中結果不明的提交以 `batch_campaign.py reconcile` 檢查，agent 絕不重新提交或 reset；因為 `confirm` 是人的動作，該 WP 帶著 `unconfirmed` 的結果續做，其部分輸出不合併，並升級（`consent`），除非維護者執行 `batch_campaign.py confirm` 並在 `answers.md` 中說明，否則為 `blocked`；orchestrator 在步驟 1 讀到後，以已確認的結果讓該 WP 續做。背景 agent 完成時會通知；心跳只是安全網。

**§0.11 RC 與 CP1。** RC（orchestrator；每個 WP 都已終止（§0.6 步驟 7），且沒有 campaign 仍有排隊或執行中的 chunk 時）：唯讀擷取來源 repo（`git fetch origin main`，屬 D4 的讀取），再把最新 `main` 合併進整合分支（`git merge origin/main`，絕不 rebase）；執行 `python3 tools/run_all_checks.py --out "$CRFLUX_OUT/rc/checks"`、`python3 tools/check_relocation.py --out "$CRFLUX_OUT/rc/reloc"` 與 `python3 tools/check_naming.py`；寫 `docs/dev/cr-flux-fits/campaign-report.md`（新增（new）：每個 WP 的狀態、逐條驗收結果與證據、每項升級及其處理、所用備援、未解問題、相對 D7 的執行次數）與 pull request 草稿 `docs/dev/cr-flux-fits/pr-draft.md`（新增（new））；通知維護者（D13）。在 CP1，維護者合併到 `main`、push、決定 contracts 與 core 的正式版本、決定是否進入 v1（D12），並處理未解的升級項目。

**§0.12 慣例。**

- 本 campaign 在 env-slurm（D2 叢集）上執行；`VALIDATION.md` 的標題寫作「(environment env-slurm)」。「環境 E2」是 r3 的主機標籤（`VALIDATION.md` 中的 macOS arm64 主機，背景中 K1 的數值在此量得），本文件寫作 env-E2，絕不單寫 E2。兩個標籤都與本計畫的 WP E2 及 r3 的 WP E2（以「r3 E2 的工具」引用）無關。
- 每次網路存取都屬於 D4 所列，並記錄 URL 與存取日期。
- 以下每張 WP 卡片版面相同：先是欄位清單（前置、能力、關鍵、備援、同意、驗收），再依序列出步驟。步驟依書寫順序執行；標為「先做」的步驟在其他步驟之前執行。

**§0.13 在 Slurm 上平行執行。**

- **兩個層級。** WP 依 wave 平行執行（派工表），各自在自己的 worktree；WP 內每組互相獨立的外部程式執行或 toy 都作為一個分割的 campaign 平行執行。依序的部分維持依序：F1C 連續的判定迭代與 Newton polish、T1 的外層 LIS 迭代、需要前一步結果的步驟。
- **Worktree。** 每個 WP 的 worktree（`.claude/worktrees/crflux-<wp>`）位於 D16 共用檔案系統上的 repo checkout 之下，計算節點上的作業看得到；每個 worktree 只有一個 agent。campaign 絕不從 worker 正在編輯的 worktree 執行：worker 先 commit，再在該 commit 建立分離的執行 worktree，`git worktree add --detach <toplevel>/.claude/worktrees/crflux-<wp>-run<k> <sha>`，在其中寫入站點檔 `crflux-site.json`，並以該執行 worktree 作為 `--worker-root` 凍結 campaign；每個作業以絕對路徑啟動執行 worktree 中打包的 `tools/crflux_job.py`（adapter 不設工作目錄），該 commit 記入 `approvals.md` 與每筆執行紀錄。執行 worktree 在 WP 合併後移除。
- **Campaign。** 每個 campaign 都有含逐 chunk 種子的 manifest：模式 A 先 `local_partition.py plan` 再 `run`；模式 B 依序 `batch_campaign.py plan`、`freeze`、試跑（`submit --pilot`）以決定 `time_limit` 與 `memory_mb`，再完整提交。輸出放在 `$CRFLUX_OUT/<wp>/campaigns/<name>/`；合併（`merge`）要求每個 chunk 恰好一次；一個小子集的合併結果須在 WP 宣告的容許誤差內等於同子集的單行程執行（每種 campaign 檢查一次）。每次嘗試（包括試跑與重新提交）都計入 D7，D7 計算外部程式執行（一次 USINE 或 DRAGON2 呼叫）；沒有外部程式執行的 campaign（閉式或樣條擬合的 toy 與掃描）以 core-hour 限制（每作業 CPU 數 × 牆鐘時間，加總所有嘗試）。每個 campaign 的 `limits` 依其試跑設定（chunk 數 × 嘗試次數 × 每 chunk 時間 × 每作業 CPU 數，與 `core/partition/limits.py` 計算 core-hour 的方式相同），orchestrator 在 `status.json` 保存所有 campaign 的累計，累計絕不超過 D16 的整體總量。
- **本計畫的平行單元。** ENV：兩個建置作業、合成試跑與 live 測試作業。F1C：步驟 1 的診斷執行（112 個線上點，最多 200 次）、步驟 2 的 20 個一致性點、每次判定迭代的 2n² + 2n = 144 次 stencil 執行、每輪回應曲面的 90 個設計點與 17 次直接檢查。P1 與 P2：每個傳播點的能量基底執行、備援分支的直接執行、逐質量點擬合與 background-only toy。N1（兩組 n ≥ 1000 的 toy）、N2（break-scan toy，n ≥ 1000）、E1（邊界 toy）、T1（n ≥ 500 的 toy；τ = 0 時逐時段最小化互相獨立）、T2（族校正、T2-4 的 toy）、R2 與 R3（其 toy 與掃描）。
- **chunk 內失敗的擬合。** 不收斂的 toy 或擬合是成功 chunk 的輸出（逐 toy 記錄其狀態），不是失敗的 chunk，因此 campaign 仍能完整合併；P2 的「失敗 toy 超過 2%」之類的停止規則計算這些狀態。只有作業本身失敗時 chunk 才算失敗。逾時或記憶體不足（且資源已變更）、被搶占、遇到節點故障或遺失的 chunk 可重新提交（worker 的 `resubmit` 請求），最多到 `max_attempts`；failed、held、cancelled 或 unknown 的 chunk 需要人做 `reset`，因此維持失敗，其 campaign 停在嘗試上限。
- **位置。** 外部程式執行、toy 批次與建置都不在 login 節點執行；單元測試與靜態檢查可以。
- **等待與提交。** worker 絕不提交，也不等待作業。模式 B 中它建立並凍結自己的 campaign（`plan`、`freeze`），寫續行紀錄 `$CRFLUX_OUT/<wp>/resume.json`（已完成的步驟、campaign 設定、提交請求：請求 id、bundle digest、設定雜湊、種類、chunk、執行 worktree commit、campaign 種類與每 chunk 執行數；下一步）並回報 WAITING_JOBS；對失敗的 chunk 它凍結 `resubmit` 請求，最多到 `max_attempts`；由 orchestrator 讓每個 bundle 經核准後提交（§0.6）。模式 A 中沒有 approver，worker 在擬合 campaign 前自行檢查核准條件第 8 項（F1C 未合併時不啟動任何擬合），在背景啟動其 `local_partition.py run` 程序（每個 manifest 與狀態目錄一個），在續行紀錄寫入每個 manifest 與狀態路徑、執行 worktree commit、每個 process id 與啟動時間，並回報 WAITING_JOBS；orchestrator 在其回報時依續行紀錄再檢查第 8 項，不符則停止該執行並把 WP 列入 escalation。D16 的每 campaign 期限自該啟動時間起算。續做的 worker 會收到每個 campaign 的結果：完成、停在嘗試上限、超過期限、執行遺失（模式 A）、被拒（附未通過的政策項目）、提交時被拒絕，或未確認。
- **核准佇列。** `docs/dev/cr-flux-fits/approvals.md`（新增（new）；僅 orchestrator）每個提交請求一項：request id、bundle digest、設定雜湊、種類（`pilot`、`full`、`resubmit`）、chunk id、WP、執行 worktree 的 commit（對照續行紀錄檢查）、campaign、campaign 種類、每 chunk 的執行數、嘗試次數、資源、估計 core-hour、所派的核准者、從判定檔抄入的核准者判定，以及提交後的提交 id。campaign 種類是一個指令範本及其 chunk 大小；每種的第一個 campaign 從單 chunk 試跑開始。bundle digest 不涵蓋設定與種類，所以核准是逐請求而非逐 digest：試跑、完整 campaign 與重新提交是分開的請求，各自核准，完整提交以 `--chunks` 傳入的正是核准的 id。試跑結束後 worker 續做，依其結果設定資源，再請求完整 campaign。
- **核准政策**（核准者逐項檢查，全部成立才核准；它絕不評估物理）：
  1. `batch_campaign.py verify-bundle --config <C> --bundle <digest>` 回報 bundle 完全相同，且設定的雜湊等於請求中的雜湊。
  2. 該 campaign 是本文件為該 WP 列出的平行單元（上方清單，或其卡片描述的執行）；該 WP 為 `dispatched` 或 `waiting-jobs`；且核准者既非該 WP 的 worker、其 verifier，也非 orchestrator。
  3. 指令從 WP 的執行 worktree（記錄的 commit）執行 `tools/crflux_job.py`；該 worktree 與整合基底的差異只在該 WP 的 `files` 與 `common_files` 內（`workflow_check.py diff --plugin-root <run worktree>/plugins/hep-research`），其站點檔 `crflux-site.json` 只含 D16 的 prefix、ENV 記錄的程式雜湊（D5、D6）、§0.4 的 `HEP_*` 變數與 live-test 開關（F1C 合併後，對 F1C 合併時指名的 WP，另含 F1C 建置 campaign 記錄的 patch 版 USINE prefix 與雜湊，D5）；worker 自己新寫的程式碼確實會在任何 verifier 看過之前於此執行，D15 的例外 (c) 在這些限制內接受這一點；或者對 ENV，其步驟 1 的探測試跑（`adapters/batch-schedulers/` 的合成範例 campaign，不含外部程式）與步驟 3 的 live 測試（經 `tools/crflux_job.py` 執行 `python3 -m unittest tests.adapters.test_cr_propagation`）；若是建置 campaign（ENV 的兩個建置、F1C 的 patch 版 USINE），則只執行 經 `tools/crflux_job.py build` 執行的 D5 或 D6 記錄建置步驟（configure、`cmake`、`make`，使用站點的 module），作用在已 clone 到共用 prefix 的原始碼上；不使用網路。
  4. `campaign_dir` 與所有輸出都在 `$CRFLUX_OUT/<wp>/campaigns/` 之下；建置 campaign 另只寫入其 D16 安裝 prefix（F1C 的 patch 版寫入自己的 prefix，D5）。
  5. 種類與指令相符（`pilot` 請求以 `--pilot` 提交，一個 chunk）。partition、account 與 QoS 等於 D16，且設定明確給出 `resources.time_limit` 與 `memory_mb`（Slurm adapter 拒絕沒有 `time_limit` 的設定）；`time_limit` 與 `memory_mb` 取自此種 campaign 已完成的試跑，或在同種 campaign 有記錄的逾時或記憶體失敗後調高，但絕不超過 D16 所定的每作業上限，且每次調高都是新的 `resubmit` 請求；試跑使用 D16 的每作業預設值（一個 chunk，`submit --pilot`）。
  6. chunk 數 × 每 chunk 執行數 × `max_attempts` 在該 WP 預算擁有者（D7：F1Cb 屬 F1C，R2 屬 P2；P2 的預算是其第一個 commit 的推導，在此對照 5000 上限檢查；推導之前的 P2 基準測試 campaign 只對照 5000 上限檢查，並計入該上限）的剩餘外部程式執行預算內；campaign 的 `limits` 在 D16 整體總量的剩餘量內；兩種剩餘量都先扣除 `status.json` 為已核准但未結束或正在核准的請求保留的量；`throttle` 在該 WP 分得的 D16 份額之內。
  7. 種子由 manifest 逐 chunk 給定，且沒有 chunk 與已合併者重複。
  8. Gate F：ENV、F1C、F1Cb 以外的 WP，若其指令執行擬合（呼叫 USINE 或 DRAGON2 的似然最小化；擬合工具包括 `propagation_fit.py`、`covariance_fit.py` 與 `modulation_series_fit.py`，其他做同樣事的工具也算），則 F1C 已合併，且 `git merge-base --is-ancestor <F1C merge commit> <run-worktree commit>` 成功。不做最小化的 conformance、建置、診斷與 ENV 執行不算擬合；標為診斷但做似然最小化的執行算擬合。
- **拒絕。** 被拒的 bundle 在續做時附未通過的項目退回其 worker；同一 campaign 被拒 2 次後該 WP 升級。核准者不核准政策以外的任何東西，執行期間政策不放寬。
- **登錄主機。** session 在 `tmux` 或 `screen` 中執行以免斷線中止，並遵守站點的登錄節點政策（D16）；若 session 結束，作業繼續執行，依 §0.10 續行。

#### §1 架構

```mermaid
flowchart TB
  D[H1 資料記錄 + H2 共變異數模型] --> L
  subgraph PR[預測：cr-provider/1]
    U[USINE / DRAGON2：核、p̄ LIS]
    PB[p̄ 源項 profile]
    EP[輕子 provider E2]
  end
  E1P["e⁺ 現象學 profile E1（top of atmosphere）"] --> L2["covariance_fit.py"]
  D --> L2
  L2 --> INF
  PR --> MOD["調變：fit 端，逐同位素，M1 模型庫"]
  MOD --> L["likelihood：propagation_fit.py（時間積分）或 modulation_series_fit.py（時間序列）"]
  L --> INF[推論：剖面、toy 校正、簡併、模型族表]
```

設計要點：
- **一次傳播，多次調變。** LIS 只依傳播與源參數；時間序列中，LIS 在外層每次迭代算一次，所有時段的調變在內層對同一 LIS 作用。
- **逐時段剖面化。** 給定 LIS 與共用 nuisance，各時段的 φ 只透過該時段資料（加上時間相關系統誤差的鄰近相關）耦合；τ = 0 時每個時段的參數是獨立的小型最小化（對 force field 這類單參數模型為一維），τ > 0 時以帶狀共變異數做區塊座標下降，最後以全域 Newton 步確認並輸出全共變異數。
- **模型族乘積。** 每個結果附上族表：傳播族 × 截面集 × 共變異數模型 × 調變模型，各帶 toy 校正的 Δχ²，但共變異數模型改附其 H2 驗證狀態（P25）（r3 C2-3 的延伸）。

#### §F1C r3 F1 收斂（第一個 WP；Gate F）

- **前置（已合併）：** P0, ENV
- **能力：** `repo`, `env-usine`, `compute` · **Wave：** 2 · **關鍵：** 是
- **備援：** 無：F1C `blocked` 時 Gate F 保持關閉，需要 F1C 的 WP 經傳遞結束（§0.6：F1Cb、N2、P2、E2 為 `skipped`，R 軌道為 `unavailable`），RC 把 D10 列入報告供 CP1 決定
- **同意：** D5（建置並修改 USINE 輸出格式，2026-11-13 已同意）
- **驗收：** F1C-1 至 F1C-6
- **F1Cb（步驟 6）：** 前置 F1C, H1；驗收 F1C-7；worktree `crflux-f1cb`

worktree `crflux-f1c`；除 P0 與 ENV 外無前置；在 D2 叢集（env-slurm）上使用 ENV 建置的 USINE V3.5。背景中 K1 的數值在 env-E2 上量得，所以步驟 1 在任何規則使用 σ_f 之前，先在此叢集上重新量測 σ_f，凡依賴 σ_f 的門檻都採用此處量得的值。依固定順序 plan-and-solve；以下所有規則與門檻在第一次 USINE 執行前寫入 `VALIDATION.md`（R9）。D9（δ 與 K10 窗）、1e-5 基準與 K1 的接受條件 EDM ≤ max(1e-5, σ_f) 都不放寬。

1. **診斷（上限 200 次 USINE）。** 在 BIG 的報告點（SLIM 與 QUAINT-Vc0 的報告點則只沿兩個最平特徵向量：BIG 8 + 2 條線、其餘各 2 條，每線 8 點，共 112 次），沿每個被判定座標與 F 最平的兩個特徵向量，於 ±{0.04, 0.25, 0.5, 1} 條件 σ 處計算 -2 ln L。每條線以三次式擬合，殘差散佈依尺度分成白雜訊部分（±0.04 點）與平滑部分（較大尺度），並比較 K1 在 1σ 的中心差分梯度與迴歸梯度。紀錄依執行前提交的規則逐族指出主因：(A) 平滑數值誤差：±{0.25, 0.5, 1}σ 處三次擬合殘差的 RMS 超過 ±0.04σ 處的 3 倍；(B) 相關造成的截斷：沿某平坦特徵向量，1σ 中心差分梯度與迴歸梯度之差超過其雜訊預測標準誤的 3 倍；(C) 兩者；皆非：逐族記錄（F1C-1），只適用步驟 2–3。
2. **從源頭消除雜訊。** 不論走選項或 patch，只要 USINE 的輸出改變，provider `usine` 就升為 0.4.0 並重跑 conformance gate；讀取 ROOT 輸出只需外掛程式碼（叢集上有 ROOT 6，`env-root`）。步驟 2 只有在兩份紀錄都齊全時才算不可行：對 V3.5 原始碼與文件搜尋輸出精度選項或雙精度輸出的紀錄，以及一次失敗的 patch 嘗試（建置錯誤、授權，或任何物理輸出改變）。先找 USINE 輸出更多位數或雙精度輸出（ROOT 檔，由外掛程式碼讀取；同樣要升版並重跑 conformance）的選項［I：需查 V3.5 原始碼］。若沒有，僅對 USINE 輸出格式做本地 patch，不動物理：最多數行，記錄 patch 雜湊，provider `usine` 升為 0.4.0，重跑 conformance gate（contracts 3.16.0 規則）。一致性測試：在 20 個已記錄點上，新輸出四捨五入到 6 位後須與同一叢集上未 patch 版本的表完全相同。之後以 K1 的 stencil 重量 σ_noise，預期至少下降 100 倍。已同意：建置並 patch USINE V3.5（僅輸出格式，不動物理），F1C，2026-11-13（維護者）；主 session 把這一行抄進 F1C 的指派訊息（§0.8、D5）。此同意不涵蓋 push、merge、contracts 或 core 版本 bump，也不涵蓋輸出格式以外的任何 USINE 修改。
3. **白化的判定座標。** `propagation_fit.py` 新增 opt-in 的 `optimizer.coordinates: "whitened"`：收斂判定、其差分與 polish 都在 u = Lᵀ(t − t₀) 中進行，L 取起點 F = JᵀJ 的 Cholesky 因子（含先驗的最小平方 Jacobian，與 K1 相同）。如此每個白化座標的變異膨脹因子為 1，消除原因 (B)。參數仍以原座標回報，EDM 不變。合成測試：變異膨脹因子 1000 的二次式，加上沿其平坦特徵向量的三次項與 K1 σ_f 大小的白雜訊；沿軸判定失敗、白化判定通過（純二次式上兩者的中心差分都是精確的，該測試證明不了什麼）。
4. **回應曲面判定：只在步驟 2–3 未能收斂、且依步驟 1 提交的規則該族診斷為 B 或 C 時使用**：步驟 2 不可行（上述兩份紀錄齊全），或更多位數加上白化座標後仍有族未收斂。二次迴歸會像 K1 的 stencil 一樣吸收平滑數值誤差，所以若（依步驟 1 提交的規則）只有原因 A 且步驟 2 不可行，WP 改以 BLOCKED 結束；若為原因 C，只有在步驟 2 已完成時才進入步驟 4；原因 C 且步驟 2 不可行即以 BLOCKED 結束。在 ±1 白化 σ 內取 2·(n+1)(n+2)/2 個設計點，對 -2 ln L 做二次迴歸，其 EDM 以 -ln L 計算（見下）。接受條件：迴歸最小值與 t̂ 的 Mahalanobis 距離 ≤ 0.055σ（K1 聲明的數值；刻意比 K1 雜訊底下的 sqrt(2σ_f) 嚴格，BIG、SLIM、QUAINT-Vc0 分別為 0.059、0.069、0.083）；迴歸 EDM 以 -ln L 計算（擬合的 -2 ln L 二次式的一半，即 K1 σ_f 所用的尺度），≤ max(1e-5, σ_f)，且其標準誤小於該門檻的一半；並在迴歸最小值及沿每個白化軸 ±0.5σ 處直接執行 USINE（n = 8 時共 2n + 1 = 17 點），其殘差相對 σ_noise² 加迴歸預測變異的 χ² 低於其 99% 分位數（逐點 2σ 的規則會讓正確的迴歸約 55% 的機率失敗）。否則移到迴歸最小值重做；迭代上限：maximum 3 輪。這是在任何重擬前固定的新方法，保證不弱於 K1，不算放寬。
5. **重擬** BIG、SLIM、QUAINT-Vc0，從各自 F1 點出發，用步驟 2–3（或 3–4），依宣告判定。一次判定迭代是在當前點計算一次梯度與 Hessian，再做一次阻尼 Newton polish；每族最多 3 次。不另做新的最小平方搜尋（`max_restarts` 0，同 K1），所以重擬的執行次數就是預算中計入的判定迭代。一個族收斂且 δ、K10 都在窗內，才算通過 D9。
6. **χ² 差距（只作歸因，但須在 V1 前經 F1C-7 完成）。** 在 F1C 與 H1 合併後，於獨立 worktree `crflux-f1cb` 執行（階段表 F1Cb 列）。 用 H1 的 AMS C、O 通量，把 C/N/O 源歸一化從 HEAO-3 改為 AMS-02 重跑 BIG，記錄 -2 ln L 與 δ_below 的變化。不屬於 D9；驗收 F1C-7（無例外條款），上限 60 次，計入總數 2600 次內。

預算上限：USINE 總計 2600 次（本計畫先前提出 1600 次，r3 K1 上限 600 次、實用 548 次；已於 Q4 記為確認；涵蓋 F1C 與 F1Cb）；每個步驟、迭代或設計的執行各為一個 campaign，平行進行（§0.13）。最壞情況，以 n = 8 逐步計算：診斷 200 次；步驟 2 約 62 次（20 個一致性點、K1 stencil 40 次、2 次 conformance）；每個族 753 次（3 次判定迭代，每次 2n² + 2n = 144 次，加 3 輪回應曲面，每輪 (n+1)(n+2) = 90 個設計點與 17 次直接檢查），三個族 2259 次；步驟 6（F1Cb）最多 60 次。合計 2581 次，在 2600 次上限內。任何族在適用於它的步驟（2–3，以及允許時的 4；包括步驟 2 已完成的原因 A）之後仍未收斂時，停止並回報（BLOCKED）：Gate F 保持關閉，由維護者決定。F1-1 關閉後 r3 F3 才成為可能，但本 WP 不執行 F3（需 r3 的同意）。對新軌道的結果規則：雜訊處理依序為「更多位數」「更多位數加白化判定」「回應曲面」；宣告預設是此順序中第一個讓三個族都收斂者，適用於 N2、P2、E2，以及 provider 模式 N1 與 T1 中所有 USINE 或 DRAGON2 擬合。驗收 F1C-1 至 F1C-7。

#### §G1 fit 端逐同位素調變

- **前置（已合併）：** G3
- **能力：** `repo`, `env-usine`, `compute` · **Wave：** 3 · **關鍵：** 是
- **備援：** 無（關鍵）
- **同意：** D3 以外不需要
- **驗收：** G1-1 至 G1-3

worktree `crflux-g1`。需要 G3，由它在 `cr-provider/1` 加入逐同位素的 `want` 項目 `isotopic-lis`（目前 `components` 只是可分解 provider 的加成片段，`adapter.json` 的三個 provider（USINE、DRAGON2、emulator）都宣告 `decomposable: false`，而 `cr-secondary-ratio` 的閉式 provider 是可分解的，逐同位素表只能經 `isotope_tables` hook 取得：它由 `adapters/cr-propagation/assets/usine_provider.py` 定義、由 `tools/provider_registry.py` 在 conformance gate 中呼叫；DRAGON2 沒有這個 hook，所以在 N2 之前以 `unsupported-want` 拒絕 `isotopic-lis`）。

**步驟：**

- **(1)** 在 `propagation_fit.py` 加入 fit 端調變路徑：provider 經 `want: ["isotopic-lis"]` 回傳逐同位素 LIS（G3 經 USINE 的 hook 為 USINE 實作；DRAGON2 需要新的逐同位素輸出，於 N2 加入，在此之前因為沒有調變區塊，只服務不帶時段的（未調變）資料集，或不使用），fit 端以既有的 force-field tool contract `contracts/tool_contracts/solar_modulation_force_field.json` 對每個同位素調變後加總（之後由 M1 的模型庫在同一呼叫介面後取代）。
- **(2)** fit 端調變啟用時，擬合不送任何調變參數，所以宣告了調變區塊的 provider（USINE）回傳未調變的逐同位素 LIS；若仍回傳 top-of-atmosphere 預測，由 `propagation_fit.py` 以 `double-modulation` 拒絕（core/provider 本身對帶兩個調變參數的點回 `invalid-request`）。
- **(3)** 一致性測試：USINE 同一點，fit 端與 provider 端（K2）結果比較。

**停止規則：** provider 不提供同位素 LIS 時停止（回報，不退回 provider 端）。

#### §G2 文字更正與 r3 修訂

- **前置（已合併）：** P0
- **能力：** `repo` · **Wave：** 1 · **關鍵：** 否
- **備援：** 無：G2 `blocked` 時於 CP1 回報；RC 照常執行，因為它的前置只須已終止
- **同意：** D3 以外不需要
- **驗收：** G2-1、G2-2

worktree `crflux-g2`。

**步驟：**

- **(1)** 更新 `cosmic-ray-propagation.md`「Tool coverage」為 0.66.1 實況（USINE V3.5 與 DRAGON2 `tested-in-declared-environment`、F1 部分重現、fit 端調變狀態），重跑 `tools/reference_inventory.py`。
- **(2)** 把附錄 A 的修訂套用到 r3 的正文，並在其 Version history 加 r4 列，兩語版同步。

#### §G3 觀測量與軸

- **前置（已合併）：** P0, ENV
- **能力：** `repo`, `env-usine`, `compute` · **Wave：** 2 · **關鍵：** 是
- **備援：** 無（關鍵）
- **同意：** D3（contracts minor `CV-G3`、`CORE_VERSION` minor）
- **驗收：** G3-1 至 G3-6

worktree `crflux-g3`。在 provider 宣告與 prediction 加可選欄位：`quantity`（`flux`、`ratio`、`fraction`）、`species`（含電荷符號）、`axis`（`rigidity`、`ekn`、`energy`）、`level`（`lis`、`top-of-atmosphere`）；`bin_semantics`（`propagation_fit.py` 已會在兩側都給值時比較兩者；G3-4 加上兩側都必須給值）；`want` 項目 `isotopic-lis`；資料集條目加可選的 `charge_sign`，依觀測量的每個帶電項給值（通量一個值，比值或分率每項一個），使 `period` 只承載時間；以及時段白名單語法（見正準名稱）。「電荷相依模型使用的資料集必須帶 `charge_sign`」這項要求屬於 M1，因為這類模型在 M1 才首次出現（M1-6）。fraction 定義為 bin 積分的 e⁺/(e⁺+e⁻)（r3 P2 延伸）。gate 拒絕軸不一致。宣告不帶 `contract_version`（`contracts/validate.py` 第 1741–1743 行），所以沒有 gating 常數能區分新舊宣告。G3 改依 contracts 3.16.0 的前例：新要求（兩側 `bin_semantics`、軸檢查）只適用於使用了任一新可選欄位（`quantity`、`axis`、`level` 或 `want` 項目 `isotopic-lis`）的宣告，沒有這些欄位的宣告照舊通過驗證，因此仍是 contracts minor（r3 R11）。core/provider 的檢查（時段語法、`isotopic-lis`）是 `CORE_VERSION` minor，列入共用檔案表，G3 為唯一修改者。若 `CV-G3` 在 M1 合併前已發布，M1 另取 contracts minor `CV-M1`。G3 同時修正附錄 A 第 5 項：`cr-secondary-ratio` 的閉式 provider 回傳 bin 積分之比（r3 P2），而非 bin 平均。contracts minor（`CV-G3`）。

#### §H1 資料轉錄與最新結果

- **前置（已合併）：** P0
- **能力：** `repo`, `net-data`, `net-literature` · **Wave：** 1 · **關鍵：** 是
- **備援：** 無法轉錄的項目寫入 `unresolved_inputs`，並依下游 WP 列出；卡片需要此類項目的 WP 在該步驟停止並升級（`blocked`；R 軌道為 `unavailable`）
- **同意：** D4（網路讀取）
- **驗收：** H1-1 至 H1-6

worktree `crflux-h1`；需 Q2。

**步驟：**

- **(1)** 以 hep-citations 對每個物種做「最新結果」檢查，記錄被取代者（例如 p̄/p 2016 → 2025 每 rotation 版）。
- **(2)** 從 AMS 官方資料表（首選）或論文補充材料轉錄數值，CRDB 只作交叉檢查並標 secondary。
- **(3)** 每筆記錄填 `bin_semantics`、軸、Ẽ 定義、系統誤差分解（逐來源）、時間相關／無關分類，以及 N2 的 `rigidity_scale` 先驗與 E1 的 `energy_scale` 所需的絕對剛度（或能量）尺度不確定度。
- **(4)** 以新 artifact 版本寫入，舊記錄保留。
- **(5)** 每個數值有 claim id。
- **(6)** 為 R2 轉錄 AMS/PAMELA p̄ 比值（Adriani et al. 2013 [V]），作為標示來源的非 AMS 記錄。
- **(7)** 對每個逐 rotation 序列，逐物種記錄已有與缺漏的 rotation，以及已公布的逐時段曝光（P1 步驟 4）。
- **(8)** 對每個重現目標，在最新版本旁轉錄論文所用的資料版本（2016 年 p̄/p、PRL 122 的 e⁺ 表、review 的質子表、S42 的輕子表），並為 R4 計數 1–21 GeV 內低於與高於 6 GeV 的 n_E。

**停止規則：** 表格無逐來源系統誤差時停止：記錄為 `unresolved_inputs`，不得自行拆分。

#### §H2 模型提供的共變異數

- **前置（已合併）：** H1
- **能力：** `repo`, `net-arxiv`, `net-literature` · **Wave：** 2 · **關鍵：** 是
- **備援：** 取不到 Heisig 2020 共變異數：H2 不含它們照常合併，R2 在需要它們的步驟成為 `unavailable`
- **同意：** D4（arXiv 附加檔）
- **驗收：** H2-1 至 H2-3

worktree `crflux-h2`。

**步驟：**

- **(1)** 依 P22，對每個資料集以 `build_covariance.py` 從系統誤差分解建 C：若 H2 的 hep-citations 確認 Derome 2019 使用逐來源相關長度，則每來源一個長度，否則用一個共同長度；Derome 2019 是 B/C 研究，所以把其預設套用到其他物種時，在每筆記錄中聲明為假設。
- **(2)** 時間序列依 P23 分出時間無關 nuisance 與時間相關 C_tdep(τ)。
- **(3)** 每個共變異數標 `model-supplied`。
- **(4)** 相關長度掃描清單作為模型替代。
- **(5)** 取得 Heisig 2020 附檔共變異數（同意事項：arXiv 下載），作為另一替代並標第三方來源（Q3）；R2 需要它，若無法取得，R2 標 `unavailable` 並附原因。

#### §M1 調變模型庫

- **前置（已合併）：** G1
- **能力：** `repo`, `net-literature` · **Wave：** 4 · **關鍵：** 是
- **備援：** 無（Kuhlen–Mertsch 為選用）
- **同意：** D3（若 `CV-G3` 已發布則另取 contracts minor）
- **驗收：** M1-1 至 M1-7

worktree `crflux-m1`。新增（new）腳本 `solar_modulation_models.py` 實作：force field（呼叫既有腳本，不重寫）、energy-dependent FF（Corti 2016 Eq. 7，T_L、T_H 固定）、Cholis 2016 電荷符號與剛度相依形式（Eq. 12）；Kuhlen–Mertsch 2019 為選用。每個模型有 derivation record、單位檢查、極限測試（電荷相依項 → 0 時退化為 force field）。日球層輸入（WSO tilt L/R、磁場）經 `bartels_rotation.py average` 對齊，延遲為參數。tool contract 輸入：同位素 Z、A、LIS 表、模型 id 與參數，以及其 `charge_sign`；每個模型宣告自己是否 `charge_dependent`；輸出 TOA 通量。最後一步：把 `propagation_fit.py` 從 force-field contract 切換到本 contract，呼叫介面不變，force-field 結果不變（`modulation_series_fit.py` 此時尚不存在，T1 從一開始就建在本 contract 上）。

#### §N1 共用 LIS 與 Voyager 錨點

- **前置（已合併）：** G1, G3, H1
- **能力：** `repo`, `net-data`, `compute` · **Wave：** 4 · **關鍵：** 是
- **備援：** 取不到 Voyager 資料：固定一個 LIS 約定並記錄（P16）；N1-2 因而以允許的失敗（§0.6）不通過，verifier 引用資料無法取得的證據，並回報
- **同意：** D4（Voyager 表）
- **驗收：** N1-1 至 N1-4

worktree `crflux-n1`。

**步驟：**

- **(1)** LIS 以 ln R 上的三次樣條（節點數為模型替代）或 provider 的傳播 LIS 兩種模式（provider 模式只在 Gate F 之後，並採用 F1C 宣告的雜訊處理）。
- **(2)** Voyager 1 日球層外 p、He 資料作為不調變資料集加入（由 N1 轉錄為標示來源的非 AMS 記錄，方式同 H1，需同意；來源：Cummings et al. 2016 的 Voyager 1 星際譜 [V]）。
- **(3)** 合成封閉測試：已知 LIS 與 φ 序列 → 擬合 → 偏差與 pull。
- **(4)** 報告 LIS 節點與 φ 的相關矩陣，驗證錨點打破 φ–LIS 簡併。

#### §N2 初級 provider 與硬化

- **前置（已合併）：** N1, H2, F1C
- **能力：** `repo`, `env-usine`, `compute`；`env-dragon2` 只用於 N2-6（選用） · **Wave：** 5 · **關鍵：** 是
- **備援：** 沒有 DRAGON2 或其為 partial，或其 `isotopic-lis` 因 verifier 以證據歸於 DRAGON2 的原因失敗：N2-6 為允許的失敗（§0.6）並回報；USINE 擬合繼續，N2 照常合併
- **同意：** D3（adapter minor）
- **驗收：** N2-1 至 N2-6

worktree `crflux-n2`。

**步驟：**

- **(0)** 先做 r3 已知問題 2 的檢查（附錄 A 第 4 項）：翻譯器把 `sources.abundances` 作為擬合參數 `abund_<X>` 傳遞並寫入執行紀錄，並拒絕未聲明的注入變數或無單位的氣體項；靜默丟棄即失敗。
- **(1)** USINE（與 DRAGON2）provider 宣告並輸出 p、He、C、O 初級通量（r3 P11 單位檢查）；DRAGON2 也加入 `isotopic-lis` 所需的逐同位素輸出（G1）。
- **(2)** 注入譜含斷點（`R_break_gv` 系列已有），斷點存在以 `break-scan` toy 校正（P24）。
- **(3)** 初級與次級聯合擬合（r3 P14 源豐度 `abund_<X>` 自由，各為有界的擬合參數；驗收 N2-4）。
- **(4)** 剛度尺度 nuisance `rigidity_scale` 跨物種完全相關；若 H1 把尺度不確定度留在 `unresolved_inputs`，N2 停止並回報（執行的 agent 絕不自行提供寬度）；E1 對 `energy_scale` 同樣處理。

#### §P1 p̄ 源項與傳播

- **前置（已合併）：** G3, H1
- **能力：** `repo`, `env-usine`, `net-arxiv`, `net-literature`, `compute`；其 DRAGON2 備援另需 `env-dragon2` · **Wave：** 3 · **關鍵：** 是
- **備援：** USINE V3.5 無反核模組：改用 DRAGON2（P2 與 R2 隨之另需 `env-dragon2`），否則 P1 `unavailable`，P2、R2 經傳遞跟隨；無能量基底：P1 照常合併，P2 走備援分支
- **同意：** D4（Setup 1 全文）
- **驗收：** P1-1 至 P1-7

worktree `crflux-p1`。

**步驟：**

- **(0，最先)** 在選定截面集之前，讀 Setup 1 全文以確認其 p̄ 截面集、擬合剛度範圍與參數個數（Q6）。
- **(1)** profile `cr-secondary-antiprotons` 加入已發表截面集（至少兩組 [V]），TOY 保留作測試。
- **(2)** provider 支援 p̄ LIS：USINE 的反核模組（[I] 需確認 V3.5 能力；不行則改 DRAGON2 或標 `unavailable`；後者也使 R2 成為 `unavailable`，因為 Setup 1 需要兩區 p̄ 預測）；三級與能損依 P21。
- **(3)** 截面集為模型替代，參數不確定度為 nuisance（hep-theory 處方）。
- **(4)** p̄/p 是分子、分母各自調變後的微分通量之 bin 積分的比值，兩者都在 fit 端以各自的 `charge_sign` 調變（P17、P18）：provider 端調變只允許 force field 且每點一個勢，無法給出兩個符號。若資料集的時段跨越多個極性時期（2016 年 p̄/p 涵蓋 2011-05 至 2015-05，跨越反轉），每一項都是逐時段調變預測的曝光加權平均，權重取自 H1 的紀錄；未公布權重時，該時段視為單一時期擬合，預測標為近似。
- **(5)** `decomposable` 是每個 provider 宣告只有一個的旗標，所以能量基底來自第二個 USINE 宣告 `usine-pbar-basis`（同一 entrypoint，`decomposable: true`，觀測量只有 p̄ 基底，成分依源能量 bin 與暈分布區分），既有的 `usine` 宣告不變；負責者 P1。若 USINE 做不到，P2 改走其備援分支。

#### §P2 p̄/p 擬合與 DM 搜尋

- **前置（已合併）：** P1, H2, N2, F1C, M1
- **能力：** `repo`, `env-usine`, `compute`；P1 改用 DRAGON2 時另需 `env-dragon2`（`conditional_requires`） · **Wave：** 6 · **關鍵：** 是
- **備援：** P1 無能量基底：走直接執行的備援分支；推導出的預算超過 5000 次（P2 與 R2 合計）為升級（`budget`）：除非提前回覆設定其上限（§0.6，同時把 R2 退回 `pending`），否則 P2 為 `blocked`
- **同意：** D7（基準測試後的最終執行上限）
- **驗收：** P2-1 至 P2-6

worktree `crflux-p2`。

**步驟：**

- **(1)** 傳播參數來自 B/C 聯合擬合（同一 likelihood 聯合，或以 C2 後驗的完整共變異數作先驗；不得只取 δ 的高斯）。餵給 p̄ 源項的 p、He LIS 是 N2 對 p、He 資料擬合出的那一組（同一擬合或帶其共變異數），絕不用 provider 預設。
- **(2)** DM 模板（hep-theory 提供的注入譜與暈分布，作模型族）。
- **(3)** 振幅 ≥ 0 邊界與質量掃描以 toy 校正，報局部與全域顯著性。
- **(4)** 結果在 P25 的四個軸上重算（H2 共變異數模型、P1 截面集、傳播族、調變模型），存活依 P25。成本：DM 的 p̄ 通量對 ⟨σv⟩ 線性，但其傳播後的譜依傳播參數而定，而 P2 與 Setup 1 都擬合這些參數，所以每個傳播點都必須重新傳播。策略：在每個傳播點，宣告 `usine-pbar-basis` 回傳一組固定能量基底的 p̄ 注入成分（P1 步驟 5；沒有時走下述備援分支），每個暈分布一組；任何質量的 DM 譜都是它們的線性組合，所以該點的質量掃描不需額外執行。全域顯著性的 background-only toy 以背景與基底的 emulator 執行並檢查有效域；此 emulator 由 P2 先行訓練（hep-ml；附 `training_domain` 的 `ml-artifact`；宣告為 provider `emulator-pbar`；既有 emulator 只服務 B/C）（r3 E2 的工具，`check_surrogate_domain.py`），絕不用域外點。備援分支（P1 無基底時）：每個 DM 質量在每個傳播點都需要各自的執行，emulator 以這些直接執行訓練，預算計入它們。兩個分支的預算：P2 的第一個 commit 量測每個傳播點的執行次數（r3 A4 式基準），據此推導 P2 與 R2 的執行預算；5000 次 provider 執行是暫定上限，最終上限只由維護者核准（由 P2-5 測試）。擬合失敗的 toy 視為超過觀測統計量（保守），並另報排除失敗 toy 的結果。迴圈上限：每質量點最多 5 次重啟；toy 失敗 > 2% 停止（失敗的 toy 依上述方式計入）。

#### §E1 e⁺ 現象學擬合

- **前置（已合併）：** G3, H1, H2
- **能力：** `repo`, `compute` · **Wave：** 3 · **關鍵：** 否
- **備援：** 無
- **同意：** D3 以外不需要
- **驗收：** E1-1 至 E1-3

worktree `crflux-e1`。

**步驟：**

- **(1)** 新 profile `cr-positron-phenomenology`：AMS 參數化 Φ(E) = (E²/Ê²) [C_d (Ê/E₁)^γd + C_s (Ê/E₂)^γs exp(−Ê/E_s)]，Ê = E + φ，E₁ = 7.0 GeV，E₂ = 60.0 GeV，在 0.5–1000 GeV 以六個自由參數擬合（AMS profile C97 [C]）。此處的 φ（`ehat_shift_gev`）屬於參數化本身：模型本來就是 top-of-atmosphere，經 `covariance_fit.py` 擬合，絕不經 fit 端調變（P17）。
- **(2)** 閉式模型函數，在能量軸上經 `covariance_fit.py fit --allow-plugin` 擬合，不經 `cr-provider/1`（core/provider 的 `check_modulation` 會拒絕沒有調變區塊的 provider 所給的 top-of-atmosphere 預測，而此處的 φ 不是調變參數）。
- **(3)** 以 `inv_E_s_per_gev` 擬合，處理 1/E_s = 0 邊界。cutoff 顯著性以兩種方式報告：先用 AMS 自己的方法（Δχ² 等高線映射，C97），R3 比較的是這個；再以邊界上的 toy 校正（P24）作為附加結果。檢定源項本身（C_s = 0）是 Davies 問題。
- **(4)** 擬合前先在起點執行 comparison gate（`contracts/comparison/gate.py`，r3 R5）；能量尺度 nuisance；電荷混淆（charge-confusion-analysis skill）只在資料記錄未含時才作 nuisance。

#### §E2 輕子 provider 與額外源（選用）

- **前置（已合併）：** E1, F1C
- **能力：** `repo`, `env-dragon2`, `compute` · **Wave：** 4 · **關鍵：** 否（選用 WP）
- **備援：** 選用：沒有 DRAGON2 輕子傳播時為 `unavailable`（D11）
- **同意：** D3（adapter minor）
- **驗收：** E2-1、E2-2

worktree `crflux-e2`；需 Q5。

**步驟：**

- **(1)** DRAGON2 輕子傳播（含 P20 能損）或標 `unavailable`。
- **(2)** 次級 e⁺ 源項由 p、He 通量與截面計算。
- **(3)** 額外源模板：pulsar（注入指數、cutoff、距離與年齡）、DM，作模型族。
- **(4)** e⁺ 與 e⁻ 同時擬合，電荷相依調變（M1）。

#### §T1 時間序列擬合工具

- **前置（已合併）：** G1, M1, H2, N1
- **能力：** `repo`, `compute` · **Wave：** 5 · **關鍵：** 否
- **備援：** 無（provider 模式已實作，Gate F 前一律拒絕（T1-6），但不在此執行）
- **同意：** D3 以外不需要
- **驗收：** T1-1 至 T1-6

worktree `crflux-t1`。新增（new）`modulation_series_fit.py`：輸入多物種、多時段 dataset-record（同一時段格點：rotation 的聯集，缺漏的 rotation 以逐物種遮罩處理；H1 逐物種記錄缺漏的 rotation），一個 LIS 來源（N1 樣條；provider 只在 Gate F 開啟後），一個 M1 調變模型；依 §1 外層 LIS、內層逐時段剖面化；時間無關系統誤差為顯式 nuisance（P23）；τ 掃描為模型替代。輸出：逐時段參數序列、其全共變異數、殘差的自相關診斷。合成封閉測試：≥ 100 時段。效能：外層每次迭代 provider 呼叫數與時段數無關（以計數測試）。迴圈上限：外層最多 50 次迭代，每次迭代最多 20 輪區塊座標掃描；達任一上限即停止，以 `not-converged` 記錄並回報。

#### §T2 電荷符號與極性反轉

- **前置（已合併）：** T1, M1
- **能力：** `repo`, `compute` · **Wave：** 6 · **關鍵：** 否
- **備援：** 無
- **同意：** D3 以外不需要
- **驗收：** T2-1 至 T2-5

worktree `crflux-t2`。

**步驟：**

- **(1)** p 與 p̄、e⁺ 與 e⁻ 同時段、同軸、同曝光處理（AMS profile「Charge-sign-dependent modulation」）。
- **(2)** 每個電荷符號的逐時段調變參數（來自 T1），電荷符號相依項由各時段所屬的極性時期決定，絕不讓整個時期共用一組參數（`cosmic-ray-propagation.md`：每時段一個 φ）。三個族：「含過渡段的分段模型」（時期 A、反轉區間、時期 B：作為參考，依外掛規則）、「邏輯函數參數過渡」與「兩個時期、無過渡段」。時期邊界與切換日期附來源，在擬合前提交（R9）。Δχ² = χ²(參考) − χ²(替代)，依序以在每個族下產生的 toy 校正（P24：非巢狀的族）；兩個替代族也彼此比較，作為 P24 中巢狀的 Chernoff 一對。
- **(2b)** C90 比值擬合，為獨立的函數。R4 目標依 C90 [C]：R_e = Φ(e⁺)/Φ(e⁻) 在低於 6 GeV、C 較大的 bin 中逐能量以四個自由參數（R0、C、t_1/2、Δt）擬合；Δ_80 = 4.39 使 Δt 為 10%–90% 時間；共用 Δt 由這些 bin 得出；6 至 21 GeV 的 bin 中，Δt 固定為共用值，t_1/2 依 t_1/2(E) − t_rev = τ_C90 (E/GeV)^ρ（C90 的做法，Eq. 18）；t_rev = 2013 年 7 月 1 日是聲明的選擇。
- **(3)** 遲滯以同一 T1 輸出診斷，不另建擬合。

#### §R 重現目標與容許誤差（Q6 已答）

每條 R 軌道是獨立的 WP（worktree `crflux-r<n>`），驗收 R-1 至 R-4；其第一個 commit 把對應的容許誤差列原樣抄入其 `VALIDATION.md` 段落。

| WP | 前置（已合併） | 能力 | Wave | 關鍵 | 備援 |
|---|---|---|---|---|---|
| R1 | H1, F1C | `repo` | 3 | 否 | 附歸因的部分重現（不計入 V1） |
| R2 | P2 | `repo`, `env-usine`, `compute`；P1 改用 DRAGON2 時另需 `env-dragon2` | 7 | 是 | `unavailable` 或附歸因的部分重現 |
| R3 | E1, F1C | `repo`, `compute` | 4 | 否 | 附歸因的部分重現 |
| R4 | T2, F1C | `repo` | 7 | 否 | 附歸因的部分重現 |

| 軌道 | 目標 | 比較量 |
|---|---|---|
| R1 核 | review 對質子通量 45 GV–1.8 TV 的平滑斷點擬合：γ = −2.853 (+0.002/−0.003)(fit) ± 0.003(sys) ± 0.007(sol)、Δγ = 0.22 (+0.03/−0.02)(fit)、s = 0.09 (+0.03/−0.02)(fit)、R0 = 331 (+51/−37)(fit) (+111/−96)(sys) ± 2(sol) GV、χ²/dof = 25/26，誤差依 C79 分為 (fit)/(sys)/(sol)（AMS profile C78 [C]） | γ、Δγ、s、R0 |
| R2 p̄ | Heisig、Korsmeier、Winkler 2020（Phys. Rev. Research 2, 043017；arXiv:2005.04237）**Setup 1**（2026-11-13 讀取 Table 2、Table 4）：半解析兩區擴散模型，L 固定 4 kpc，K0、δ、η、V_a 與 V_c 自由（V_c 最佳值為 0；無 DM 時 7 個參數，Table 2），調變用 Cholis et al. 2016（φ0、φ1）；資料為 AMS-02 B/C（2016，63 bins）、AMS-02 p̄ 通量（2016，57 bins）、AMS/PAMELA p̄ 比值（17 bins）；DM χχ → b̄b，掃描 10–10⁴ GeV；分別使用與不使用論文的 AMS-02 共變異數（附檔）。已發表值，含相關誤差：無 DM χ²_tot 137.6、有 DM 137.3，Δχ² = 0.3，m_DM = 88 GeV，局部 0.5σ，無全域值。不含相關誤差：81.7 與 78.2，Δχ² = 3.5，m_DM = 76 GeV，局部 1.9σ，全域 0.8σ。Setup 2 需要 GALPROP（`unavailable`，r3 D2），不作為目標 | 逐資料集與總 χ²、Δχ²、相關誤差的效應、顯著性 |
| R3 e⁺ | PRL 122, 041102 與 review（C97 [C]）：C_d = (6.51 ± 0.14) × 10⁻²，γ_d = −4.07 ± 0.06，C_s = (6.80 ± 0.15) × 10⁻⁵，γ_s = −2.58 ± 0.05，φ = 1.10 ± 0.03 GeV，1/E_s = 1.23 ± 0.34 TeV⁻¹；1/E_s = 0 位於 4.07σ；χ²/dof = 50/68 | 六個參數、以 AMS 方法得到的顯著性 |
| R4 時間 | e⁺/e⁻ 過渡 Δt = 830 ± 30 天，與能量無關；t_1/2(E) − t_rev = τ_C90 (E/GeV)^ρ，ρ = −0.33 ± 0.04 (stat) (+0.08/−0.15)(syst)，τ_C90 = 580 ± 19 (stat) ± 136 (syst) 天（C90 [C]）；資料：以能量分 bin 的 79 個 rotation 輕子通量（S42；C39、C89），不是 2025 年的剛度表；全表 49 × 79 = 3871 個比值，擬合使用 1–21 GeV 內的 n_E 個 bin（n_E 由 H1 計數，並在 6 GeV 處分開） | Δt、ρ、τ_C90 |

重現使用原論文所用的資料版本（例如 R2 用 2016 年 p̄/p、R3 用至 2017 年 11 月的資料），絕不用較新版本，並使用原論文的函數形式與擬合範圍。每個重現擬合都必須在 Gate F 的規則下收斂。某軌道每一列都達標才算通過。重現依循原論文自身的建模選擇，即使與本計畫規則不同（例如 R2 Setup 1 的 p、He 輸入並非來自 N2 擬合），並逐一列出偏離（R-4）。

各目標說明：**R1** 以 review 自己的形式 Φ = C (R/45 GV)^γ [1 + (R/R0)^(Δγ/s)]^s 擬合 review 的質子表（不是 PRL 114）。外掛 `core/stats/broken_power_law.py` 的平滑形式指數是 1/s 而非 Δγ/s，指數取正，並以帶 1/2 因子的斷點值歸一，所以它的 s 等於 s_review / Δγ（0.09 / 0.22 ≈ 0.41），不是 review 的 s。直接擬合 review 的形式，或換算並記錄對應。**R2** 以 P2 的 Setup 1 設定執行（L = 4 kpc 固定、V_c = 0、η 自由、M1 的 Cholis 2016 調變）。**R3** 以 E1 的 profile 擬合 PRL 122 的表（資料至 2017 年 11 月 12 日，C24）。**R4** 用 T2 的逐能量邏輯函數擬合（步驟 2b），依 C90 的做法，資料為 S42 49 × 79 表中 1–21 GeV 內的 n_E 個能量 bin（全表共 3871 個比值，C90）：低於 6 GeV 四個自由參數，高於 6 GeV Δt 固定、t_1/2 由 Eq. 18 給出。

**容許誤差（2026-11-13 應維護者要求訂定）。** 各 R WP 的第一個 commit 把本表對應列原樣複製到 `VALIDATION.md`（R9）；只可收緊，不可放寬。σ 指被比較量的已發表不確定度；誤差不對稱時取偏離方向那一側。任何軌道的部分重現都要記錄每個歸因原因的量化貢獻；它不算通過本表，不計入完成定義第 4 項，也不計入 V1。R1、R3、R4 是用 AMS 自己的函數重擬 AMS 自己的表，大偏差只可能來自誤差模型或轉錄，所以窗口窄。R2 跨傳播程式，所以窗口較寬，且部分是定性判準。

| 軌道 | 比較量 | 通過窗口 | 理由 |
|---|---|---|---|
| R1 | γ、Δγ、s、R0（C78；已發表值見 R1 目標列） | 中心值在 0.3 σ(fit) 內；擬合誤差為已發表 (fit) 誤差的 0.8–1.25 倍 | 同表、同函數；(fit) 誤差 = 統計 + 不相關系統（C79），H1 須分離出不相關部分 |
| R1 | χ² | 25（26 dof），±2 內 | 同資料、同誤差模型 |
| R1 | H1 無法分離不相關系統誤差時的退路 | 中心值在 0.5 σ(fit) 內，並記錄所採用的拆分；算部分重現（不計入 V1） | 此時誤差模型是假設的，不是重現的 |
| R2 | 無 DM 的 χ²_tot，含相關誤差／不含 | 137.6／81.7，各在 ±max(3, 3%) 內，即 ±4.1／±3.0；各資料集 χ²（B/C、p̄、AMS/PAMELA）在 Table 2 值的 ±max(2, 5%) 內 | 兩區模型實作不同（USINE），截面輸入亦不同 |
| R2 | DM 帶來的 Δχ²，含相關誤差／不含 | 0.3／3.5，各 ±1.0 內 | Δχ² 抵消大部分程式間的共模差異 |
| R2 | 相關誤差的效應：Δχ²(不含) − Δχ²(含) | 3.2，±1.0 內 | 這是論文的主要結論 |
| R2 | 結論 | 含相關誤差時局部顯著性低於 2σ（論文 0.5σ）；不含時局部低於 2.5σ（論文 1.9σ）、全域低於 1σ（論文 0.8σ），全域值以掃描的 background-only toy 求得；不含相關誤差時最佳 m_DM 在 50–115 GeV（論文 76）。含相關誤差時不設質量窗：Δχ² = 0.3 無法定出質量 | 論文結論才是可重現的內容 |
| R2 | Table 4 傳播參數（含相關誤差、無 DM：K0 39.8 kpc²/Gyr、δ 0.464、η −0.86、V_a 45.1 km/s、φ0 0.72 GV、φ1 0.75 GV） | 只作歸因，不設通過窗（表中無誤差） | 與擬合並列報告，每個差異都歸因 |
| R3 | C_d、γ_d、C_s、γ_s、φ、1/E_s（C97） | 各在 R3 目標列數值的 0.2 σ 內 | 同表、同函數、同範圍（0.5–1000 GeV） |
| R3 | χ² | 50（68 dof），±2 內 | 同誤差模型（AMS 所述處理，H1） |
| R3 | 以 AMS 等高線法得到的 1/E_s = 0 顯著性 | 4.07σ，±0.15σ 內 | 同方法；toy 校正的顯著性作為新結果報告，不設窗 |
| R4 | 對所有能量共用的 Δt（C90） | 830 天 ±15 天（0.5σ）；其誤差為 30 天的 0.7–1.4 倍 | 同比值資料與函數；時間相關的相關性未公開（P23），誤差倍數放寬 |
| R4 | t_1/2(E) − t_rev 的 ρ、τ | 在 R4 目標列 C90 值的 1 σ(stat) 內：ρ = −0.33 ± 0.04、τ_C90 = 580 ± 19 天 | 表中只能重現統計部分 |
| R4 | 1–21 GeV 內 n_E 個 bin 的逐能量擬合（6 GeV 以下四個自由參數；以上 Δt 固定、t_1/2 依 Eq. 18，同 C90） | χ² 落在其中央 95% 區間外的 bin 數不超過 Bin(n_E, 0.05) 的 99% 分位數（例如 n_E = 20 時為 4；H1 計得 n_E 後以 `scipy.stats.binom.ppf(0.99, n_E, 0.05)` 計算），且總 χ² 在其中央 99% 區間內 | 論文報告 χ²/dof 約為 1；「95% 的 bin」規則在 n_E = 20 時會讓正確擬合約 26% 的機率失敗 |
| r3 F1（F1C） | BIG、SLIM、QUAINT-Vc0 的 δ、K10 | CRPROP-F1 的 D9 窗，不變，另加收斂 | r3 已凍結 |

#### §V1 Capability map 與路由

- **前置（已合併）：** —；終止：R1、R2、R3、R4、F1Cb
- **能力：** `repo` · **Wave：** 8 · **關鍵：** 否
- **備援：** 沒有任何 R 軌道以通過狀態合併，或 F1C-7 未達成（F1Cb 未合併）：V1 `skipped`，於 CP1 回報，不等待回覆
- **同意：** D12（條件式）
- **驗收：** V1-1

**步驟：**

- **(1)** 把每條通過軌道的 `VALIDATION.md` 段落與歸因表放進 campaign 報告，供 CP1 使用。
- **(2)** 只有在至少一條 R 軌道通過（已合併，且其 verifier 報告中 R-1 至 R-4 皆通過）且 F1C-7 達成時（否則 V1 為 `skipped`），依 D12 在 `docs/capability-map.json` 為每條通過的軌道各加一列（owner hep-statistics），各自獨立成列，CP1 前不進 v1；r3 的 `propagation-global-fits` 列不變（Q9）。item id 衝突時停止。
- **(3)** 為每個新列加入英文與繁體中文的 routing 案例，再執行 `tests/routing/make_cases.py` 與 `tools/capability_map.py --write`。
- **(4)** 執行 V1-1 的檢查。

V1 不做：`SKILL.md` 描述、v1 旗標與任何付費 live routing 執行（皆在 CP1）。

## Deliverables

- **D-PLAN**：`docs/dev/cr-flux-fits/cr-flux-fits-plan.zh.md`（原文）與 `.md`（英文），各通過 `lint_task.py`；由 P0 commit。
- **F1C**：診斷紀錄、USINE 輸出變更（選項或附雜湊的 patch）或回應曲面判定、`propagation_fit.py` 的 `optimizer.coordinates: "whitened"` 與測試、BIG、SLIM、QUAINT-Vc0 的重擬紀錄、`VALIDATION.md` 的 CRFLUX-F1C 段落。
- **G1**：`propagation_fit.py` fit 端調變路徑與測試；**G2**：更新後的 `cosmic-ray-propagation.md`、r3 Version history r4 列；**G3**：schema 欄位與 fixtures；條件式要求規則（僅限新欄位）；comparison gate 對軸不一致的拒絕；core/provider 的時段語法與 `isotopic-lis` 檢查；USINE 的 `isotopic-lis` 實作；閉式比值修正；`CV-G3` 與 `CORE_VERSION` minor。
- **H1**：新版 AMS dataset-record 與 claim；**H2**：共變異數產生設定與記錄。
- **M1**：`solar_modulation_models.py`、tool contract、derivation records、測試。
- **N1、N2**：LIS 模式、Voyager 資料記錄、初級 provider 輸出、斷點 toy 校正記錄。
- **P1、P2**：p̄ 截面集、p̄ provider 輸出、DM 搜尋範例與族表。
- **E1、E2**：`cr-positron-phenomenology` profile、輕子 provider（選用）。
- **T1、T2**：`modulation_series_fit.py`、合成範例 `examples/modulation-series-fit/`、`time-series-inference.md` 新段落。
- **R1–R4**：`VALIDATION.md` 段落與歸因表；**V1**：capability map、路由案例。
- **P0**：§0.3 的 campaign 檔案與 `VALIDATION.md` 的 `CRFLUX-ACCEPTANCE` 段落；**ENV**：`capabilities.json`、執行紀錄與環境 manifest；**RC**：`campaign-report.md` 與 `pr-draft.md`。
- 每個 WP：`VALIDATION.md` 段落、CHANGELOG Unreleased 條目、§0.8 格式回報。

## Acceptance Criteria

#### 工作流（WF）與 ENV

- [ ] WF-1 P0 新增（new）的 `docs/dev/cr-flux-fits/workflow.json` 通過 `workflow_check.py dag`：每個前置與能力都有定義，DAG 無環，且沒有前置的 wave 晚於其依賴者（檢查器的規則；本計畫中每個前置的 wave 都嚴格較早）。
- [ ] WF-2 P0 之後 `acceptance.json` 的 sha256 記錄在 `VALIDATION.md` 的 `CRFLUX-ACCEPTANCE`；到 RC 為止沒有條目被修改或刪除，只新增條目（`workflow_check.py acceptance`）。
- [ ] WF-3 每個 `merged` 的 WP 都有 verifier 的 PASS 報告，且 verifier 不是寫該 WP 的 agent；D14 所列的每個已合併 WP 另有其他 agent 的物理審查員 PASS 報告。
- [ ] WF-4 每次合併到整合分支後靜態檢查都通過；失敗的合併已還原。
- [ ] WF-5 `docs/dev/cr-flux-fits/` 的 campaign 檔案只由 orchestrator 修改（每個 WP 分支上的 `workflow_check.py diff`）。
- [ ] WF-6 沒有迴圈超過 §0.7 的上限；每個達到上限的 WP 都在升級佇列中。
- [ ] WF-7 從 CP0 到 RC，沒有人被問到決策紀錄以外的問題；沒有 push、`main` 未被修改、沒有開 pull request。
- [ ] WF-8 在合成測試 campaign 上的續行測試，每種狀態一次，每次以在測試整合副本上啟動新的 orchestrator 子 agent 模擬，而非由人結束 session：在某 WP 為 `dispatched`（有與沒有完成標記）、`waiting-jobs` 或 `verifying` 時結束 session，以及在 `git merge` 與狀態 commit 之間結束；每次依 §0.10 續行後該 WP 都恰好被合併一次，派工、重做與續做的計數都保留。
- [ ] WF-9 沒有 WP 在缺少能力時被派工；每個 `skipped` 或 `unavailable` 的 WP 都採用了派工表的備援，且列在報告中。
- [ ] WF-10 RC 把最新 `main` 合併進整合分支後，`run_all_checks.py` 與 `check_relocation.py` 通過，或每個失敗都證明在 `main` 上同樣發生；campaign 報告與 pull request 草稿存在。
- [ ] WF-14 Gate F 守住：ENV、F1C 與 F1Cb 以外的 WP，凡其 campaign 依核准條件第 8 項的定義執行擬合的已核准請求（模式 A 則為續行紀錄中卡片步驟屬擬合的每個 campaign），其在 `approvals.md`（模式 A 則在續行紀錄）中的執行 worktree commit 都以 F1C 的合併 commit 為祖先。
- [ ] WF-15 RC 時每個 WP 都已終止：沒有 WP 停在 `pending`、`waiting-capability`、`dispatched`、`waiting-jobs` 或 `verifying`，且每個 `skipped` 或 `unavailable` 的 WP 都寫明它從哪個前置或能力傳遞而來，或所採用的備援（judgment 條目：複製的檢查器沒有狀態檢查）。
- [ ] ENV-1 `capabilities.json` 列出 §0.4 的每項能力，並附顯示其狀態的指令與輸出。
- [ ] ENV-2 USINE 在 D2 叢集上由 D5 的來源建置（V3.5 commit fb53006d），DRAGON2 由 D6 建置（cd588707）或記錄其建置失敗且 `env-dragon2` 為 `absent`（這不妨礙 ENV 合併）；`tools/crflux_job.py` 在 §0.4 步驟 3 的建置後試跑中從凍結的 bundle 執行已安裝的 USINE；各有 `computational-run` 紀錄與環境 manifest，且此環境以 env-slurm 註冊於 `VALIDATION.md` 與 `adapters/cr-propagation/adapter.json`。
- [ ] ENV-3 `tests.adapters.test_cr_propagation` 的 live 測試（`HEP_USINE_LIVE_TEST=1`、`HEP_DRAGON2_LIVE_TEST=1`）在叢集上以其自身的容許誤差通過，或與 env-E2 fixture 的每個差異都記錄其大小並升級，沒有放寬任何容許誤差。
- [ ] WF-11 沒有外部程式執行、toy 批次或建置在 login 節點上執行：每筆執行紀錄都記下節點，模式 B 另記 Slurm job id；每個 campaign 都從記錄了 commit 的執行 worktree 執行。
- [ ] WF-12 每個完成的 campaign 都完整合併（每個 chunk 恰好一次），每個以其他方式結束的 campaign（嘗試上限、期限、執行遺失、被拒、提交被拒絕、未確認）都列在報告中且輸出未合併，每種 campaign 一次的子集與單行程執行比對通過，且 §0.7 的同時執行上限都守住（依 campaign 狀態紀錄）。
- [ ] WF-13 每次 `submit --submit` 之前，該請求（digest、設定雜湊、種類、chunk）都在 `approvals.md` 中有一個 APPROVE，抄自 orchestrator 所派、既非該 WP 的 worker、其 verifier，也非 orchestrator 的核准者在派工紀錄之後寫成、並帶有 `status.json` 中派工時記錄之 agent id 的判定檔，且逐項檢查了政策；模式 B 只在 D15 的例外記入 `decisions.md` 時執行；模式 A 中沒有 agent 呼叫 `sbatch` 或 `salloc`。

#### 所有 WP（ALL）

- [ ] ALL-1 WP 的 `VALIDATION.md` 段落在環境欄記錄：worktree（`git rev-parse --show-toplevel`）、分支（`git branch --show-current`）、開始時乾淨的 `git status`、每個前置的合併 commit 為 HEAD 的祖先（`git merge-base --is-ancestor`）、D9 的基底例外，以及在新基底上重新核對的本文件所引行號。
- [ ] ALL-2 WP 凍結的驗收條目未被修改，也沒有放寬任何容許誤差（`workflow_check.py acceptance`）。
- [ ] ALL-3 `tools/run_all_checks.py` 與 `tools/check_relocation.py` 在 WP 分支上通過，或每個失敗都證明在整合基底上同樣失敗。
- [ ] ALL-4 `tools/check_naming.py` 通過，`tools/naming_known_gaps.json` 未增加（`workflow_check.py gaps`）；新參數名稱符合正準名稱表。
- [ ] ALL-5 `tools/check_layering.py` 通過；卡片與 §0.5 以外的檔案都未修改（`workflow_check.py diff`）。
- [ ] ALL-6 沒有 commit 執行輸出、家目錄路徑、主機或使用者名稱、超過 2 MiB 的檔案，或 WP 合計新增超過 2 MiB。
- [ ] ALL-7 最後的報告依 §0.8 格式。

#### F1C

- [ ] F1C-1 診斷紀錄在 200 次執行內，為每個族指出原因 A、B、C 或「皆非」，並附數值（散佈的白雜訊與平滑部分、梯度比較）。
- [ ] F1C-2 步驟 2 之後，在全部 20 點上四捨五入到 6 位都重現舊表，並量測新的 σ_noise、報告其與 K1 值之比（下降 100 倍是預期，不是通過條件；收斂由 F1C-4 判定）；或記錄步驟 2 不可行並附其兩份紀錄（選項搜尋與失敗的 patch 嘗試）。
- [ ] F1C-3 白化判定在步驟 3 的合成二次式加三次項與雜訊上的測試通過（沿軸判定失敗、白化判定通過），且未使用此選項的既有擬合數字不變。
- [ ] F1C-4 BIG、SLIM、QUAINT-Vc0 在宣告的規則下收斂，δ 與 K10 在不變的 D9 窗內（F1-1 達成）。
- [ ] F1C-5 r3 `acceptance.json` 中凍結的項目無一放寬（`workflow_check.py acceptance` 通過，凍結 sha256 相同）。
- [ ] F1C-6 遵守 2600 次執行上限、每族 753 次上限與步驟 4 的 3 輪上限；強制失敗測試會走到 BLOCKED 回報。
- [ ] F1C-7 F1C 與 H1 合併後，步驟 6（F1Cb 列）在 60 次執行內記錄改用 AMS-02 C/N/O 歸一化後 -2 ln L 與 δ_below 的變化。Gate F 只依 F1C-1 至 F1C-6 開啟（F1C 列）；F1C-7 須在 V1 之前達成（V1 前置與 V1-1）。

#### G

- [ ] G1-1 fit 端與 provider 端調變在 USINE 同一點的所有 bin 相對差 ≤ 1e-3（與 K2 conformance 容許相同）。
- [ ] G1-2 fit 端調變啟用時回傳的 top-of-atmosphere 預測以 `double-modulation` 被拒，且宣告了調變區塊的 USINE 仍以未調變方式服務 fit 端調變（正向測試）。
- [ ] G1-3 比值資料集絕不直接被調變（負向測試）。
- [ ] G2-1 「Tool coverage」每句與 `adapter.json` 狀態一致（測試讀 adapter.json 比對關鍵字）。
- [ ] G2-2 r3 兩語版的正文都含附錄 A 的修訂並加上 r4 列，兩者同步修改。
- [ ] G3-1 既有 fixtures 與 examples 驗證結果不變。
- [ ] G3-2 軸不一致（能量對剛度）被 gate 拒絕。
- [ ] G3-3 分率預測等於同一 provider 的 bin 積分通量所算的 ∫e⁺ / (∫e⁺ + ∫e⁻)，誤差在 1e-12 內（合成正向 fixture）；以代表能量處的通量、或以逐點分率的 bin 平均所組成的分率被拒（負向 fixture）。bin 平均通量所得的分率與 bin 積分相同，所以它不是負向案例。
- [ ] G3-4 使用了新欄位的宣告必須給 `bin_semantics`，不一致即拒絕（負向 fixture）；沒有新欄位的宣告照舊通過驗證（舊式正向 fixture）。
- [ ] G3-5 `want: ["isotopic-lis"]` 回傳的 USINE 逐同位素 LIS 等於其 `isotope_tables` 輸出；不支援的 provider（N2 之前的 DRAGON2）以 `unsupported-want` 拒絕；時段語法接受 0.66.1 中所有使用中的標籤（`2011_2016` 與改名後的測試標籤；正向 fixture），並在 provider 路徑、fit 端路徑與樣條路徑上拒絕 `2013_pos`、`2013pos`、`2013_plus`（負向 fixture）。
- [ ] G3-6 閉式 provider 的比值與其 bin 積分通量之比在 1e-12 內相等（附錄 A 第 5 項關閉）。

#### H

- [ ] H1-1 每個轉錄值有 claim id 與來源 URL、存取日期。
- [ ] H1-2 每物種的最新結果檢查記錄（被取代的版本列出）。
- [ ] H1-3 逐來源系統誤差、時間相關／無關分類，以及剛度或能量尺度不確定度已填，或列於 `unresolved_inputs`。
- [ ] H1-4 隨機抽 10% 數值由第二個 agent 獨立對表，零差異。
- [ ] H1-5 PAMELA 記錄與每個物種的 rotation 清單都存在，各有 claim id 與來源標示。
- [ ] H1-6 每個重現目標自己的資料版本都已轉錄並附 claim id，R4 的 n_E 在 6 GeV 兩側都有記錄。
- [ ] H2-1 每個共變異數通過 `core/stats/validate_covariance.py`（對稱、半正定、無秩或條件數警告），並通過 Cholesky 分解（正定，C⁻¹ 所需），使用驗證器的預設容許值，絕不在其輸入中放寬。
- [ ] H2-2 共變異數集合在任何擬合前提交（R9），至少包含：名目長度、所有長度乘以 0.5 與乘以 2，以及存在時的第三方共變異數；掃描對象是長度的這個共同縮放因子。
- [ ] H2-3 時間無關系統誤差以 nuisance 出現，不在 C 中（測試讀取成分標籤，確認組成的 C 不含時間無關成分）。

#### M、N、P、E、T（建議預設）

- [ ] M1-1 每個模型的 force-field 極限與既有腳本相對差 ≤ 1e-6。
- [ ] M1-2 Corti 2016、Cholis 2016 的公式以 derivation record 對原文方程式編號核對。
- [ ] M1-3 單位與因次檢查記錄。
- [ ] M1-4 tool contract 通過 `contracts/tool_contract.py`。
- [ ] M1-5 切換後，既有 `propagation_fit.py` 的 force-field 結果不變（回歸測試），且以 Cholis 2016 模型的擬合可端到端執行。
- [ ] M1-6 與 `charge_dependent` 模型一起使用、但任一項缺少 `charge_sign` 的資料集被拒（負向 fixture）。
- [ ] M1-7 每個 M1 參數名稱都通過命名閘門（`tools/check_naming.py`，N13），包括電荷符號項。
- [ ] N1-1 合成封閉，LIS 節點自由且 Voyager 錨點在擬合中，n ≥ 1000 toy：參數平均偏差 ≤ 0.1σ，逐參數平均 pull 與 N(0, 1/n) 一致、pull 寬度與 1 一致（各以 Kolmogorov–Smirnov p > 0.01）；逐參數 0.1σ 的規則在 n = 1000 時單一參數失敗機率為 0.0016，所以有 50–200 個參數的無偏擬合有 7–27% 的機率失敗。
- [ ] N1-2 φ 與任一 LIS 節點的最大 |相關係數|：有 Voyager 錨點時（由 N1-1 的 toy）低於 0.9，且比無錨點時（由第二組 n ≥ 1000、不含錨點擬合的 toy）至少低 0.1，兩者都報告其 toy 分散；門檻在擬合前提交。
- [ ] N1-3 節點數替代至少兩個，族表列出。
- [ ] N1-4 Voyager 記錄附 claim id、來源標示與存取日期（同 H1-1），並由第二個獨立 agent 隨機抽 10% 數值對照來源，零差異（同 H1-4）。
- [ ] N2-1 初級通量 provider 輸出通過 PRV-1、PRV-2（r3）。
- [ ] N2-2 斷點存在檢定以 toy 校正（n ≥ 1000），不用 Wilks。
- [ ] N2-3 剛度尺度 nuisance `rigidity_scale` 跨物種共用（測試檢查同一參數），並帶 H1 轉錄的先驗寬度（H1-3）；若 H1 把它留在 `unresolved_inputs`，N2 停止（N2 步驟 4）。
- [ ] N2-4 初級加次級聯合擬合在 Gate F 規則下收斂；網路中每個 `abund_<X>` 都是擬合的自由參數（測試讀取擬合的參數清單），並附區間報告；附族表。
- [ ] N2-5 步驟 0：豐度進入執行紀錄（正向測試）；未聲明的注入變數與無單位的氣體項被拒（負向測試）；沒有任何情形被靜默丟棄。
- [ ] N2-6 DRAGON2 支援 `want: ["isotopic-lis"]`；其逐同位素 LIS 加總為元素後，與既有的元素輸出在 1e-6 內相等，並以此通過 PRV-1 與 PRV-2。
- [ ] P1-1 至少兩個來自不同出版物的已發表截面集，各涵蓋 P21 所有通道（只有在被標為近似的通道合計，在整個擬合範圍的每個 bin 都佔源項不到 10%（以該集自己的通道比例計算）時才允許標記），各至少是一個預測的名目集，各有外部基準比對記錄（di Mauro 2014 的三個 pp 參數化算同一出版物）。
- [ ] P1-2 三級與能損開啟；只有在先開啟一次估計其效應、且在每個擬合 bin 都低於 5% 時，預測才可標為近似（上界先提交，R9）。
- [ ] P1-3 p̄/p 分子分母各自調變（測試）。
- [ ] P1-4 每個集的基準比對先提交容許誤差（R9）；只有在至少 80% 的基準點通過、且每個未達點都附上界歸因時，該集才計入 P1-1。
- [ ] P1-5 每個集的參數不確定度以 nuisance 進入（測試讀取 nuisance 清單）。
- [ ] P1-6 納入步驟 0 讀到的 Setup 1 截面集；若其未以可用形式發表，R2 記為部分重現供 R-4。
- [ ] P1-7 能量基底輸出（步驟 5）在兩個質量上以 1e-3 重現含 DM 源的直接執行，或為 P2 的預算記錄每個元素的執行次數。
- [ ] P2-1 傳播參數以完整共變異數或聯合擬合進入（測試拒絕只給 δ 高斯）。
- [ ] P2-2 局部與全域顯著性皆報，全域以 toy 或 Gross–Vitells 校正並說明。
- [ ] P2-3 結果在 P25 的四個軸上重算並列表，存活依 P25；某軸存活少於兩個時加上單一模型標籤。
- [ ] P2-4 迴圈上限強制失敗測試命中並回報。
- [ ] P2-5 強制測試在基底分支與備援分支都會達到核准的執行上限後停止並回報；推導出的預算若超過暫定的 5000 次，在維護者核准前一律拒絕執行。
- [ ] P2-6 `emulator-pbar` 在保留的直接執行上達到其宣告精度，域外點被拒（`check_surrogate_domain.py`）。
- [ ] E1-1 1/E_s = 0 可達且被測試；cutoff 顯著性同時以 AMS 等高線法與邊界上的 toy 校正報告。
- [ ] E1-2 擬合在能量軸上，Ẽ 不進 likelihood（測試）。
- [ ] E1-3 能量尺度 nuisance 存在並報其後驗或剖面。
- [ ] E2-1 能損開啟（P20），或 provider 標 `unavailable`。
- [ ] E2-2 每個額外源模板列在族表。
- [ ] T1-1 ≥ 100 時段、n ≥ 500 toy 的合成封閉：時段平均的 φ 偏差 ≤ 0.1σ，且逐時段平均 pull 與 N(0, 1/n) 一致（Kolmogorov–Smirnov p > 0.01）。逐時段 0.1σ 的規則在 100 個時段上，多數情況會讓無偏的工具失敗。
- [ ] T1-2 外層每次迭代 provider 呼叫數與時段數無關（計數測試）。
- [ ] T1-3 τ 至少三個替代值；時間無關系統誤差為 nuisance。
- [ ] T1-4 輸出逐時段參數的全共變異數，相鄰時段差的不確定度與單時段不確定度並列。
- [ ] T1-5 強制失敗測試會碰到 50 次迭代或 20 輪掃描的上限，並寫出 `not-converged`。
- [ ] T1-6 provider 模式的執行若未在執行設定中採用 F1C 宣告為預設的雜訊處理即被拒，F1C 尚未宣告任何處理時（F1C 未完成或 BLOCKED；關閉 gate 的 fixture）的 provider 模式執行也一律被拒；樣條模式不需要（三者都有測試）。
- [ ] T2-1 正負電荷共用時段、軸與曝光定義（gate 檢查）。
- [ ] T2-2 兩個替代族各有相對參考的 Δχ²，依序以每個族下的 toy 校正（非巢狀），並以巢狀一對（邊界 Δt = 0）彼此比較；邊界與切換日期在擬合前提交。
- [ ] T2-3 遲滯診斷只用 T1 輸出。
- [ ] T2-4 C90 比值擬合（低於 6 GeV 每 bin 四個自由參數，Δ_80 = 4.39，共用 Δt；高於 6 GeV Δt 固定、t_1/2 由 τ_C90 與 ρ 給出）在合成比值上以 n ≥ 500 toy 封閉：共用 Δt 的偏差 ≤ 0.1σ，逐 bin 平均 pull 與 N(0, 1/n) 一致（Kolmogorov–Smirnov p > 0.01）。
- [ ] T2-5 調變參數個數等於時段數 × 符號數，加上模型在擬合前列出、不隨時間變化的共用參數；共用參數不得隨時間或時期變化，每個時期一組參數的擬合被拒，即使把逐時期參數宣告為共用也一樣（負向 fixture）。

#### R、V

- [ ] R-1 該軌道在 §R 容許誤差表的每一列都通過。部分重現須記錄每個原因（截面、調變、共變異數、數值、程式版本、轉錄）的量化貢獻，且不算達成 R-1。
- [ ] R-2 資料標 `observed`，共變異數標 `model-supplied` 或第三方來源。
- [ ] R-3 每個重現擬合都在 Gate F 規則下收斂；未收斂的擬合不比較。
- [ ] R-4 為依循論文而偏離本計畫規則之處（例如 R2 的 p、He LIS 來源、R1 的平滑度慣例）逐一列出並附其影響。
- [ ] V1-1 F1C-7 已達成，且 `tools/check_routing_static.py`、`tools/capability_map.py --check`、`tools/run_all_checks.py` 通過。

## Validation

自 `<worktree>/plugins/hep-research/` 執行，指令同 r3 Validation，另加：

- F1C：`python3 -m unittest tests.skills.hep_statistics.test_propagation_fit tests.adapters.test_cr_propagation`；live 需在叢集上設 `HEP_USINE_LIVE_TEST=1`（在配置或作業中，絕不在 login 節點）；`python3 docs/dev/cr-propagation/workflow_check.py acceptance`（r3 的凍結清單，F1C-5）。
- G1、T1：`python3 -m unittest tests.skills.hep_statistics.test_propagation_fit` 與新測試；fit 端調變的 live 比對需在叢集上設 `HEP_USINE_LIVE_TEST=1`。
- M1：`python3 contracts/tool_contract.py`；profile derivation：`python3 profiles/theory/<id>/scripts/derive.py`。
- H1：`for f in profiles/experiments/ams-02/datasets/*.json; do python3 contracts/validate.py "$f" --profiles-from <綁定 ams-02 的 project config> || exit 1; done`（`validate.py` 只讀第一個檔案參數）。
- 本文件：`python3 skills/hep-computing/scripts/lint_task.py --repo <repo root>/plugins/hep-research <file>`，兩語版。
- Slurm 與平行執行：每個 campaign 設定執行 `python3 adapters/batch-schedulers/batch_campaign.py check-config --config <C>`（模式 B），每種 campaign 一次試跑（`submit --pilot`），以 `status` 輪詢到完成，再 `merge` 與 `report`；模式 A：`python3 skills/hep-computing/scripts/local_partition.py plan`、`run`、`status`、`merge`；WF-12 的子集檢查；ENV 的 live 測試（ENV-3）。
- 迴圈終止：F1C-6、P2-4、T1-5 的強制失敗測試。
- 工作流：P0 之後與 RC 時執行 `python3 docs/dev/cr-flux-fits/workflow_check.py dag`（WF-1）與 `acceptance`（WF-2）；每個 verifier 執行 `workflow_check.py diff --work-package <WP> --base <base>` 與 `gaps --base <base>`（ALL-4、ALL-5、WF-5）；以一個強制失敗的 WP（永遠失敗的檢查）確認 worker 在 3 次嘗試後停止、verifier 在 2 輪後停止，且該項進入升級佇列（WF-6）；WF-8 的續行測試。

## Open Questions

每個問題在 CP0 決策紀錄（§0.2）中都有答案或採用的預設；只有標為**須確認**或**待決**的項目需要維護者。

- Q1 — 原始碼 repo 位置：D1，**須確認**（沒有預設；未提供就不開始）。
- Q2 — 資料來源優先序與網路存取：由 D4 回答。
- Q3 — 第三方共變異數（Heisig 2020 附檔）：採用預設，作為標示第三方的模型替代，絕不作本計畫自身擬合的主結果；在 R2 中它是被重現論文本身的輸入。
- Q4 — r3 F1 收斂。**已回答（維護者，2026-11-13）：先解決**（F1C、Gate F）；USINE 輸出格式的同意（D5）；執行上限 2600 次，依維護者的「按建議進行」記為確認，若維護者反對則最多 1600 次（D7）。**待決：**F1C 以 BLOCKED 結束時的維護者決定（D10）；此時 Gate F 保持關閉，F1Cb、N2、P2 與 E2 經傳遞成為 skipped，所有 R 軌道成為 unavailable（§0.6），以 provider 模式執行 N1 或 T1 程式碼一律由核准條件第 8 項拒絕（模式 A 由 worker 自行檢查）；V1 與 RC 仍依其餘結果執行。
- Q5 — E2 的輕子傳播程式：預設 DRAGON2（D11）。
- Q6 — 重現目標與容許誤差。**已回答（維護者，2026-11-13）：**§R 兩表；R2 的參考數值已對照論文（Table 2、Table 4）。仍待查明、由 P1 步驟 0 從全文讀取而非詢問的事項：Setup 1 的 p̄ 產生截面集及其不確定度是否進入擬合、擬合剛度範圍，以及 Table 2 的「No. of fit param.」列（HTML 版印為 7 (9)，與「DM 擬合應多兩個參數」的預期相反）。步驟 0 完成前 P1 不得選定截面集。Setup 1 另需 M1 的 Cholis 2016 模型與 PAMELA 比值資料（H1，非 AMS，標示來源）。
- Q7 — 時間序列首選物種與期間。預設：p、e⁺、e⁻、p̄ 每 Bartels rotation，以剛度 1.00–41.9 GV，2011 年 5 月至 2022 年 6 月（PRL 134, 051002：p̄ 表為 C07/C180；p、e⁻、e⁺ 為 AMS 資料頁上的每 rotation 附加表，claim 由 H1 新增；p̄ 涵蓋 139 個 rotation（C120 [C]）；p 143 個、e⁻ 與 e⁺ 各 144 個［V：審查員依下載的表計數，由 H1 確認］）；He 取自其每 rotation 論文（H1 最新結果檢查）。R4 改用以能量分 bin 的 79 個 rotation 輕子資料（§R）。
- Q8 — 本文件的獨立審查：已完成（r11：R7d384d906f，三輪，2026-11-13 關閉；r12–r14 部分：R2a113559d8，三輪，2026-11-14 關閉，r15 的第 3 輪修正未再審查；D14）。
- Q9 — v1 範圍：D12（每條軌道在重現通過後各自進入，由維護者在 CP1 決定；r3 的 `propagation-global-fits` 列不因本計畫改變）。
- Q11 — 計算模式：D15，已選模式 B（agent 在登錄主機，計算以 Slurm job array 執行，每次提交由獨立的核准者 subagent 核准）。於 CP0 **須確認：**外掛批次規則的例外（(a) 公開的非合成資料；(b) 把核准委派給核准者；(c) 在核准條件第 3 項限制內於計算節點執行未經驗證的 worker 程式碼；(d) 以正式叢集取代可丟棄的環境）；若不同意，campaign 以模式 A 執行，於維護者在 CP0 啟動的配置內進行。
- Q12 — Slurm 站點參數與共用路徑：D16，**須確認**；另須確認使用哪個叢集（D2）。
- Q10 — F1C 與 P2 以外的計算預算：**待決，但有預設**，CP0 不詢問；維護者設定前適用 D7 的規則（推導出的需求超過 1000 次外部程式執行的 WP 升級為 `budget`，除非經簽署的提前回覆設定其上限，否則為 `blocked`）。

## References

#### Repository（以 0.66.1 讀取）

- `docs/dev/cr-propagation/cr-propagation-plan.zh.md`、`campaign-report.md`（§8 已知問題）、`decisions.md`
- `adapters/cr-propagation/adapter.json`、`skills/hep-statistics/scripts/propagation_fit.py`、`covariance_fit.py`、`build_covariance.py`、`periodicity_scan.py`
- `skills/hep-measurement/scripts/solar_modulation_force_field.py`、`cr_spectrum_powerlaw_fit.py`；`skills/hep-theory/scripts/bartels_rotation.py`、`lepton_energy_losses.py`
- `skills/hep-theory/references/cosmic-ray-propagation.md`、`solar-modulation-models.md`、`cosmic-ray-new-physics.md`；`skills/hep-statistics/references/time-series-inference.md`、`astroparticle-statistics.md`
- `profiles/experiments/ams-02/modules/periods/time-dependent-analysis.md`、`modules/species/antimatter-and-leptons.md`、`nuclei-and-isotopes.md`、`datasets/*.json`
- `profiles/theory/cr-secondary-antiprotons/`、`profiles/theory/heliospheric-modulation/`、`profiles/theory/cr-secondary-ratio/`
- `CHANGELOG.md` 0.43.0–0.45.0 已知問題

#### 外部（2026-11-13 查閱；[V] 項開工時以 hep-citations 重新核對）

- AMS Collaboration, *The Alpha Magnetic Spectrometer (AMS) on the International Space Station: Part II — Results from the first seven years*, Phys. Rept. 894 (2021)（review；AMS profile S01，claim C78、C79、C90、C97）
- AMS Collaboration, *Towards Understanding the Origin of Cosmic-Ray Positrons*, PRL 122, 041102 (2019)
- AMS Collaboration, *Antiprotons and Elementary Particles over a Solar Cycle*, PRL 134, 051002 (2025)；每 Bartels rotation 資料表：https://ams02.space/de/node/768
- J. Heisig, M. Korsmeier, M. W. Winkler, *Dark matter or correlated errors: Systematics of the AMS-02 antiproton excess*, Phys. Rev. Research 2, 043017 (2020), arXiv:2005.04237（附檔含 p̄、p̄/p、p、He、B/C 共變異數）
- L. Derome et al. 2019, arXiv:1904.08210（共變異數處方）
- A. C. Cummings et al. 2016, ApJ 831, 18（Voyager 1 星際譜；N1）[V]
- O. Adriani et al. 2013（PAMELA 反質子結果，即 Heisig et al. 2020 Setup 1 使用的 AMS/PAMELA 比值；H1）[V]
- C. Corti et al. 2016；I. Cholis, D. Hooper, T. Linden 2016；M. Kuhlen, P. Mertsch 2019（調變模型，依 `solar-modulation-models.md` 已讀版本）

#### 附錄 A：對 r3 的修訂（G2 寫入）

1. r3 P1 的「約 √(L/h)」改為一階的 √(L/(3h))，界限 (1+λ)/5（A1R、escalation 10）。
2. §5.2「providers never modulate」改為「預設不調變；宣告式 `modulation` 區塊並通過 conformance gate 者為例外（K2），且與 fit 端調變互斥」。
3. Out of Scope 的「輕子、反核」改為「見 `cr-flux-fits-plan`」。
4. 已知問題 2（`sources.abundances`、注入變數、`_gas` 單位）列為 N2 的前置檢查：翻譯器須拒絕或記錄。
5. C1 closed-form provider 回傳 bin 平均比值而非 r3 P2 bin 積分（verifier advisory）：由 G3 修正為 bin 積分之比（驗收 G3-6）；只宣告 `bin_semantics` 不夠。

#### Version history

| 版本 | 日期 | 變更 |
|---|---|---|
| r15 | 2026-11-14 | 獨立審查 R2a113559d8 第 3 輪的修正（維護者在輪數上限時接受結案，這些修正未再審查）：核准政策第 3 項接受 F1C 的 patch 版 USINE、ENV 的探測試跑與 live 測試，建置經 `tools/crflux_job.py build`；第 8 項 Gate F 以行為定義擬合，模式 A 由 worker 自行檢查；D15 例外改為 (a)–(d)；模式 A 由維護者在 CP0 啟動配置，平行度來自多個 `local_partition.py` 程序；路徑慣例（外掛根目錄、`<toplevel>/.claude/worktrees/`）；主迴圈步驟 4 補上無判定與無工作的情況；提前回覆須以 SSH 金鑰簽署並可重新開啟 `unavailable` 的 WP；`conditional_requires`；允許的失敗須附觸發證據；物理審查員納入派工、合併與 WF-3；預算保留、`--chunks` 綁定、合併後重新驗證；`common_files` 照抄 r3；加入目錄 |
| r14 | 2026-11-13 | 執行協定的獨立審查 R2a113559d8：完成規則（`blocked`、`skipped`、`unavailable` 傳遞給依賴者、死鎖規則，確保一定到達 RC；提前回覆可重新開啟 WP）；V1 與 RC 等待終止而非合併的前置；關鍵改為 R2 的上游；N1 與 T1 不再等待 F1C（provider 模式不在此執行）；N2 不需 DRAGON2 也可執行（只影響 N2-6）；P1 改用 DRAGON2 後 P2 與 R2 才需要它；跨主機檢查未過時 env-usine 為 `partial`；提交流程（worker 凍結、orchestrator 提交、核准者寫判定檔）、建置 campaign、試跑、以執行數計的預算、verifier 的重跑；chunk 內失敗的 toy 另計；以完成標記、所有狀態與合併當機續行；輪數上限只計改變狀態的輪；檢查器欄位與 `unavailable`；驗收條目只能新增；D15 的例外在 CP0 詢問，否則用模式 A；DRAGON2 不加 r3 的診斷 patch；檢查點改名為 CP0 與 CP1（WP H1 不變）；階段表加入 P0 與 ENV；WF-14（Gate F）與 WF-15（全部終止） |
| r13 | 2026-11-13 | 在 Linux 與 Slurm 上執行：D2 改為 Linux Slurm 叢集（env-slurm），ENV 在其上建置 USINE 與 DRAGON2，並對照 r3 的 env-E2 fixture 檢查（ENV-2、ENV-3）；D15 計算模式 B（agent 在登錄主機，經 `batch_campaign.py` 提交 job array，每次提交由獨立的核准者 subagent 依固定政策核准，這需要維護者記錄外掛批次規則的例外；模式 A 為備援）與 D16 站點參數；§0.13 平行執行（共用檔案系統、每個 WP 一個 worktree，每個 campaign 另有分離的執行 worktree、含逐 chunk 種子的 manifest、試跑、合併檢查、login 節點不做計算、WAITING_JOBS 與續做、核准佇列）；同時最多 6 個 worker；能力 `net-code`、`shared-fs`、`compute`、`env-root`；WF-11 至 WF-13。物理、容許誤差與驗收數值均未改變 |
| r12 | 2026-11-13 | 供自主執行的定稿：Technical Approach §0 改寫為自成一體的協定（CP0 決策紀錄 D1–D14、P0 啟動、ENV 能力探測、含 wave／能力／備援的派工表、orchestrator 迴圈與狀態機、上限、指派／verifier／報告格式、升級佇列、續行、RC 與 CP1）；新增 WP P0、ENV、RC 與 V1 卡片；每張 WP 卡片採相同欄位清單，步驟改為清單；新增 WF 與 ENV 驗收並寫出 ALL 驗收；Open Questions 對應到 D 項目；移除審查過程的註記。物理、容許誤差與驗收數值均未改變 |
| r1–r11 | 2026-11-13 | 起草並對照 hep-research 0.66.1 與 AMS ledger 核對；維護者決定（Q4：F1 收斂先解決，F1C 與 Gate F；Q6：§R 目標與容許誤差；同意修改 USINE 輸出格式；R2 數值對照 Heisig et al. 2020）；自我審查；獨立審查 R7d384d906f（三輪，67 + 79 + 58 項發現，2026-11-13 關閉） |
