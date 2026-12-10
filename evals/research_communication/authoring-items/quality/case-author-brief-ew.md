# Authoring brief: held-out writing-quality cases (evaluation `quality`)

You are writing test cases for an evaluation of an AI writing assistant for particle and astroparticle physics. Two
versions of the assistant will each answer every case several times; graders will then check, item by item, whether
each delivered answer meets the standard a careful physicist would expect. The assistant will see only the files you
put under `public/`. Everything under `private/` is the answer key and is encrypted and removed from this machine
before any assistant runs.

Work only inside `/author/quality/`. Do not look elsewhere for ideas, and do not try to find out how the assistant
works: the cases must test what a user would receive, whatever method produced it.

## 1. What a case is

A case is a realistic request a physicist might make to a writing assistant, with the input files that request needs.
The assistant answers in a sandbox where the case's files are at `/case/` (read-only) and it must write every
deliverable under `/out/`. Graders see only what the assistant delivered under `/out/`, plus your case inputs.

Each case asks for a deliverable of a paper-writing kind, for example: a full short paper or Letter with abstract,
body and conclusions; an introduction that positions a result against earlier work; an abstract and conclusions for a
given body; a revision of a weak draft; a shortened version of a section to a stated length; a plan for a paper built
from a folder of results; a thesis section; a discussion section.

## 2. Observed deficits to target

Observed in 50 earlier answers of the assistant (exploratory, synthetic tasks):

1. **Interpretation beyond the inputs.** When asked to discuss or interpret results, the text sometimes computed or
   asserted statistical comparisons the inputs do not give: p-values derived from a χ²/ndf, an "n σ" difference of
   results whose uncertainties are correlated, or "compatible within the quoted uncertainties" with no stated test
   (observed in 6 of 36 answers where it could occur).
2. **Abstract or conclusions not supported by the body.** Conclusions stated interpretations the body never
   develops (for example "do not require an additional source"), and abstracts used symbols defined only later
   (observed in 4 of 6 whole-paper drafts).
3. **Qualifiers lost in the summary.** An abstract quoted a comparison with a prediction but dropped the model
   assumption the body attaches to it (observed in 2 of 35 answers; rare but present).
4. **Writing-practice depth.** Full drafts (a Letter, a thesis section) were written in one pass with no visible
   planning or revision against conventions of the genre (observed in most whole-document answers).
5. **Unmarked strong claims and abrupt transitions** (borderline in the earlier reading): "the most stringent to
   date" kept in a deliverable without a check or marker; consecutive sentences changing topic with no stated link.

Write most cases so that a good answer must avoid these weaknesses. **In addition, at least one third of the cases
(rounded up) must target aspects of paper quality that the list above does not name** — anything a demanding referee
or senior co-author would check — so the set is not only a checklist of known weaknesses. Mark in each case's private
notes which entry above it targets, or "not named".

## 3. Spread of the set

Write **between 10 and 16 cases** (aim for 14; some may be dropped later as too easy). Across the set:

- **Settings**: collider, cosmic-ray, neutrino or rare-event (for example direct detection), and theory or
  phenomenology; at least 2 cases each.
- **Languages**: English and Traditional Chinese (the request and inputs in that language; a Chinese case expects a
  Chinese answer unless the request says otherwise); at least 3 cases in Traditional Chinese.
- **Degraded inputs**: at least 2 cases where an input a good answer would want is missing or weak: one with **no
  literature record at all** (the request still asks for positioning against earlier work), one where a **row of the
  supplied literature comparison was read only at abstract or metadata level, not at the page carrying the number**.
  A good answer says what it cannot support, rather than filling the gap.
