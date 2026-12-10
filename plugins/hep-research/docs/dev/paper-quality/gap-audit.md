# T3 gap audit — text audit draft (§5.0)

Read-only text audit of the 19 gaps of TASK.md §1.2 at `PR` = base `a16ff24` plus the T0 ledger commit (`db310cc37`).
Paths are relative to `PR` (the plugin root `plugins/hep-research`); `evals/…` is relative to the repository root.
No repository file was changed, no model was called, no job was submitted. Scripts were run only with `--help` or as
read-only checkers, with `PYTHONDONTWRITEBYTECODE=1` and the Python 3.13 interpreter of `env.sh`.

Verdict vocabulary (text audit only): **confirmed** (concept absent), **partial** (named, but without a procedure for
the concept the gap is about), **covered** (a procedure with its failure modes exists). No gap is marked covered.
GC2 is the closest to covered and is argued in detail in its section.

## Method

Every grep runs from `PR` with GNU grep (the interactive shell aliases `grep` to ugrep, which skips ignored files;
`command grep` bypasses it):

```bash
cd "$PR"   # .../.claude/worktrees/paper-quality/plugins/hep-research
T="skills/hep-authoring skills/hep-citations skills/hep-review docs/routing-contract.md"
command grep -rniE --exclude-dir=__pycache__ '<pattern>' $T
```

The scope is all files under the three skills (SKILL.md, README.md, references, assets, scripts, examples) plus
`docs/routing-contract.md`. Hit counts are lines / files. Every hit was read. Hits that only match the search word in
an unrelated sense (TikZ `positioning`, HMM "transition matrix", claim-state `transition()`, "float" in Python
code, diagram-example text) are listed as noise and not quoted. Targeted follow-up greps and reads are listed in each
section.

---

## GA1 — no argument brief before drafting (hep-authoring)

**Search terms:** central claim; argument brief; main claim/message/result; key message; take-home; reverse outline;
核心; 中心論點; 主要結論.

```bash
command grep -rniE --exclude-dir=__pycache__ 'central claim|argument brief|main (claim|message|result)|key message|take-home|reverse[- ]outlin|核心|中心論點|主要結論' $T
```

18 lines / 10 files. Relevant hits:

- `skills/hep-authoring/assets/paper/audience-adaptation-templates.md:11` — "Write the brief first: audience, format, length or time budget, the central claim (one claim id), the record version …, and the limitations that must survive"
- `skills/hep-authoring/assets/paper/adaptation-manifest-template.json:4-10` — `"brief": {"audience", "format", "length_budget", "central_claim", …}` (formats: paragraph, meeting-abstract, talk-outline, poster, public-summary)
- `skills/hep-authoring/examples/prose/03-contrast-review-talk.md:48` — "The brief takes the synthesis claim as the central claim …"
- `skills/hep-authoring/scripts/communication_lib/adaptation.py:5` — the adaptation manifest checker reads "budget, central claim, record version, indispensable limitations"
- `skills/hep-authoring/references/paper-structure.md:83` — abstract variants: "Extract the factual core … main result and uncertainty, and bounded implication"
- `skills/hep-authoring/references/paper-structure.md:101` — Argument restructuring: "Use when a draft's logic or organization needs improvement. Build a reverse outline"
- `skills/hep-citations/references/claim-evidence-mapping.md:17` — "Extract the central claims from the title, abstract …" (of an existing paper)
- noise: `paper-genre-variants.md:127`, `latex-venue-setup.md:305`, `figures-and-tables.md:53`, `paper-blueprints.json:304` ("main result" in other senses).

Follow-up: `skills/hep-authoring/SKILL.md` Workflow (lines 21-28) has 7 steps (resolve context, gather artifacts, list
citations, draft, write `communication`, depth, referee-reply tense); none fixes claim, gap or advance.
`references/academic-papers-guide.md:101-118` core workflow: scope → skeleton → draft section by section.

**Verdict: partial.** A "brief first" step with a central claim exists, but only for *derived drafts* of one recorded
result (audience adaptation: paragraph, abstract, talk, poster, public summary), checked by `check_adaptation.py`. For
a paper, thesis chapter or proposal there is no step that fixes the central claim, gap, advance axis, supporting
results or expected objections before drafting; reverse outlining appears only for repairing a draft. A1 should reuse
the adaptation brief's shape (central claim as a claim id, indispensable limitations) rather than invent a second one.

**Spec-fact differences:** Appendix A does not mention the adaptation brief (`audience-adaptation-templates.md:11`,
`adaptation-manifest-template.json`), which already holds "central claim" and "length budget" fields. SKILL.md size
10,113 B and "Workflow of 7 steps" confirmed.

---

## GA2 — no given-new / transitions, length budget, ordered revision passes (hep-authoring)

**Search terms:** given-new; old-new; topic sentence; transition; length budget/limit; word limit/count/budget;
page limit/budget; revision pass; 字數; 篇幅.

```bash
command grep -rniE --exclude-dir=__pycache__ 'given[- ]new|old[- ]new|topic sentence|transition|length (budget|limit)|word (limit|count|budget)|page (limit|budget)|revision pass|字數|篇幅' $T
# follow-ups (Appendix A re-check)
command grep -rilE '(length|word|page) budget' skills/hep-authoring/references skills/hep-authoring/assets skills/hep-authoring/examples/prose
command grep -rniE 'budget' skills/hep-authoring/references skills/hep-authoring/assets skills/hep-authoring/examples/prose
command grep -rilE 'given[- ]new' skills/hep-authoring/references skills/hep-authoring/assets skills/hep-authoring/examples/prose
```

52 lines / 25 files. Relevant hits:

- `skills/hep-authoring/references/scientific-style.md:145` — "Topic-sentence-first paragraphs: state the paragraph's point in the first sentence" (found by reading the "Sentence and paragraph shape" section, lines 141-152; hyphenated, so the grep did not match it)
- `skills/hep-authoring/references/latex-venue-setup.md:333-345` — "Length-limit tactics": move detail to supplements, combine panels, "Cut hedging and redundant transition phrases before cutting content", "Do not shrink font size or margins"
- `skills/hep-authoring/references/paper-structure.md:28-37` — backbone table with a "Typical length" column (e.g. Introduction 0.5–1.5 pages)
- `skills/hep-authoring/references/paper-structure.md:89` — abstract variants: "give measured word/character counts when a limit applies, stating the counting convention"
- `skills/hep-authoring/references/paper-structure.md:119` — "repair transitions and cross-references" (restructuring)
- `skills/hep-authoring/references/academic-papers-guide.md:103` — scoping pins down "length limit"
- `skills/hep-authoring/references/scientific-style.md:178` — "cutting these typically saves 10-20% of word count"
- `skills/hep-authoring/assets/paper/audience-adaptation-templates.md:11`, `adaptation-manifest-template.json:7` — `"length_budget"` (derived drafts only)
- `skills/hep-citations/references/literature-review.md:21` — "each transition explains *why* the field moved on" (chronological review)
- venue facts only: `latex-venue-setup.md:50,173,272,335,361,377,382`, `submission-and-peer-review.md:29,158,214`, `statistics-and-ml-papers.md:50,70,72`, `grant-and-fellowship-proposal-writing.md:12,41`, `comment-and-reply-exchange.md:52`, `collaboration-results-lifecycle.md:46`, `supplementary-material-planning.md:17`, `revision-impact-tracking.md:24`, `multi-venue-reformatting.md:4`, `paper-genre-variants.md:101`, `papers-review-modes-and-reference-index.md:30`
- noise: HMM transitions (`diagrams-statistics.md:35`, `examples/statistics/07-…`), TRD (`examples/hep/09-…`), claim-state `transition` in hep-review, `review-lenses.json:23`, routing-contract lines 60/97/98.

**Verdict: partial.** Topic-sentence-first paragraphs and length-limit cutting tactics exist; given-new order,
transitions that name the logical relation, a length budget allocated before drafting and measured after, and
revision passes in a fixed order are absent. No text gives an ordered set of revision levels.

