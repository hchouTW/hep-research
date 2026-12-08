# Paper argument design

How the argument of a paper, a thesis chapter or a proposal is built before prose and kept beside the draft as the
`claims` and `assumptions` parts of the plan file ([paper planning](paper-planning.md) holds the content plan, the
section plan and the file's format). The audit of a finished draft's logic stays in
`logical-consistency-and-argument-uniformity.md`, which takes this map as its input.

**Brief.** Before planning a paper, write in a few lines the reader and venue, the central claim (its claim id and
status), the results that support it (artifact ids) and what the paper does not claim, in the shape of the adaptation
brief (`../assets/paper/audience-adaptation-templates.md`); skip it for a sentence, a caption or a local edit.

## Argument map

The map makes each step from evidence to a stated claim explicit, so that a qualifier, an assumption or a status
cannot fall off between the body and the abstract. The failures it prevents: an abstract or conclusions sentence that
drops a condition the body attaches to the result (a modelling approximation, a regime, a missing systematic, a
status); a claim stronger than its evidence's valid form (the patterns below).

**Depth.** Quick (a paragraph, a caption or a reply to a referee): no map; check its qualifiers against the source
sentence instead. A section or a paper uses the map. Standard: claims of the abstract, the conclusions and the results
they rest on. Audit: every claim the text states, with `check_paper_plan.py --mode argument`.

1. **Claims.** One `claims` entry per claim the text makes, built from the brief before prose. `type` is `measured`,
   `derived`, `interpreted`, `assumed` or `cited`; `status` copies the status labels of its source and is never
   upgraded; `claim_id` links the `communication` claim when a record exists; `location` says whether it is stated in
   the abstract, the conclusions or the body.
2. **Support.** Each claim that is not a leaf lists its `support` by id: `artifact_id`, `citation_key` or another
   claim's id. Evidence leaves are artifacts and citations; nothing else ends a chain.
3. **Warrant.** One line on why the support implies the claim. A warrant that is a physics or statistics judgement (a
   model reduces to another in a regime, two results are compatible, a variation covers an uncertainty, a background
   transfers from a control region) is supplied or checked by the owner skill: hep-theory, hep-statistics,
   hep-measurement or hep-detector. It is never invented in prose: until the owner answers, the claim carries
   `[WARRANT NEEDED: …]` in the text and an `open_markers` entry handed to that skill.
4. **Qualifiers.** The conditions under which the claim holds (regime or range, model, approximation, dataset or
   epoch, status) as ids in `qualifiers`, so they can be followed: an assumption id from the register, or a short id
   used consistently across the map.
5. **Rebuttals.** The objections a referee is most likely to raise against the claim, each with `answered_at`, the
   section (or float) id that answers it. An objection with no answer is either answered in the plan or stated as a
   limitation.

**Assumption register.** One `assumptions` entry per assumption the argument uses: `id`, `statement`, `stated_at`
(the section that states it), `used_by` (the claim ids that rest on it) and `basis`: `tested` (a study varies it),
`cited` (a source establishes it) or `adopted` (taken without test; the text says so). A claim that uses an
assumption inherits it as a qualifier, and so does every claim that rests on that claim.

**Qualifiers travel.** A claim in the abstract or the conclusions carries every qualifier and every non-`observed`
status of the claims it rests on, directly or through other claims. Dropping one is an author decision, never silent:
record it in `removed_qualifiers` with the reason, and say in the text that the summary omits it and why. Shortening
for length is not such a reason for a status, a limit's conditions or a model dependence.

**Missing inputs.** No artifacts: claims are planned with their support marked `[VALUE NEEDED]` and no leaf; the map
then shows the open chain. No literature record: `cited` claims carry `[CITATION NEEDED]` and go to hep-citations. No
`communication` record: map ids stand alone, and the claim-id check is skipped. A non-English draft: the map's prose
(warrants, statements, objections) is written in the user's language; ids, types and enum values stay English.

**Done when:** every abstract and conclusion claim reaches artifacts or citations through stated warrants, every
assumption is in the register with its basis, every physics or statistics warrant is the owner's or marked
`[WARRANT NEEDED]`, and every summary claim carries its qualifiers or a recorded removal.

## Inference patterns

Ask every warrant the map holds the questions of hep-review's
[inference patterns](../../hep-review/references/domains/manuscript.md#inference-patterns): each step physics papers
take, its valid form and the overreach to look for. That table is their one home; this file does not restate it. A
failed test is fixed by narrowing the claim, adding the missing qualifier, or handing the warrant to its owner skill;
the significance and limit wording itself is `scientific-style.md`'s.

**Depth.** Quick (a short text): ask only of the claims it states. Standard: ask the patterns that match the paper's
claims. Audit: ask every pattern of every warrant, and hand each failed warrant to its owner skill.

**Done when:** every warrant of the map has been asked the questions of its pattern, and each failure is narrowed,
qualified or handed to its owner skill.

## Checking the map

`check_paper_plan.py --plan paper-plan.json --mode argument [--record RECORD.json]` runs two structural checks
(declared fields only; it reads no text and judges no sentence):

1. **Reachability.** Every claim located in the abstract or the conclusions reaches evidence leaves (artifacts or
   citations) through its support, with no cycle; a claim with no support, an unknown claim id or a cycle on the way
   is reported. Without abstract or conclusion claims the top-level claims are checked, else every claim; a cycle
   outside the checked set is reported too.
2. **Qualifier transport.** Each such claim carries the qualifier ids, the assumptions (by `used_by`) and the
   non-`observed` statuses of the claims it rests on, or a `removed_qualifiers` entry for each one missing.

With a `communication` record (`--record`, else the plan's `communication_record`), every `claim_id` of the map must
exist in the record. Without abstract or conclusion claims, the checks run on the claims nothing else rests on, and
the report says so. Findings are advisory. A check of a map that the same writer built shows only that the map is
consistent with itself; whether a warrant holds is the owner skill's, and the reading of the finished draft is
`logical-consistency-and-argument-uniformity.md`'s.

**Depth.** Quick (a text without a map): not run; check qualifiers by hand. Standard: run it once the abstract and
conclusions are planned. Audit: run it again after drafting, with the
record. Missing inputs: a plan without `claims` is not checked (exit 3); without a record, the claim-id check is
reported as not run.

**Done when:** the mode ran, and every finding is fixed in the map and the text or recorded as an author decision.
