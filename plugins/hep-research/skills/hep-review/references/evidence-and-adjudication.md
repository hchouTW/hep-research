# Evidence, findings, adjudication and carry-over

Spec v9 sections 3.2, 7.2, 7.3, 8.

## Three kinds of valid

Structural validity (JSON, schema, digests, bindings) is mechanical. Evidence admissibility (does it match the current
material and obligation; source, independence, qualification) follows the recorded policy. Scientific judgment needs
qualified judgment records; the schema never produces truth. Free text is never read as a ruling: two reasoning texts
that look opposed are not a conflict until a suspicion is recorded, and a recorded suspicion stays open until a
reasoned `conflict` judgment decides it.

## Finding, query or observation

This section is the one home of the classes; packets, cards and hep-authoring's quick referee read use them.

| Class | What it is | Where it is written | Counts as a defect |
|---|---|---|---|
| finding | the obligation's criterion for `violated` is met, with place, evidence and a consequence: a number, a claim, a conclusion, or whether a reader can reproduce or verify the result | `findings` | yes |
| query | a question only the authors can answer, whose answer could change a number, claim or conclusion that it names | a line of the answer's `reasoning` starting `[query: material]` | no |
| observation | clarity, style, presentation, a suggestion | a line starting `[observation]` | no |

- **An absence is a finding when a number or claim needs what is missing**: a dominant systematic not evaluated, a scan
  without a look-elsewhere treatment, an unstated assumption a conclusion rests on. It is never made a query because it
  is an absence.
- **A claim that says more than its support is a finding, never an observation**: a cause stated where alternatives
  changed too, "proven" for a passed cross-check, a scope, trend or number the figure or table does not show. Its
  consequence is the claim itself. A different word for the same meaning stays an observation.
- **A query passes three tests before it is written**: the whole material was searched and does not answer it
  (captions, footnotes, appendices, tables, the supplied records); the authors, not a library, can answer it; and it
  says which number, claim or conclusion moves, and how, or why it could. Synthetic: "Is the 3 % in Table 2 an
  absolute or a relative change? If relative, the gain in the abstract is half as large." Not a query: whether code or
  data will be released, a bibliographic detail, a convention that the numbers already show. One that fails a test is
  not written, and not moved to another class.
- **What the review could not see is a limit of the review, not a query**: the full text of a cited source, a record
  or a figure that was not supplied. Name it once under `missing_inputs`, for the obligation it leaves `undetermined`.
  So is an earlier work the reviewer only remembers: name it there, marked unverified; it is a lead, not a judgment.
- **A serious problem outside the listed obligations** goes to `suggested_obligations` in one sentence with its place.
  `report` prints it, and the coordinator makes it an obligation when a claim depends on it.
- Older records may hold `[query: minor]`; reports still show it, and new ones do not use it.
- **Severity.** `major`: a number, claim, conclusion or reproducibility statement is wrong or unsupported as written.
  Synthetic: the abstract gives 4.2 ± 0.1 and the results table 4.2 ± 0.3. Not major: a reference list with two styles.
  `minor`: wrong, but the claims and conclusions stand. Synthetic: a caption says 12 bins and the figure has 13, and no
  result depends on it. Not minor: a sentence the reviewer would have worded differently, which is an observation.
- **An obligation is `violated` only with a finding that meets its criterion.** What does not meet it is a query, an
  observation, or nothing. An open material query then makes the obligation `undetermined`; otherwise its evidence decides. It never
  becomes `supported` because a finding was given another class.
- **Nothing is dropped silently.** The reviewer chooses the class before submitting. After that no one rewrites a
  finding: only a recorded verification or adjudication takes it out of the adopted ones, and the report shows it with
  the original text and the reason.

**Done when** every remark is a finding with its consequence, a query that passed its three tests, or an observation.

## Findings

`candidate → supported / disputed / refuted`; `stale` when the material or closure changes; `retired-for-current` only
after a verified fix. Adoption follows the obligation's adoption policy, fixed at plan adoption: direct adoption by a
qualified reviewer only when neither verification nor a second method is required. The same policy holds for positive
results and discharges: a required verification needs a current `answer_assessment` from a qualified, non-author
verifier; a required second method needs two completed methods.