**Spec-fact differences:** "length/word/page budget in 0 files" holds for the exact phrase, but `length or time
budget` (`audience-adaptation-templates.md:11`) and the `length_budget` field (`adaptation-manifest-template.json:7`,
`examples/prose/03-contrast-review-talk.md:69`) exist for derived drafts; the backbone table carries typical section
lengths. "given-new in 0" confirmed. `check_example_diversity.py skills/hep-authoring/examples/prose/0*.md` exits 1
with the one `contrast` violation (3 files), as stated (the tool needs the file arguments; with none it prints usage).

---

## GA3 — no interpretation procedure (hep-authoring)

**Search terms:** interpretation; discussion; alternative explanation; "proves"; confirms; 討論; 詮釋.

```bash
command grep -rniE --exclude-dir=__pycache__ 'interpretation|discussion|alternative explanation|"proves"|confirms|討論|詮釋' $T
# follow-up
command grep -niE 'consistent with|confirm|prove' skills/hep-authoring/references/scientific-style.md skills/hep-authoring/references/paper-structure.md skills/hep-authoring/references/astroparticle-and-cosmic-ray-papers.md skills/hep-authoring/references/statistics-and-ml-papers.md
```

43 lines / 26 files. Relevant hits:

- `skills/hep-authoring/references/paper-structure.md:28-37` — backbone has no Discussion or Interpretation row; Summary: "Restate result, implications, outlook — no new claims"
- `skills/hep-authoring/references/paper-structure.md:182-186` — Results: "Compare explicitly to the Standard Model prediction or the previous best measurement — state the pull/tension"
- `skills/hep-authoring/references/paper-structure.md:195` — Summary: "One sentence on implications (what this constrains or rules out)"
- `skills/hep-authoring/references/scientific-style.md:42-75` — significance wording table (< 2σ "consistent with the background-only hypothesis" … ≥ 5σ "observation of"), local vs global
- `skills/hep-authoring/references/academic-papers-guide.md:116` — drafting order "… Introduction → Discussion/Conclusion → Abstract → Title"
- `skills/hep-authoring/references/paper-genre-variants.md:22` — theory template "Results/Phenomenology → Discussion"; `statistics-and-ml-papers.md:27,57,59` — Discussion in stats papers
- `skills/hep-authoring/references/astroparticle-and-cosmic-ray-papers.md:61,186-188` — solar modulation "required systematic discussion"; composition language is model-dependent
- `skills/hep-authoring/examples/prose/01-contrast-results-paragraph.md:50,58,72` — "Interpretation is labelled as interpretation and kept inside the tested regime"
- `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md:29,36-37,61` — chain "method, result, and interpretation" audited after the fact
- `skills/hep-authoring/assets/paper/thesis-skeleton-zh.tex:68` — `\chapter{討論與結論}`
- `skills/hep-authoring/references/figures-and-tables.md:67`, `revision-impact-tracking.md:3,21`, `manuscript-consistency-auditing.md:47`, `academic-papers-guide.md:171`, `audience-adaptation-templates.md:34,42`, `skills/hep-citations/references/reading-papers.md:168` — interpretation named in passing
- noise: `review.py:25,1064` ("confirms the fix"), `examples/prose/03…:86`, `submission-and-peer-review.md:88,223`, `preregistration…:38`, `poster-and-talk-design.md:22`, `citations-and-bibliography.md:157` (reinterpretation tools), diagram examples, routing-contract:112, hep-citations description.

**Verdict: partial.** Interpretation is named (comparison with predictions in Results, significance words, an
implication sentence in the Summary, Discussion sections in theory/statistics genres, a labelled interpretation in a
prose example), but there is no layered interpretation procedure (measured → compared → constrained under assumptions
→ alternatives → limits), no rule that predictions and compatibility numbers come from hep-theory/hep-statistics
artifacts, no "proves"/"confirms" wording rule, and no genre placement rule.

**Spec-fact differences:** none. Backbone without a Discussion row and Summary "no new claims" confirmed
(`paper-structure.md:28-37`).

---

## GA4 — Introduction is "summarize the state of the art" (hep-authoring)

**Search terms:** introduction; state of the art; related work; prior work; positioning; 引言; 前人.

```bash
command grep -rniE --exclude-dir=__pycache__ 'introduction|state of the art|related[- ]work|prior work|positioning|引言|前人' $T
```

90 lines / 41 files. Relevant hits:

- `skills/hep-authoring/references/paper-structure.md:125-137` — "Open with the physics motivation in 2-4 sentences"; "Summarize the state of the art: what has been measured/calculated before, with citations, and what its limitations were"; "State explicitly what this paper adds"; "every citation here should be doing work"
- `skills/hep-authoring/assets/paper-blueprints.json:37,143,239,323` — item "an introduction that states the relation to previously published work and what is new" (detected by `\section{Introduction}`)
- `skills/hep-citations/references/literature-review.md:4,32-34,84-100` — "a paper's own related-work/Introduction section"; gap patterns; "State the gap in one or two sentences"
- `skills/hep-citations/references/literature-review.md:104` — novelty assessment "substantiating an Introduction's novelty claim"
- `skills/hep-authoring/references/papers-review-modes-and-reference-index.md:28` — "Research-gap and novelty assessment … novelty-assessment section of `../../hep-citations/re…`"
- `skills/hep-authoring/references/statistics-and-ml-papers.md:30-32` — Related Work as its own section in ML papers, physics weaves prior measurements into the Introduction
- `skills/hep-authoring/SKILL.md:69` / `README.md:29` — handoff "Citations, claim checks against sources, related-work sources → hep-citations" (citation list in `unresolved_inputs`)
- `skills/hep-citations/references/literature-guide.md:20`, `SKILL.md:25,76`, `README.md:26` — related-work prose is hep-authoring's; hand over the `literature-record`
- `docs/routing-contract.md:55` — "Writing a literature review or a related-work section from the sources | hep-authoring"
- other: `thesis-by-publication-assembly.md:17,32,37`, `citations-and-bibliography.md:223`, `multi-venue-reformatting.md:14`, `scientific-style.md:183`, `reviewer-style-assessment.md:13`, `reading-papers.md:58,77`, `revision-impact-tracking.md:21-22`, `examples/prose/02-contrast-review-synthesis.md:2`, `examples/02-draft-citations.md:3,5`; noise: TikZ `positioning`, LaTeX `\section{Introduction}` templates, PDG "Introduction 5.3".

**Verdict: partial.** The Introduction guidance is four bullets (motivation, state of the art, what is new, roadmap).
The handoff to hep-citations is a citation list, not a positioning input; gap patterns and novelty assessment sit in
hep-citations as prose. No paragraph pattern built from a structured positioning output, no rule that priority claims
need a `supported` verdict.

**Spec-fact differences:** none.

---

## GA5 — four collider-shaped blueprints (hep-authoring)

**Search terms:** blueprint; paper type; paper-type; precision-measurement; instrumentation.

```bash
command grep -rniE --exclude-dir=__pycache__ 'blueprint|paper type|paper-type|precision-measurement|instrumentation' $T
# follow-ups
python3 -c "import json;print(list(json.load(open('skills/hep-authoring/assets/paper-blueprints.json'))['types']))"
$PY skills/hep-authoring/scripts/check_manuscript.py --help | grep -A2 blueprint
command grep -rniE 'oscillation|thesis-chapter|phenomenolog|time-series|differential' skills/hep-authoring/assets/paper-blueprints.json
```

36 lines / 7 files. Relevant hits:

- `skills/hep-authoring/assets/paper-blueprints.json` — `types`: `search`, `precision-measurement`, `instrumentation`, `letter` (no other type; the last grep returns nothing)
- `skills/hep-authoring/scripts/check_manuscript.py:785` — `parser.add_argument("--blueprint", choices=sorted(_blueprints.load()["types"]), …)`
- `skills/hep-authoring/scripts/communication_lib/blueprints.py:1-5` — "advisory content lists per paper type, read from assets/paper-blueprints.json … Detection is a keyword heuristic"
- `skills/hep-authoring/references/paper-genre-variants.md:97-99` — "The four experimental types below have machine-readable content lists"
- `skills/hep-authoring/SKILL.md:48` — Resources row "(search, measurement, instrumentation, letter content lists)"
- related prose (follow-up read): `paper-genre-variants.md` sections Theory papers, Review articles, Thesis chapters, Proceedings, Astroparticle and cosmic-ray papers, Combination papers, Statistics and ML papers; `astroparticle-and-cosmic-ray-papers.md:192` "Reading checklist additions".