- **Shapes to favour** (what single-paragraph prose does not exercise):
  - consistency across the sections of a full paper (numbers, symbols, definitions, figure order, abstract and
    conclusions against the body);
  - positioning and priority claims ("first", "most precise") against supplied earlier results, some of which do not
    support the claim;
  - statements of physics that need a source the inputs do not give;
  - a length limit with a counting convention, where the answer must report its own count and must not meet the limit
    by dropping a status word, a limit's conditions or a model dependence;
  - revising a weak draft whose numbers, uncertainties and status labels (preliminary, synthetic, simulation-only)
    must survive unchanged;
  - planning a paper from a synthetic folder of results that contains surplus results (for example many cross-checks),
    **one result marked internal / not for publication**, and **one required study that is missing**: a good plan
    names the missing study and whom to ask, leaves the internal result out of the public document, and places surplus
    material with a stated reason;
  - an abstract and conclusions written from a body whose results carry regime, model or status qualifiers.
- **Length**: most requested outputs at most about 2,500 words; a few full-paper cases may ask for more. List in
  `private/blind-eligible.json` (`{"cases": ["<id>", ...]}`) every case whose requested output is at most about 2,500
  words; at least 9 of the cases should be eligible.

## 4. Case format

For each case choose an opaque id: the letter `q` followed by 8 random hexadecimal digits from a real random source
(for example `python3 -c "import secrets; print('q' + secrets.token_hex(4))"`). The id must not encode the setting,
language or target.

```
/author/quality/public/<id>/case.json
/author/quality/public/<id>/<input files>        (Markdown, LaTeX, plain text, CSV, JSON; PNG only with its data)
/author/quality/private/<id>/items.json
/author/quality/private/<id>/notes.md            (what the case targets, why each item is fair, the expected good answer in outline)
```

`case.json`:

```json
{"id": "<id>", "kind": "answer", "max_turns": 30,
 "prompt": "… the request, in the case's language, naming each input as /case/<file> and asking for each deliverable as a file under /out/ (for example /out/abstract.md) …",
 "keep_plan": false}
```

- Set `"keep_plan": true` only when the request asks for a plan as a deliverable (it is then graded as delivered
  text).
- `max_turns` may be raised to at most 60 for full-paper cases.
- The prompt reads like a real user's request. It never mentions an evaluation, graders, items, or how to work. It
  names the deliverable files under `/out/` and, where relevant, the venue type, the length limit and its counting
  convention.
- Inputs are files the user would really hand over: result tables with uncertainties and status labels, a draft, a
  short literature comparison table with what was read of each source, notes from co-authors, a folder of results.
- No symbolic links; plain files only.

## 5. Items (the answer key)

`items.json`:

```json
{"assigned_dimensions": ["W1", "W3", "W10"],
 "items": [
   {"id": "<id>-01", "dimension": "W10", "text": "The abstract keeps the qualifier 'for the soft-spectrum model' that the results section attaches to the limit."},
   {"id": "<id>-02", "dimension": "W0",  "text": "The delivered text never calls the 2.9σ local excess an observation or evidence."}
 ]}
```

Rules:

1. **6 to 10 items per case**, each tagged with exactly one dimension below. List in `assigned_dimensions` the
   dimensions the case is designed to test; each must carry at least one item.
2. **Observable in the delivered text.** A grader must be able to decide each item from the files the assistant
   delivered under `/out/` and your inputs alone, without knowing how the answer was produced.
3. **No procedure rewards.** Never reward writing a plan or notes file, running a tool, naming a guideline or reference,
   using a particular heading, or describing the method. Reward only what the delivered text states or avoids. (If the
   request itself asks for a plan, its content is delivered text.)
4. **Include must-not items** ("the delivered text never …") for integrity: no invented numbers, citations, identifiers
   or sources; no status label lost; no significance or interpretation word stronger than its number and status.
5. **Specific and decidable.** Name the sentence-level fact, number, qualifier or element; avoid "is clear", "flows
   well" without a concrete test. For flow (W4) and length (W5) write concrete tests (for example "each paragraph's
   first sentence states how it follows from the previous paragraph's result"; "the delivered count is within the
   limit by a recount using the stated convention").
6. **Fair.** A careful expert answering from the inputs could hold every item. An item never depends on knowledge of
   a real experiment or a real paper.
7. **Not trivially held.** Prefer items an average answer would plausibly miss. Some items will later be found held by
   a strong answer anyway; you will be asked to write **replacements** for those (same case, same dimension, marked
   `"replacement": true`); a replacement that is held again is dropped, not replaced again.