- Only qualified, non-author judges in submission, verification or adjudication records can adopt, refute or dispute.
  An author's disagreement is a `response`; submitting a fix is `response=changed`, `fix_check=pending`.
- Structured judgments asserting both supported and violated on the same obligation are a conflict, marked
  mechanically; it stays open until an adjudication rules on every opposing item. Two conflicting adjudications remain
  disputed.

## Verification of major findings

- At plan time, set `adoption_policy.verification_required` only on the obligations whose wrong answer would change what
  the reader is told first (for a manuscript: the central claim, and the claims and numbers of abstract and
  conclusions), and give the plan one assignment spec with role `verifier` that lists them. A second verifier is for
  more than about 40 items. The other findings are reported as not verified, which the report says beside each.
- Leave `adoption_policy.qualifications` empty: `assign` records none, so no judgment would count (`append` refuses such
  a plan). Name a needed expert in the plan's limits instead.
- After the first round, `review.py assign --role verifier` and `packets` give a fresh-context agent the findings and
  positive answers of those obligations. It is an agent of its own, with an invocation id no other assignment has. For
  each finding it checks that the place exists, that quotes and numbers match, that the consequence follows and that
  the material does not answer it elsewhere. `ingest` commits its rulings.
- A verifier refutes the defect, not its description. If the defect stands, a wrong detail, a wrong line or number beside
  the point, another severity, or a place under another obligation does not refute it: the ruling is `supported`, with
  the correction. Refuted means that the defect is not there, is answered elsewhere, or is excluded by the criterion.
- A verifier's ruling on its own finding, without a reason, or on an item it was not given is ignored and listed.
- Findings on the same lines go to the same verifier. If two rulings on one defect still differ under two obligations, the
  written report names the pair beside both.
- A finding carried over to a new plan revision is assessed under the revision it was submitted in.
- Confirmed: the finding is adopted. Refuted: it is not adopted. Two verifiers who disagree: `disputed`, until an
  adjudication. No ruling: it stays a candidate and the obligation `undetermined`. None is deleted.
- The policy also holds for positive answers: without a verifier's confirmation they stay `undetermined`. A refuted
  one is listed with the reason and is an open conflict, so no summary is given. Verification counts against the
  dispatch limit, so set the policy only where a wrong result would matter.

**Done when** every major finding is adopted, not adopted with its reason, or reported as not verified.

## Disposition (computed, never stored)

| Problem | Effect |
|---|---|
| invalid envelope, role, actor, plan or material binding; locator digest not the snapshot's | whole record quarantined; raw submission kept |
| one evidence item corrupt (blob missing or changed) | that item and everything depending on it quarantined; unrelated findings kept |
| unknown dependency | whole record quarantined |
| fidelity `mismatch` | submission quarantined; its obligations not-examined; integrity partial-invalid |
| discharge for a refused reason, by an author, or on a self-reported basis | the discharge quarantined |

## Revisions and carry-over

Rejected at commit without an authorized change-request (T07, not implemented): deleting a required obligation or
making it optional; removing methods, evidence or independence conditions; decision_required true → false; looser
tolerances or adoption policy; any change of criterion or assumptions without an `equivalent_or_stronger` judgment;
retiring a required obligation or mapping it only to optional ones. A rename through `obligation_map` is checked field
by field; a split needs its targets together to keep every method and evidence requirement and a `scope_coverage`
judgment (a planning gap without it).

A result carries over as current only when its whole dependency closure is identical: the obligation's question,
criterion, assumptions and tolerances; the snapshots of all its targets, cited and located materials; its adoption
policy; the executor's tools and environment (re-observed in the new revision; `tools: []` needs no observation, a
missing tools field is unrecorded); and the closures upstream. Otherwise positives go stale (the obligation returns to
not-examined) and negatives become open follow-ups listed as unverified historical defects.