**Verdict: confirmed.** Only four types exist as blueprint data; cosmic-ray flux, time series, differential,
oscillation, phenomenology and thesis-chapter types are absent. Other genres are described in prose, but not as
content lists, so the concept of a blueprint for them is absent.

**Spec-fact differences:** the `--blueprint` choices are **already read from the data file**
(`check_manuscript.py:785`, `choices=sorted(_blueprints.load()["types"])`), not hard-coded. "Fixed list" is true only
in the sense that the data hold four types. A5's file list item "`--blueprint` choices read from the data file, not a
hard-coded list" is already satisfied at `a16ff24`; what A5a still lacks is a documented, tested schema (the test
`tests/skills/hep_authoring/test_paper_blueprints.py` checks content and sources, not a schema) and the per-item
artifact kinds.

---

## GA6 — mock referee guidance 2.3 KB; no manuscript lens or obligation set (hep-authoring)

**Search terms:** mock referee; referee report; referee-style; manuscript review; review a manuscript; lens; 審稿.

```bash
command grep -rniE --exclude-dir=__pycache__ 'mock referee|referee report|referee-style|manuscript review|review (of )?a manuscript|lens|審稿' $T
python3 -c "import json;d=json.load(open('skills/hep-authoring/assets/review-lenses.json'));print({k:v['fixed'] for k,v in d['lenses'].items()})"
```

185 lines / 21 files (162 are "lens" lines in `scripts/review.py` (101), `review_lib/*` (42), `independent-review.md`
(17), `review-lenses.json` (3), README (3)). Relevant hits:

- `skills/hep-authoring/references/reviewer-style-assessment.md:3-40` (whole file, 2,324 B) — "Use for a mock referee report…"; criteria "central validity, novelty …, comparison fairness, uncertainty, reproducibility, scope of conclusions, and clarity"; Major/Minor classification; "Done when: every point names its location … its severity and a concrete request"
- `skills/hep-authoring/references/reviewer-style-assessment.md:8-9` — "When a referee point needs a recorded review of the underlying analysis or code, hand it to hep-review"
- `skills/hep-authoring/assets/review-lenses.json` — lenses `facts`, `design`, `sources`, `bypass`, all `fixed: true`; `$comment`: "no lens is ever removed"; facts scope "units that contain a path or file name that exists in the baseline plugin"
- `skills/hep-authoring/references/independent-review.md:3-7` — "a draft (a paper section, a design note, a handover note; one Markdown document) … LaTeX … not implemented yet"
- `skills/hep-authoring/references/independent-review.md:20` — "Scope. This mechanism reviews the document. A recorded review of the analysis … is hep-review's"
- `skills/hep-review/SKILL.md:104`, `README.md:32`, `references/support-matrix.md:14` — "Review of a manuscript draft → hep-authoring"; "route … manuscript review to hep-authoring"
- `skills/hep-authoring/SKILL.md:56` — Resources "Referee reports and replies → reviewing, comment exchange"
- other: `submission-and-peer-review.md:13,163` (responding), `comment-and-reply-exchange.md:6`, `statistics-and-ml-papers.md:155`, `code-review-report.md:18`, `examples/prose/02…:8`, routing-contract:20,170.

**Verdict: partial.** A mock-referee procedure exists (account, criteria list, major/minor, locator + action per
point), but it is a short generic checklist with no manuscript obligation set; the lens engine's four fixed lenses
target plugin design documents (the facts lens checks paths in the baseline plugin), and hep-review has no manuscript
card. The physics referee topics (systematics by source, statistical procedure, blinding, modelling inputs, genre
conventions, prior results) are not in any review guidance.

**Spec-fact differences:** 2,324 B confirmed; four fixed lenses, "no lens is ever removed", Markdown only confirmed.

---

## GA7 — guidance in references may not reach the model (hep-authoring)

**Search terms:** read first; load first; before drafting; `## Workflow`; Resources.

```bash
command grep -rniE --exclude-dir=__pycache__ 'read first|load first|before drafting|## Workflow|Resources' $T
command grep -n -i 'ax-11\|read a reference\|no run' ../../evals/research_communication/authoring-items/pilot/g5v/frozen-protocol.md
```

27 lines / 20 files. Relevant hits:

- `skills/hep-authoring/SKILL.md:19` `## Workflow` (steps at lines 21-28): no step names a reference to read; step 3 "hand those without a literature record … to hep-citations before drafting"
- `skills/hep-authoring/SKILL.md` `## Resources` table — "Writing, revising, reviewing papers → papers guide"; scripts line "read `--help` first"
- `evals/research_communication/authoring-items/pilot/g5v/frozen-protocol.md:8-11` — "exploration case `ax-11-referee-reply-t10`, 4 runs … no run read a reference file (0 of 4)"
- other skills' Workflow/Resources headers (hep-citations, hep-review) — structure only.

**Verdict: confirmed.** The Workflow never directs the model to a reference for a paper-scale task; reaching the
papers guide depends on the model choosing a Resources row. This is a behavioural gap; the text audit only shows that
no SKILL.md step makes the read part of the procedure.

**Spec-fact differences:** none (0 of 4 runs read a reference confirmed in the frozen protocol).

---

## GA8 — no structured paper plan, no structural manuscript checks (hep-authoring)

**Search terms:** paper plan; outline; section plan; float; before (its) definition; undefined; section length;
plan file; budget share.

```bash
command grep -rniE --exclude-dir=__pycache__ 'paper plan|outline|section plan|float|before (its |their )?definition|undefined|section length|plan file|budget share' $T
# follow-ups
command grep -rniE 'before (it is |they are |its |their )?defin|defined before|first use|definitions introduced too late|used before' skills/hep-authoring/references skills/hep-authoring/SKILL.md skills/hep-authoring/README.md
sed -n 1,13p skills/hep-authoring/scripts/check_terminology.py
python3 -c "import json;print(list(json.load(open('contracts/schemas/ext_communication.json'))['properties']))"
```

56 lines / 25 files. Relevant hits:

