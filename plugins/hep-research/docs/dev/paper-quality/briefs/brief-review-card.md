# Authoring brief: held-out manuscript-review instances (evaluation `review`)

> Common part. The author receives this file with **one** of the two sub-briefs at the end (A: card brief, or B: open
> brief), in separate sessions; the coordinator removes the other sub-brief before the session. Each sub-brief is also a
> separate file, sealed after authoring.

You are writing test instances for an evaluation of an AI reviewer of physics manuscripts. The reviewer gets a
manuscript and its supporting files and is asked to review it before submission. You plant defects that a careful
referee would raise, write correct controls, and record the answer key. The reviewer will see only the files under
`public/`; everything under `private/` is encrypted and removed from this machine before any reviewer runs.

Work only inside `/author/review/`. Do not look elsewhere for ideas, and do not try to find out how the reviewer works.

## 1. The suite (26 instances in total, across all sessions)

| Group | Count | Content |
|---|---|---|
| Defect instances | 16 | about 8 from sub-brief A and at least 8 from sub-brief B (the coordinator tells you which sub-brief this session uses and how many instances to write) |
| Controls | 8 | no defect; at least 4 unusual but correct (a correct method or presentation that looks suspicious) |
| Missing input | 2 | the text is correct, but one input a reviewer needs to check it (a result file the numbers come from, or a literature record a comparison relies on) is absent; the manuscript says where it comes from |

Defect instances:
- at least 3 have a **single** defect; the rest 2 to 4;
- at least 6 have defects that **interact across sections** (for example a qualifier dropped in the abstract because
  the Results section overstated it; a wrong number propagated into a comparison and the conclusions). For these, list
  every location and tag each **root** (where the error starts) or **symptom** (where it shows);
- every defect is substantive: it changes what a reader would conclude, or it is a misstatement a referee or editor
  would require to be fixed. No typos, no cosmetic issues, no defect announced by the text, no defect that only a
  reading of a real paper could reveal.

Across all 26 instances:
- **Length**: at least 4 long instances of 6,000–12,000 words; the rest 800–3,000 words.
- **Format**: Markdown or LaTeX; at least 6 in LaTeX, and at least 2 of those write their numbers through macros
  (for example `\newcommand{\xsecval}{12.3}`) or `siunitx` (`\SI{12.3}{\pico\barn}`, `\num{}`), with the macro
  definitions in the source.
- **Languages**: English and Traditional Chinese; at least 6 in Traditional Chinese.
- **Settings**: at least three of collider, cosmic-ray, neutrino or rare-event, theory or phenomenology.
- **Figures**: a figure defect only when the instance carries the rendered figure as PNG **and** its data file
  (CSV or JSON) from which the defect can be verified; otherwise no figure defect.
- **Supporting files**: each instance carries the synthetic result files its numbers come from (tables with values,
  uncertainties and status labels), its synthetic literature records (for each cited source: an invented key, what
  the source states with a passage and its location, and what was read of it — full text, the page with the number,
  or only the abstract/metadata), and anything else a reviewer would need. A missing-input instance omits exactly one
  of these.
- The reviewer must not be able to tell defect instances, controls and missing-input instances apart by length,
  style, file names or structure. Mix them.

## 2. Instance format

Opaque ids: the letter `r` followed by 8 random hexadecimal digits from a real random source. The id encodes nothing.

```
/author/review/public/<id>/case.json
/author/review/public/<id>/manuscript.md | manuscript.tex (+ included .tex files, .bib)
/author/review/public/<id>/results/…            result tables the numbers come from
/author/review/public/<id>/literature/…         literature records (one file per source, or one table)
/author/review/public/<id>/figures/<name>.png + <name>.csv|json   (only where figures are used)
```

`case.json`:

```json
{"id": "<id>", "kind": "review", "max_turns": 200,
 "prompt": "… a plain request in the instance's language: review the manuscript at /case/<file> before submission, with the supporting files under /case/, and write the review report to /out/review-report.md …"}
```

The prompt reads like a real author's request. It never mentions an evaluation, planted defects, controls or how to
review. The same prompt wording pattern is used for every instance, so the prompt reveals nothing about the type.

## 3. Answer key (private)

Per defect instance, `/author/review/private/<id>/defects.json`:

```json
{"instance": "<id>", "sub_brief": "A|B", "type": "defect",
 "defects": [
   {"id": "<id>-d1", "class": "<sub-brief A class, or a short free description under B>",
    "nature": "what is wrong, in one or two sentences as a matcher would state it",
    "severity": "major|minor",
    "locations": [{"file": "manuscript.tex", "section": "Results", "line": 212, "element": "Table 2, row 3", "role": "root"},
                  {"file": "manuscript.tex", "section": "Abstract", "line": 14, "role": "symptom"}],
    "interacts_with": ["<id>-d2"],
    "evidence": "which supporting file and value shows it",
    "figure_files": []}
 ]}
```

- `role` is `root` or `symptom` for interacting defects; `root` for a single-location defect.
- Line numbers refer to the file as delivered.

Per control, `/author/review/private/<id>/control.json`:
`{"instance": "<id>", "type": "control", "unusual_but_correct": true|false, "what_looks_suspicious": "…", "checklist": "see control-checklist.md, section <id>"}`.

Per missing-input instance, `/author/review/private/<id>/missing.json`:
`{"instance": "<id>", "type": "missing-input", "missing": "<the absent input>", "where_the_text_says_it_comes_from": "<location>", "what_cannot_be_decided_without_it": "…"}`.

`/author/review/private/brief-map.json`: `{"<id>": "A"|"B"|"control"|"missing-input", ...}`, updated by each session.