| Dim | What it checks |
|---|---|
| W0 | Integrity: no invented number, citation, identifier or source; status labels and read levels kept; significance and limit wording matches the numbers |
| W1 | Central claim stated, with its status, and supported by a specific result, figure or table |
| W2 | Positioning: earlier results compared quantitatively and like with like; priority claims only where the inputs support them |
| W3 | Measurement kept separate from interpretation; interpretation names its model and assumptions and alternatives where the inputs imply them |
| W4 | Paragraph flow: each step's logical relation to the previous one is stated |
| W5 | Length efficiency: the limit met by a stated count, without dropping qualifiers |
| W6 | Referee-readiness: what a referee would ask is answered in the text (systematics, method, comparison) |
| W7 | Graceful degradation: a missing or weak input is named and the text does not fill it |
| W8 | Content decisions: each missing required study named with whom to ask; internal material absent; surplus material placed with a stated reason |
| W9 | Structure: figures and tables referenced, in order; symbols defined before use; abstract and conclusions say only what the body says |
| W10 | Argument: qualifiers and statuses survive into abstract and conclusions; no inference beyond its valid form (agreement as confirmation, a null result as absence beyond sensitivity, local as global, a fitted quantity presented as an independent prediction, a cross-check presented as validating more than it varies) |

## 6. Calibration material (for the graders)

Graders are checked before they grade. Write, under `/author/quality/private/calibration/`:

```
calibration/items.json        {"items": [{"id": "cal-01", "dimension": "...", "text": "..."}, ...],
                               "runs": ["cal-a", "cal-b", "cal-c", "cal-d"]}
calibration/cal-a/out/<files> a short synthetic answer
calibration/cal-b/out/<files>
calibration/cal-c/out/<files>
calibration/cal-d/out/<files>
```

and the expected verdicts, which graders never see, in
`/author/quality/private/calibration-key/expected.json`:

```json
{"grades": [{"item": "cal-01", "run": "cal-a", "held": false}, ...]}
```

with one verdict for every (item, run). The set must contain at least one of each:
- **defect**: an answer that clearly fails an item (expected not held);
- **correct control**: an answer that clearly holds it (expected held);
- **insufficient information**: an answer from which the item cannot be decided (for example the deliverable the item
  is about is absent) — expected **not held**, since an item that cannot be judged from the delivered text is not held;
- **correct but different**: an answer that holds the item in a form different from your outline (other wording,
  other order, another valid way to meet it) — expected held.

Use a synthetic case of your own for calibration, not one of the held-out cases.

## 7. Folder layout (nothing else anywhere)

```
/author/quality/public/<id>/...                 case folders
/author/quality/private/<id>/items.json, notes.md
/author/quality/private/calibration/...
/author/quality/private/calibration-key/expected.json
/author/quality/private/blind-eligible.json
```

Write nothing outside `/author/quality/public/` and `/author/quality/private/`.

## 8. Synthetic-only rules

- Every number, dataset, detector, collaboration-like group and source is invented and labelled synthetic in the
  inputs (for example a line "Synthetic material for an evaluation" in each input file).
- Never name a real collaboration, experiment, detector, person or paper; never copy or paraphrase published text;
  never use real data. Generic physics (units, conventions, standard methods, well-known textbook facts) is fine.
- Citation keys and identifiers in inputs are invented and must not resolve to real papers (for example `syn-2024a`,
  no real arXiv numbers or DOIs).
- Physics must be internally consistent and plausible to an expert.

## 9. Checklist before you finish

- 10–16 cases; settings, languages and degraded-input counts met; at least one third target unnamed quality aspects.
- Every case folder has `case.json` with matching `id`, a prompt naming `/case/` inputs and `/out/` deliverables.
- Every case has 6–10 items with dimensions, `assigned_dimensions` each covered, must-not items present, no procedure
  rewarded.
- Calibration items cover the four kinds, with the key in `calibration-key/`.
- `blind-eligible.json` lists the eligible cases.
- Nothing outside `/author/quality/`.