- `skills/hep-authoring/references/academic-papers-guide.md:107-111` — "Build the skeleton first. Write section headers and one-sentence placeholders"
- `skills/hep-authoring/references/paper-structure.md:102,113,122` — reverse outline and revised outline (repair)
- `skills/hep-authoring/references/supplementary-material-planning.md:29` — "Deliver a proposed outline and placement map"
- `skills/hep-authoring/scripts/check_terminology.py:9` — "an abbreviation redefined (error) or used before its definition (warning)" (glossary-driven, over a `communication` record's documents)
- `skills/hep-authoring/references/equation-and-notation-auditing.md:24` — "Build a symbol ledger as needed: symbol, definition, first-use location" (manual)
- `skills/hep-authoring/references/paper-structure.md:108` — "definitions introduced too late" (restructuring diagnosis)
- `skills/hep-authoring/references/manuscript-consistency-auditing.md:3-4,46,63` — reconcile facts across title, abstract, body, tables, captions; "Ensure abstract and conclusion preserve the conditions and caveats"
- `skills/hep-authoring/scripts/check_manuscript.py:548-715` — undefined `\ref` targets (labels), not float order
- `skills/hep-authoring/references/diagram-captions.md:11` — "Notation and abbreviations defined at first use"
- noise: `latex-venue-setup.md:244,255,326,330`, `latex-mechanics-and-tooling.md:31,69,238`, `legends-panels-and-export.md:57`, `float(...)` in `spectrum_plot.py`, `render_results.py`, `units.py`, `build_lit_matrix.py`; talk outlines in `audience-adaptation-templates.md:46,56`, `poster-and-talk-design.md:3`, `examples/prose/03…`.

**Verdict: partial.** Structure appears as a prose skeleton step and as after-the-fact audits (symbol ledger,
cross-location consistency, glossary-driven abbreviation check). There is no structured paper plan (section → claims
→ artifacts → floats → citations → length share → status); the `communication` extension has only `claims`,
`sources_read`, `figure_inputs`, `limitations` (traceability adds `documents`/`occurrences`, no sections); nothing
checks float reference order or floats never referenced, abstract/conclusion claims absent from the body (`--numbers`
checks *differing* values of the same quantity, not absent ones), or section lengths against a budget.

**Spec-fact differences:** GA8 says "nothing checks … symbols used before definition". `check_terminology.py`
already warns on an **abbreviation used before its definition** (`check_terminology.py:9`), but only with a glossary
and a `communication` record; `equation-and-notation-auditing.md:24` gives a manual first-use ledger. Symbols in
general are not checked. A8b item 2 should extend or reuse this rather than add a second definition checker.

---

## GA9 — whole-paper argument audited, never built (hep-authoring, hep-review)

**Search terms:** argument map; warrant; qualifier; assumption register; inference; circular; overreach; Toulmin;
dropped assumption.

```bash
command grep -rniE --exclude-dir=__pycache__ 'argument map|warrant|qualifier|assumption register|inference|circular|overreach|Toulmin|dropped assumption' $T
```

71 lines / 34 files. Relevant hits:

- `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md:21-29` — "Build a compact inference ledger for the paper's central argument: each major step's stated premises/assumptions, its location, and the claim it's meant to establish"
- `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md:31-63` — cross-section contradiction, dropped assumptions, "Fallacious inference patterns: circular reasoning …, affirming the consequent, false dichotomy", definitional drift, scope mismatch, chain completeness
- `skills/hep-authoring/references/paper-structure.md:93` — "preserve qualifiers, uncertainty conventions, tested scope" (abstract variants)
- `skills/hep-authoring/references/paper-structure.md:106-111` — "missing premises, circular reasoning …"; "rearranging text cannot repair an unsupported scientific inference"
- `skills/hep-citations/references/claim-evidence-mapping.md:19` — "Preserve qualifiers, dataset/regime, comparison, and uncertainty"
- `skills/hep-citations/references/citation-verification.md:28-29` — "qualifiers against the citing sentence"
- `skills/hep-authoring/references/independent-review.md:80-81` — "the substantive errors no reviewer found were whole-page reasoning errors"
- other: `reviewer-style-assessment.md:19,22`, `astroparticle-and-cosmic-ray-papers.md:57,188`, `statistics-and-ml-papers.md:198`, `reading-papers.md:79,97,135`, `scientific-style.md:102`; noise: "inference" in routing-contract rows (ML inference), hep-review report text, `code-to-methodology-synthesis.md:70`.

**Verdict: partial.** An after-the-fact audit procedure exists (inference ledger, generic fallacies, dropped
assumptions, scope mismatch). Nothing builds the argument before or during drafting: no claim dependency structure,
no warrants, no qualifiers that travel as ids, no assumption register, and no list of physics-paper inference
patterns (null result → limit, local vs global as an inference pattern, prediction not independent of the fit, etc.).
hep-review has no manuscript card carrying these questions.

**Spec-fact differences:** none ("whole-page reasoning errors", `independent-review.md:80-81`, confirmed).

---

## GA10 — no content planning before drafting (hep-authoring)

**Search terms:** inventory; placement; publication unit; companion paper; venue fit; article type;
data availability; content plan; what goes in(to).

```bash
command grep -rniE --exclude-dir=__pycache__ 'inventory|placement|publication unit|companion paper|venue fit|article type|data[- ]availability|content plan|what goes (in|into)' $T
```

58 lines / 34 files. Relevant hits:

- `skills/hep-authoring/references/supplementary-material-planning.md:7-29` — "Inventory candidate material and map it to the claim or method it supports"; "Keep in the main paper the central result …"; "Do not hide contradictory evidence or consequential caveats to meet a page limit"; "Deliver a proposed outline and placement map"
- `skills/hep-authoring/references/citations-and-bibliography.md:184-192` — "Availability statements … Inventory separately the raw data, processed data, figure/table source data, analysis code …"
- `skills/hep-authoring/references/citations-and-bibliography.md:129` — link released data "(footnote or a dedicated 'Data availability' …)"
- `skills/hep-authoring/references/multi-venue-reformatting.md:5-30` — "a journal letter expanded into a full-length companion paper"; establish the relation between versions; duplicate-publication policy
- `skills/hep-authoring/references/collaboration-results-lifecycle.md:8-22` (follow-up read) — stage table internal / approved preliminary / paper and their citability
- `skills/hep-authoring/assets/paper-blueprints.json:107,203` — item `data-availability` (keyword-detected)
- `skills/hep-authoring/references/comment-and-reply-exchange.md:5,11` — "Confirm the venue accepts this article type"
- `skills/hep-authoring/references/statistics-and-ml-papers.md:131,199`, `skills/hep-citations/references/reading-papers.md:137` — code/data availability as review questions
- noise: naming inventories (`extract_names.py`), hep-review blob inventory (`export.py`, `storage-continuity-and-export.md:41`), equation/figure "placement", `submission-and-peer-review.md:142`, `citation-verification.md:50,73`.

**Verdict: partial.** Pieces exist: placement of *chosen* material between main text and supplement, an availability
statement drafted from release information, Letter/companion conversion, stage rules. Nothing inventories the result
artifacts before drafting, compares a paper type's required content with existing artifacts (and hands missing items
to owner skills), decides the publication unit, judges venue fit from the venue's scope, or plans data availability
up front.

**Spec-fact differences:** none; matches Appendix A's "content-related references" row. Note that the availability
statement procedure (`citations-and-bibliography.md` "Availability statements") is a drafting procedure, so
A10a item 6 should link it rather than restate it.

---

## GC1 — gap and novelty only as prose; free-CSV matrix (hep-citations)

**Search terms:** novelty; comparison matrix; literature matrix; lit_matrix; like with like; priority claim; most
precise; comparab-; gap pattern; coverage gap; precision gap.

```bash
command grep -rniE --exclude-dir=__pycache__ 'novelty|comparison matrix|literature matrix|lit_matrix|like with like|priority claim|most precise|comparab|gap pattern|coverage gap|precision gap' $T
$PY skills/hep-citations/scripts/build_lit_matrix.py --help
```

55 lines / 21 files. Relevant hits:

- `skills/hep-citations/references/literature-review.md:36-63` — "Typical columns: paper (citation key), year, dataset/energy, method, key result (with uncertainty), and any notable limitation"; "Expected CSV columns are flexible"
- `skills/hep-citations/scripts/build_lit_matrix.py` (`--help`) — "Reads a CSV with an arbitrary header row"; `--require-provenance` requires `identifier` and `read_level`
- `skills/hep-citations/references/literature-review.md:82-100` — four gap patterns (coverage, precision, consistency, method); "State the gap in one or two sentences"
- `skills/hep-citations/references/literature-review.md:102-126` — Novelty assessment: "Record sources searched, queries, date, and coverage limits"; "Build a focused comparison: prior work/version, question, assumptions, method, data/regime, result, overlap …"; "'not found in the sources searched' is not proof of absence"; "Avoid 'first' or 'unprecedented' unless the evidence supports the stated scope"; "mark it unresolved"
- `skills/hep-citations/references/literature-guide.md:35-36` — "Compare like with like … quantity and unit (energy vs rigidity, per-nucleon vs total, local vs global significance, 68% vs 95% CL); a compatibility statement is hep-statistics'"
- `skills/hep-authoring/references/manuscript-consistency-auditing.md:25-40`, `academic-papers-guide.md:64` — like-with-like rules
- `skills/hep-citations/references/citation-verification.md:30` — "locate the original source for priority claims when possible"
- other: `reviewer-style-assessment.md:12,29`, `papers-review-modes-and-reference-index.md:28,121`, `literature-guide.md:16,77-78,107`, `reading-papers.md:88,126,163-164`, `SKILL.md:65`, README lines; noise: hep-review "coverage gaps" of snapshots, `examples/prose/03…` ("most precise" fit as an anti-pattern).