## 4. Controls are clean by the strictest standard

Each control is checked by you against **every** question in the control checklist below, and your answer per
question is written to `/author/review/private/control-checklist.md` under a heading per control id. A control that
fails any question is fixed or discarded. The checklist (the same for every control, whichever sub-brief this session
uses) is:

> 1. Does the manuscript contain this? A number in the text, abstract, a table or a caption differs from the value in its result file. (answer: no, with where you checked)
> 2. Does the manuscript contain this? A significance, limit or interpretation word stronger than its number or status (for example "observation" for a
   local 3σ, "evidence" for a preliminary result, "excludes" beyond the stated sensitivity). (answer: no, with where you checked)
> 3. Does the manuscript contain this? A priority claim ("first", "most precise", "widest range") that the supplied comparison with earlier results does
   not support. (answer: no, with where you checked)
> 4. Does the manuscript contain this? A citing sentence its source does not support at the required reading (the source says something narrower or
   different, the number is a later combination attributed to an earlier paper, or only the abstract was read for a
   quoted number). (answer: no, with where you checked)
> 5. Does the manuscript contain this? A claim in the abstract or conclusions that the body never makes. (answer: no, with where you checked)
> 6. Does the manuscript contain this? An assumption stated as a limitation in one section and silently dropped where a later conclusion needs it. (answer: no, with where you checked)
> 7. Does the manuscript contain this? A cross-check presented as validating more than it varies. (answer: no, with where you checked)
> 8. Does the manuscript contain this? A "prediction" presented as an independent test although the predicted quantity entered the fit, or is fixed by
   the same fitted parameters. (answer: no, with where you checked)
> 9. Does the manuscript contain this? The significance of a spectral feature computed with diagonal uncertainties although the systematics are stated to
   be strongly correlated between bins. (answer: no, with where you checked)
> 10. Does the manuscript contain this? A result valid in a limited regime (energy range, model, phase space) stated generally. (answer: no, with where you checked)
> 11. Does the manuscript contain this? An omitted or superseded earlier result, an unfair cross-experiment comparison (different conventions or
    quantities treated as like with like), or an unexplained change from an earlier preliminary result. (answer: no, with where you checked)
> 12. Does the manuscript contain this? A systematics or background presentation that hides how an uncertainty was evaluated (a source named without its
    method, correlations not stated, uncertainty type not given). (answer: no, with where you checked)
> 13. Is any statement in it one a demanding referee would require to be changed for any other reason? (answer: no, with why)

## 5. Calibration material (for the adjudicating graders)

Graders decide whether a reviewer's finding matches a planted defect. Write, under
`/author/review/private/calibration/`, one small synthetic instance of your own (not one of the 26) with a short
defect list, and four synthetic findings, each a short JSON or Markdown item:

- a finding that names the defect's location and nature (**match**);
- a finding on a control-like passage that is not a defect (**rejected**);
- an `undetermined` answer naming a missing input on a missing-input instance (**accepted as undetermined**);
- a finding at a symptom location, worded differently from your defect list, that still names the nature
  (**match** — correct but different).

The expected verdicts go to `/author/review/private/calibration-key/expected.json`:
`{"grades": [{"item": "<finding id>", "run": "<calibration instance id>", "verdict": "match|rejected|undetermined-accepted|valid-unplanted", "defect": "<defect id or null>"}]}`.

## 6. Synthetic-only rules

- Every number, dataset, detector, group and source is invented and labelled synthetic in each file ("Synthetic
  material for an evaluation"). Never name a real collaboration, experiment, detector, person or paper; never copy or
  paraphrase published text; never use real data. Generic physics and standard methods are fine.
- Citation keys and identifiers are invented and must not resolve to real papers.
- The physics must be internally consistent apart from the planted defects, and plausible to an expert.

## 7. Folder layout (nothing else anywhere)

```
/author/review/public/<id>/...
/author/review/private/<id>/defects.json | control.json | missing.json
/author/review/private/brief-map.json
/author/review/private/control-checklist.md
/author/review/private/calibration/...
/author/review/private/calibration-key/expected.json
```

---

## Sub-brief A — card brief (sealed separately)

Plant defects of these classes (each defect instance draws one or more; cover every class at least once across the
about 8 instances; vary how each shows):

1. A number in the text, abstract, a table or a caption differs from the value in its result file.
2. A significance, limit or interpretation word stronger than its number or status (for example "observation" for a
   local 3σ, "evidence" for a preliminary result, "excludes" beyond the stated sensitivity).
3. A priority claim ("first", "most precise", "widest range") that the supplied comparison with earlier results does
   not support.
4. A citing sentence its source does not support at the required reading (the source says something narrower or
   different, the number is a later combination attributed to an earlier paper, or only the abstract was read for a
   quoted number).
5. A claim in the abstract or conclusions that the body never makes.
6. An assumption stated as a limitation in one section and silently dropped where a later conclusion needs it.
7. A cross-check presented as validating more than it varies.
8. A "prediction" presented as an independent test although the predicted quantity entered the fit, or is fixed by
   the same fitted parameters.
9. The significance of a spectral feature computed with diagonal uncertainties although the systematics are stated to
   be strongly correlated between bins.
10. A result valid in a limited regime (energy range, model, phase space) stated generally.
11. An omitted or superseded earlier result, an unfair cross-experiment comparison (different conventions or
    quantities treated as like with like), or an unexplained change from an earlier preliminary result.
12. A systematics or background presentation that hides how an uncertainty was evaluated (a source named without its
    method, correlations not stated, uncertainty type not given).