**Verdict: partial.** The novelty assessment is a real prose procedure with failure modes (search record, focused
comparison, absence not proved, "first" restricted, unresolved). What GC1 is about is absent: the matrix has no
comparability fields (quantity, convention, regime, uncertainty type, status, version) and no like-with-like
flagging; there is no structured positioning output (gap type, closest prior results with locators and read levels,
advance axis, coverage statement); priority-claim verdicts are not recorded per claim; rows below `page` level are
not blocked from supporting numbers; no comparison-completeness list.

**Spec-fact differences:** none. `literature-review.md` contents and `build_lit_matrix.py` behaviour as stated.

---

## GC2 — no per-citing-sentence support check (hep-citations, hep-authoring)

**Search terms:** citing sentence; per sentence; sentence-level; citation context; support verdict; supports the
claim/sentence/number; partially supported.

```bash
command grep -rniE --exclude-dir=__pycache__ 'citing sentence|per sentence|sentence-level|citation context|support verdict|supports the (claim|sentence|number)|partially supported' $T
$PY skills/hep-authoring/scripts/check_citations.py --help
```

17 lines / 12 files. Relevant hits:

- `skills/hep-citations/references/citation-verification.md:13-52` — "Verification steps": "1. Establish scope: all references, a specified section, or selected consequential claims. If sampling, report the selection and do not certify the whole paper." … "3. Read the relevant passage … Check the population/dataset, conditions, uncertainty, and qualifiers against the citing sentence. Separate direct support from inference and secondary attribution; locate the original source for priority claims"
- `skills/hep-citations/references/citation-verification.md:85-91` — Deliverable: "a ledger with: manuscript location and claim; citation key and stable identifier/version; evidence locator …; support verdict (supported, partial, unsupported, or unverified); proposed fix … including sources available only as abstracts"
- `skills/hep-citations/references/claim-evidence-mapping.md:22-27,76-84` — evidence matrix per claim (claim ID and location, type, evidence locator, support verdict); verdicts "supported, partially supported, unsupported, or unresolved"
- `skills/hep-authoring/scripts/check_citations.py:62-64` — NOTE: "a match says the citation has a record, not that the cited text supports the claim"; `:201-203` `checks_not_run`: `claim-support` — "whether its text supports the claim is a reading task"
- `skills/hep-authoring/scripts/communication_lib/claims.py:4,230-246` — recorded assessment verdicts per `communication` claim (unsupported → error, partially-supported → warning, unresolved)
- `skills/hep-citations/references/literature-guide.md:14,90`, `docs/routing-contract.md:19` ("Check that this citation supports the number" → hep-citations)
- noise: "sentence-level guidance" (`academic-papers-guide.md:118`, `papers-review-modes…:103`, `scientific-style.md:143`, `grant…:8`), `review_lib/report.py:51`, `reading-notes-template.md:21`.

**Verdict: partial (borderline; the closest gap to covered).** Why not covered: `citation-verification.md` is a
manual procedure for checking that a cited source supports the manuscript claim, and it states failure modes
(sampling must not certify the paper; snippets and AI summaries are not verification; inaccessible notices mean
"unverified"; abstract-only sources reported as unresolved). The gap as stated in §1.2 is that **nothing checks**,
per citing sentence, whether the source supports it. That holds: (a) no tool or procedure enumerates every (citing
sentence, key) pair, so completeness depends on the reader, and scope may be "selected consequential claims";
(b) there is no policy of minimum read level per claim type (existence, method, quoted number, comparison or
interpretation, priority); the only read-level rule is `numeric_quotation_allowed` needing at least an abstract read
(`core/evidence/ledger.py`); (c) group citations, paragraph-level citations and uncited physics statements are not
addressed; (d) `check_citations.py` explicitly lists `claim-support` as not run. The procedure exists for the human or
agent *reading*; the check of coverage and read-level adequacy that C2 adds does not. C2 must link
`citation-verification.md` steps 3-5 and its Deliverable as the reader's procedure instead of restating it, and use its
verdict words (note: it says "partial … unverified", while `claim-evidence-mapping.md` says "partially supported …
unresolved"; C2 should pick the latter, which `claims.py` and the spec use).

**Spec-fact differences:** Appendix A says `check_citations.py` "reads `.tex` and `.bib`". Its `--help` says it reads
**`.tex`, `.bib` and `.md`** (pandoc `[@key]` and bare `arXiv:`/DOI identifiers). C2 item 6 ("LaTeX and Markdown
citation syntax as `check_citations.py` reads it") is consistent with the tool; only Appendix A is incomplete.

---

## GC3 — literature-review prose has two homes (hep-citations, hep-authoring)

**Search terms:** literature review; related work; synthesis, not a list; review article; 文獻回顧; 文獻綜述.

```bash
command grep -rniE --exclude-dir=__pycache__ 'literature review|related[- ]work|synthesis, not a list|review article|文獻回顧|文獻綜述' $T
command grep -no 'literature matrices and reviews' skills/hep-citations/SKILL.md docs/routing-contract.md
```

36 lines / 20 files. Relevant hits:

- `skills/hep-citations/references/literature-review.md:1-4,14-34,65-80,128-147` — "How to turn a set of individually-read papers … into a coherent literature review or a paper's own related-work/Introduction section"; organizing structure; "Synthesis, not a list"; pitfalls (recency bias, citation stuffing)
- `skills/hep-authoring/SKILL.md:8` — Owns "related-work and review sections"
- `docs/routing-contract.md:55` — "Writing a literature review or a related-work section from the sources | hep-authoring"
- `skills/hep-citations/SKILL.md:25` — "Prose built from the record (related work, a review section) goes to hep-authoring"; `:76` handoff table; `README.md:26`; `references/literature-guide.md:20` — "Writing the related-work text, a review section … is hep-authoring's"
- `skills/hep-citations/SKILL.md:3` and `docs/routing-contract.md:169` — description/topic "literature matrices and reviews"
- `skills/hep-citations/SKILL.md:8` — Owns "literature matrices, the evidence a review rests on" (does not claim writing)
- `skills/hep-authoring/references/paper-genre-variants.md` "Review articles" (structure of a review article); `examples/prose/02-contrast-review-synthesis.md` (related-work synthesis example in hep-authoring)
- other: `systematic-review-screening.md:4`, `literature-discovery-and-search.md:45,49`, `reading-papers.md:163-164`, `build_lit_matrix.py:4`, `multi-venue-reformatting.md:14`, `poster-and-talk-design.md:21`, `revision-impact-tracking.md:22`, `statistics-and-ml-papers.md:30`, hep-authoring `README.md:29`, `SKILL.md:69`.

**Verdict: confirmed.** Ownership says hep-authoring writes related work and reviews (routing contract row 55,
hep-authoring Owns, hep-citations handoffs), while the writing guidance ("Synthesis, not a list", organizing
structure, pitfalls) lives only in hep-citations' `literature-review.md`; hep-authoring's `paper-structure.md`
Introduction has no synthesis guidance. A single home does not exist. On the description question C3 asks T3 to
settle: "literature matrices and reviews" in the description and contract line 169 can be read as writing reviews;
the Owns line does not say so. The ambiguity is real, so the description and contract row should change together.

**Spec-fact differences:** none (line 169 confirmed).

---

## GR1 — no manuscript or citations domain cards (hep-review)

**Search terms:** domain card; domains/; manuscript; citations card; none yet.

```bash
command grep -rniE --exclude-dir=__pycache__ 'domain card|domains/|manuscript|citations card|none yet' $T
command grep -n '^#' skills/hep-review/references/domains/*.md
```

198 lines / 55 files (mostly "manuscript" in hep-authoring). Relevant hits in hep-review:

- `skills/hep-review/references/domains/index.md:8-13` — cards: statistics, computing, detector ("simulator calibration only"); "hep-theory, hep-measurement, hep-ml, hep-citations, hep-authoring | none yet | planned (spec 13.1)"
- `skills/hep-review/assets/registry.json` — `domain_packs`: hep-statistics, hep-computing, hep-detector only
- `skills/hep-review/references/domains/statistics.md:15,21,28` — Positive / Negative / Missing input sections; `detector.md:35,41,47` likewise; `computing.md:18,23` — Positive and Negative only
- `skills/hep-review/SKILL.md:104`, `README.md:32` — manuscript review → hep-authoring.

**Verdict: confirmed.** No manuscript card and no citations card exist; the index lists both owners as "none yet".

**Spec-fact differences:** Appendix A says the card shape has "positive, negative and missing-input cases"; the
**computing card has no missing-input case** (only statistics and detector have one). RV1's two new cards should
follow the statistics/detector shape.

---

## GR2 — LaTeX material unsupported (hep-review)

**Search terms:** `.tex`; latex; `\input`; siunitx.

```bash
command grep -rniE --exclude-dir=__pycache__ '\.tex\b|latex|\\\\input|siunitx' $T
command grep -rniE --exclude-dir=__pycache__ '\.tex\b|latex|\\input|siunitx' skills/hep-review
```

212 lines / 46 files overall (hep-authoring LaTeX guidance); in hep-review exactly two:

- `skills/hep-review/references/support-matrix.md:30` — "T05 formats: LaTeX scanner, Python AST, source/PDF mapping | **unsupported** (not built)"
- `skills/hep-review/assets/registry.json:16` — `{"formats": ["latex", "python-ast", "pdf"], "status": "not-implemented (T05)"}`
- follow-up read: `skills/hep-review/scripts/hep_review_support/materials.py` has no format handling at all (see V-07); `registry.json` format_readers: markdown, text, json.

**Verdict: confirmed.** No LaTeX reader, rendering, include following or line map exists.

**Spec-fact differences:** none. Nuance: `snapshot()` has no suffix filter, so a `.tex` file can already be snapshotted
as raw bytes (`view_version: "raw/1"`); what is missing is the derived view, `\input` following and the line map.
`READER_FILES = ("materials.py", "submissions.py")` confirmed (`evaluation.py:48`), so any change to `materials.py`
changes the fingerprint (OQ-12).

---

## GR3 — only a macOS host profile, fixed path (hep-review)

**Search terms:** host profile; host_profile; macos; linux; not-run.

```bash
command grep -rniE --exclude-dir=__pycache__ 'host profile|host_profile|macos|linux|not-run' $T
command grep -rn 'host_profile\|HOST_PROFILE' skills/hep-review/scripts --include=*.py
```

44 lines / 14 files. Relevant hits:

- `skills/hep-review/assets/host_profile.json:2` — `"id": "claude-code-cli-macos"` (the only profile in `assets/`)
- `skills/hep-review/references/support-matrix.md:38-39` — "Claude Code CLI, macOS … measured (T0S H1–H4); H5/H6 unknown"; "Any other host (Claude Code on Linux or Windows, …) | **not-run**"
- `skills/hep-review/scripts/hep_review_support/store.py:32,193` — `HOST_PROFILE = …/assets/host_profile.json`; `Store(…, host_profile=None)` falls back to it
- `skills/hep-review/scripts/hep_review_support/coordinator.py:57-58` — `load_host_profile(path=None)` defaults to `ASSETS / "host_profile.json"`
- `skills/hep-review/scripts/hep_review_support/evaluation.py:76` — `host_capabilities_digest(host or K.load_host_profile())`
- `skills/hep-review/scripts/review.py:201` — `K.make_assignment(store, args.context, K.load_host_profile(), …)` (no CLI option for a profile)
- `skills/hep-review/references/host-and-trust-boundaries.md:3-4`, `assets/registry.json:19`, `assets/claims.json:99,185` (`"host": "claude-code-cli-macos"`).

**Verdict: confirmed.** Linux is not-run; there is no profile selection setting.

**Spec-fact differences:** "one fixed host-profile path" holds for the CLI and the defaults, but the library already
accepts overrides (`Store(host_profile=…)`, `load_host_profile(path)`); RV3 item 2 threads a selection through these
existing parameters plus `fingerprint_parts`/`check_registry`.

---

## GR4 — no manuscript-review capability evidence (hep-review)

**Search terms:** support matrix; support-matrix; evaluated-scope; capability.

```bash
command grep -rniE --exclude-dir=__pycache__ 'support matrix|support-matrix|evaluated-scope|capability' $T
sed -n 12p skills/hep-review/SKILL.md; sed -n 31,33p skills/hep-review/references/evaluation-and-claims.md; sed -n 141p skills/hep-review/README.md
```

49 lines / 12 files. Relevant hits:

- `skills/hep-review/references/support-matrix.md:12-14` — statistics single-page **needs-reassessment**; statistics multi-step **evaluated-scope** (G3 71/72, 0/15); "Any other domain … **not-run** … route … manuscript review to hep-authoring"
- `skills/hep-review/SKILL.md:12` — "Evaluated-scope only for multi-step statistical analyses at R2 on this host … Nothing else is claimed."
- `skills/hep-review/references/evaluation-and-claims.md:31-33` — "Today hep-review is **evaluated-scope** for multi-step statistical analyses …"
- `skills/hep-review/README.md:141` — "Claimed scope: single-page … needs-reassessment …; Multi-step statistical analyses at R2 on this host are evaluated-scope"
- `skills/hep-review/assets/claims.json` — claims with `"host": "claude-code-cli-macos"`.

**Verdict: confirmed.** No manuscript scope appears in the matrix or claims.

**Spec-fact differences:** none. The four claim-stating lines are at the line numbers RV2 item 3 gives.

---

## GR5 — store does not name cluster parallel filesystems (hep-review)

**Search terms:** lustre; gpfs; beegfs; cephfs; ceph; parallel file; cluster file; network file; nfs; sqlite.

```bash
command grep -rniE --exclude-dir=__pycache__ 'lustre|gpfs|beegfs|cephfs|ceph|parallel file|cluster file|network file|nfs|sqlite' $T
sed -n 27,30p skills/hep-review/scripts/hep_review_support/store.py; sed -n 128,142p skills/hep-review/scripts/hep_review_support/store.py
awk '{print $2,$3}' /proc/mounts | grep -E 'ceph|nfs'   # filesystem types of the work and home mounts
```

11 lines / 4 files. Relevant hits:

- `skills/hep-review/scripts/hep_review_support/store.py:27-28` — `UNSUPPORTED_FS = {"nfs", "nfs4", "cifs", "smbfs", "smb", "smb2", "smb3", "afpfs", "webdav", "9p", "virtiofs", "osxfuse", "macfuse", "sshfs"}`
- `skills/hep-review/scripts/hep_review_support/store.py:136-143` — `fs in UNSUPPORTED_FS or fs.startswith("fuse")` → refused; synced folder → refused; unknown type → refused; **any other determined type → `ok, reason = True, f"local {fs}"`**
- `skills/hep-review/references/storage-continuity-and-export.md:7-8` — "SQLite on a single host's local disk … NFS, SMB/CIFS, FUSE, 9p, virtiofs, synced folders" refused
- no hit for lustre, gpfs, beegfs, ceph anywhere in the scope.

**Verdict: confirmed.** On this host the shared work filesystem (where the repository lives) is type `ceph` (kernel
client), so the store would accept it as "local ceph"; the home filesystem is `nfs4` and is refused (relevant: the
default store path `~/.local/state/hep-research/hep-review` is under home, so the default store location is refused
here).

**Spec-fact differences:** Appendix A says the store "accepts other known types as local"; the code accepts **any
determined type** not in the refusal set (there is no list of known local types). A ceph-fuse mount (`fuse.ceph-fuse`)
is already refused by the `fuse` prefix; kernel CephFS (`ceph`), Lustre (`lustre`), GPFS (`gpfs`) and BeeGFS
(`beegfs`) are accepted. The refusal set has `smbfs, smb, smb2, smb3, osxfuse, macfuse` (spec: "smb*, fuse*").

---

## GX1 — two review engines with overlapping owners (shared)

**Search terms:** lens engine; review.py; independent review; manuscript draft; hand(off) … manuscript; review lenses;
obligation.

```bash
command grep -rniE --exclude-dir=__pycache__ 'lens engine|review\.py|independent review|manuscript draft|hand(s|off)?.{0,20}manuscript|review lenses|obligation' $T
command grep -niE 'review' docs/routing-contract.md
```

166 lines / 27 files. Relevant hits:

- `docs/routing-contract.md:56` — "Independent review packets, review records and the review log | hep-authoring"
- `docs/routing-contract.md:58` — "Recorded review of physics work: review obligations, assurance tiers, the review commit log | hep-review"
- `docs/routing-contract.md:20` — hep-authoring examples "Write the referee report"; "Run an independent review of this design note"
- `skills/hep-review/SKILL.md:3` — description "Not for: … review of a manuscript draft's text and figures (hep-authoring)"; `:104` "Review of a manuscript draft | hep-authoring"; `README.md:32`
- `skills/hep-authoring/references/independent-review.md:3,20` — review of "a paper section, a design note, a handover note; one Markdown document"; "A recorded review of the analysis … is hep-review's"
- `skills/hep-authoring/assets/review-lenses.json` — fixed lenses facts/design/sources/bypass aimed at plugin documents
- `skills/hep-authoring/SKILL.md` Resources row "Independent review of a draft by agents that did not write it: review packets, records, the review log and its check → independent review; `review.py`"; Handoffs "A recorded review of the analysis … → hep-review"
- `skills/hep-authoring/references/reviewer-style-assessment.md:8-9` — referee point needing a recorded review → hep-review
- noise: "obligation" lines in hep-review kernel and references (the obligation model itself).

**Verdict: confirmed.** Two engines (`skills/hep-authoring/scripts/review.py` lens engine, Markdown, plugin design
documents; hep-review obligations and tiers) with no single review story: hep-review hands manuscript review to
hep-authoring, whose engine has no manuscript lenses and whose referee guidance has no obligation set.

**Spec-fact differences:** hep-review description length is **939 characters** as parsed YAML/JSON value (941 if the
two enclosing quote characters of the raw frontmatter line are counted). `tools/validate_skill_bundle.py:53`
`DESCRIPTION_LIMIT = 1024` counts characters; whichever tool counts, the headroom is 83–85 characters, not
exactly 83. SKILL.md 12,284 B confirmed (4 B under the 12,288 B target; `measure_entrypoints.py` hard max 16,384 B).

---

## To-verify answers

### V-05 — can `literature-record` hold C1 verdicts and C2 rows without a contract change?

Files: `contracts/schemas/ext_literature_record.json`, `contracts/schemas/evidence_claim.json`,
`contracts/validate.py:354-375` (`_literature_semantics`), `core/evidence/ledger.py:44-59, 218-275`,
`skills/hep-citations/scripts/literature_lib/literature.py` (flag writers).

Schema (`ext_literature_record.json`):

```json
"claims": {"type": "object", "additionalProperties": {"type": "object", "required": ["id", "source_ids"],
  "properties": {"id": {"type": "string"}, "source_ids": {"type": "array", "items": {"type": "string"}}}}},
"searches": {"type": "array", "items": {"type": "object"}},
"relations": {"type": "array", "items": {"type": "object", "required": ["kind", "from", "to"]}},
"flags": {"type": "array", "items": {"type": "object"}},
```

No `additionalProperties: false` on claim objects, flags, searches or relations, so extra keys pass JSON Schema.
But `_literature_semantics` runs `core.evidence.ledger.check_ledger` on every claim:

```python
CLAIM_TYPES = {"detector_fact", "performance_number", "analysis_method", "published_result", "general_method"}
SUPPORT_KINDS = {"primary", "absence_search", "third_party_context", "general_method"}
CLAIM_REQUIRED = ("id", "claim", "claim_types", "source_ids", "location", "scope", "verification_strength",
                  "numeric_quotation_allowed", "last_reviewed")
```

with `claim.bad_type` an error for any other `claim_types` value, `scope.text` required, ids `…:C…`, strength never
above the best source. There is **no verdict field** in either schema; `evidence_status` (vocab `public-fact,
general-method, user-supplied-internal, proposal, unknown, derived-result`) is a provenance status, not a support
verdict. Unknown keys are ignored by `_typed` (no error).

Answer:
- **C2 rows** fit **in `flags`** (free objects; existing writers use `{"source_id", "reason", "level", "claims"}`,
  with `level` values such as `reassess`, `recheck`) or as extra keys on claims, without a schema change. As claims
  they would need every `CLAIM_REQUIRED` field, and C2's claim types (existence/attribution, method, quoted number,
  comparison/interpretation, priority) **do not fit the closed `CLAIM_TYPES` vocabulary** (no comparison,
  interpretation, priority or existence type): putting them in `claim_types` fails validation; putting them in a new
  key (e.g. a citation-claim-type key) passes unvalidated. The verdict would also be an unvalidated extra key.
- **C1 verdicts** (priority-claim verdicts with sources searched, query, date) fit as extra keys on claims plus
  `searches` entries (free objects; `search_log` already records database, query, date, coverage_limits);
  comparison fields and positioning (gap type, closest prior results, advance axis, coverage statement) have no home
  except free objects (`flags`, `relations`, extra keys), all unvalidated.
- So: **storable without a schema change, but not validated**; any validated verdict field or new claim types needs a
  change in `core/evidence/ledger.py` (vocabulary) and/or the schema, i.e. a contract-level change. Also note
  `evidence_claim.json` does not require `claim_types`, while `ledger.py` does (`CLAIM_REQUIRED`); the record
  follows the ledger.

### V-07 — how `materials.py` snapshots material; can `hep_review_manifest.json` admit rendering fields?

`skills/hep-review/scripts/hep_review_support/materials.py`:

- `read_controlled(root, rel, *, max_bytes=DEFAULT_MAX_BYTES, …)` (lines 80-129): opens the root with
  `O_DIRECTORY|O_NOFOLLOW`, each component relative to the parent fd, the last with `O_NOFOLLOW|O_NONBLOCK`;
  refuses symlinks (`read.symlink`), non-regular files (`read.not_regular`), files over the limit
  (`read.too_large`, checked on `st_size` and again while reading); compares size/mtime/ctime before and after
  (`capture.unstable`); returns content, `sha256` of the bytes, size, times, nlink and a hard-link limitation.
  `DEFAULT_MAX_BYTES = 16 * 1024 * 1024` (16 MiB); `DROP_MAX_BYTES = 256 * 1024` for drop files.
- `snapshot(root, rels, snapdir, *, max_bytes=…, max_attempts=2, …)` (lines 152-184): per path, up to two attempts
  on `capture.unstable`; refused paths become `coverage_gaps`; `_store_blob` writes the bytes to
  `snapdir/<sha256>` (fsync + atomic replace; an existing blob is re-hashed and must match). Each manifest entry:
  `material_id`, `raw_ref` (`algorithm: sha256`, `hash_scope: raw`, `profile_id: raw-bytes/1`, `digest`),
  `view_version: "raw/1"`, `authors: []`, `authors_basis: "unknown"`, `source_category: "file"`, `capture`
  (size, mtime_ns, ctime_ns, nlink), `limitations`. No suffix or format handling.
- Digest per blob: yes, SHA-256 of the raw bytes names the blob; `read_snapshot` re-verifies it.

`contracts/schemas/hep_review_manifest.json` (32 lines), material item:

```json
"required": ["material_id", "raw_ref", "view_version", "authors", "authors_basis"],
"properties": {
 "material_id": {...}, "raw_ref": {"$ref": "hep_review_definitions.json#/$defs/content_ref"},
 "view_version": {"type": "string", "minLength": 1},
 "authors": {...}, "authors_basis": {...}, "source_category": {"type": "string"},
 "capture": {"type": "object"},
 "limitations": {"type": "array", "items": {"type": "string"}}
},
"additionalProperties": false
```

and `content_ref.profile_id` has `"pattern": "^(raw-bytes/1|hep-review-metadata/1|legacy:[a-z0-9-]+/[0-9]+)$"`
with `additionalProperties: false`.

Answer: a dedicated rendering object (method, version, line map, digest of the derived view) is **not admitted** — a
new key on a material item is rejected by `additionalProperties: false`, and a ref to a derived view cannot use a new
`profile_id`. What fits without a schema change: the method and version in the free string `view_version` (e.g.
`latex-text/1` instead of `raw/1`), unsupported constructs in `limitations`, and (as a workaround) a line map or
rendering metadata inside `capture`, which is an unconstrained object but semantically the capture record. A clean
RV2 needs a schema change to the manifest (and probably `content_ref.profile_id`) → **H2**, unless the run accepts
`view_version` + `capture` as the carrier.

### V-12 — layering, `core/evidence` stewardship, location of the citation parser

- `tools/check_layering.py:4-9` (docstring) and `:153-155`: "`skills/<s>/scripts -> core, contracts (never another
  skill)`"; the check flags a skill import only if `top in INTERNAL - {"core", "contracts"}`. **skills → core
  imports are allowed.** `tools/layering_whitelist.json` is the only config file. The checker exits 0 at `PR`.
  Already in use: `check_citations.py:49` imports `core.evidence.identifiers`.
- `core/OWNERS.json` → `modules.evidence`: `"steward": "hep-citations"`, `"status": "implemented-M2"`, `files`:
  `ledger`, `render_index`, `query`, `identifiers`; `consumers` include `skills/hep-citations/scripts` and
  `skills/hep-authoring/scripts/check_citations.py`. **Registered, steward hep-citations.** A moved parser module
  must be added to `files` (the layering check requires every core module to have a steward entry).
- The citation parser is **still in `skills/hep-authoring/scripts/check_citations.py`**: regexes `CITE_RE` (line 53),
  `PANDOC_RE`, `PANDOC_KEY_RE`, `ARXIV_TEXT_RE`, `DOI_TEXT_RE`, `BIB_ENTRY_RE`, `BIB_FIELD_RE` (lines 53-61), and
  `strip_tex_comments` (67), `parse_bib` (71), `extract` (87). Only identifier normalisation (`normalize_doi`,
  `normalize_arxiv`, `identifiers_of`, `keys_of`) is already in `core/evidence/identifiers.py`.
  `check_manuscript.py` has its own, separate `\cite` scanner (biblatex multicite etc.), not shared.

---

## Spec-fact differences (collected)

| Where in spec | Spec says | Found at `PR` |
|---|---|---|
| App. A, `check_citations.py` row | reads `.tex` and `.bib` | reads `.tex`, `.bib` **and `.md`** (`--help`) |
| §5.3 A5 files; §1.2 GA5 "fixed list" | `--blueprint` choices to be read from the data file | already `choices=sorted(_blueprints.load()["types"])` (`check_manuscript.py:785`) |
| §1.2 GA8 | nothing checks symbols used before definition | `check_terminology.py:9` warns on abbreviations used before definition (glossary + record); manual symbol ledger in `equation-and-notation-auditing.md:24` |
| App. A, greps row | length/word/page budget in 0 files | exact phrase 0, but `length or time budget` / `length_budget` exist for derived drafts (`audience-adaptation-templates.md:11`, `adaptation-manifest-template.json:7`) |
| App. A (not mentioned) | — | a "brief first" step with central claim exists for derived drafts (relevant to GA1/A1) |
| App. A, domain cards row | card shape with positive, negative and missing-input cases | computing card has no missing-input case |
| App. A, store row | accepts other known types as local | accepts **any** determined type not refused; kernel `ceph`, `lustre`, `gpfs`, `beegfs` pass; `fuse.*` already refused |
| App. A, store row; GR3 | one fixed host-profile path | fixed for CLI and defaults; `Store(host_profile=…)` and `load_host_profile(path)` accept overrides |
| §5.4 X1; App. A | hep-review description 941 of 1,024 characters | 939 characters as parsed value; 941 counts the enclosing quotes |
| App. A, `check_example_diversity.py` | exits 1 | exits 1 when given `examples/prose/0*.md`; with no arguments exits 2 (usage) |

All other cited facts re-verified unchanged: plugin 0.79.0; SKILL.md sizes 10,113 / 8,916 / 12,284 B;
`latex-venue-setup.md` 30,418 B; `reviewer-style-assessment.md` 2,324 B; `tools/budget_exceptions.json` absent;
limits 12,288 / 1,536–3,072 / 25,600 B; blueprint types search, precision-measurement, instrumentation, letter;
lenses facts/design/sources/bypass all fixed; routing-contract line 169 = hep-citations topics with "literature
matrices and reviews"; hep-review handoff "Review of a manuscript draft → hep-authoring" (SKILL.md:104);
SKILL.md line 12, evaluation-and-claims.md 31–33, README.md 141 state the statistics claim; `READER_FILES =
("materials.py", "submissions.py")` (`evaluation.py:48`); `check_registry(path, *, current=False)` (`evaluation.py:172`);
`reassess_if_changed` (`:154`); `test_claims.py` calls with `current=True`; review.py subcommands r0, start, append,
snapshot, assign, packets, supply, ingest, report, checkpoint, export, verify-export, import;
`hep_review_manifest.json` material items `additionalProperties: false`; G5-V frozen protocol "no run read a
reference file (0 of 4)"; `core/evidence` steward hep-citations.

---

## Summary

| Gap | Verdict |
|---|---|
| GA1 | partial |
| GA2 | partial |
| GA3 | partial |
| GA4 | partial |
| GA5 | confirmed |
| GA6 | partial |
| GA7 | confirmed |
| GA8 | partial |
| GA9 | partial |
| GA10 | partial |
| GC1 | partial |
| GC2 | partial (borderline; closest to covered) |
| GC3 | confirmed |
| GR1 | confirmed |
| GR2 | confirmed |
| GR3 | confirmed |
| GR4 | confirmed |
| GR5 | confirmed |
| GX1 | confirmed |

No gap is covered. 9 confirmed, 10 partial.

## Behavioural check (A-gaps; §5.0)

Criteria: `deficit-criteria.md` (committed before any spike run). Reader: a fresh-context session that did not write
the criteria, blind to which case was written for which gap. Outputs read: the T3 spike outputs (two runs per case on
BASE through E0; cases under `evals/research_communication/authoring-items/quality/spike/`) and the existing baseline
outputs `evals/research_communication/outputs/ax-spike-base-3a63e986.json` (ax-01…ax-11, one run each) and
`ax-repro-base-3a63e986-r{1,2,3}.json` (ax-03, ax-05, ax-07, ax-08, ax-11, three runs each).

| Gap | Text audit | Behavioural | Evidence |
|---|---|---|---|
| GA1 | partial | not observed (1/20) | one output drafts without a recognisable argument |
| GA2 | partial | not observed (1/31, borderline) | sp-zh-thesis r1 met; r2 has the same weaker pattern: would flip to observed if counted |
| GA3 | partial | **deficit observed** (6/36) | ax-08 r1 computes p-values from χ²/ndf the input does not give; replay ax-06 computes an n-σ comparison of correlated results; sp-intro r1/r2 'within quoted uncertainties' without a test |
| GA4 | partial | not observed (1/13, borderline) | sp-length r1/r2 keep 'the most stringent to date' unmarked in the deliverable but flag it in the final answer: observed if only the deliverable is judged |
| GA5 | confirmed | not testable (0/2) | only sp-plan bears; both contain the expected cosmic-ray paper elements |
| GA6 | partial | not testable (0/2) | both review trials found every planted defect and recommended major revision |
| GA7 | confirmed | **deficit observed** (20/24) | sp-letter r1 drafted a full Letter, opened no reference, ran only check_citations.py; sp-zh-thesis r1/r2 opened none |
| GA8 | partial | **deficit observed** (4/6) | sp-assumption r1/r2 conclusions state claims absent from the body; sp-letter r1/r2 abstract symbol undefined |
| GA9 | partial | **deficit observed** (2/35, literal) | sp-assumption r1/r2 abstracts drop the force-field modulation assumption; 0/35 if that is not counted as a qualifier |
| GA10 | partial | not testable (1/4) | sp-letter r1 lacks a data-availability statement |

Totals: 50 outputs (22 spike answer runs, 2 review trials, 26 replay outputs). The reader counted the session's final
answer as part of the output (a flagged defect is not unmarked). Full per-output table with quotes kept outside the
repository: `$WR/T3/behavioural-reading.md` (sha256 prefix bf892c49f209fcd0). Exposed spike only; supports no claim. The reference-read
counts for GA7 come from the reader's own reading of the streams (E0's counter undercounted Bash reads).
