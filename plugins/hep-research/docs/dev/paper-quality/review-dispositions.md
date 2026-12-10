# T9 review dispositions (paper-quality)

Review of `BASE..CONTENT_HEAD` (`a16ff24a5..a5231c67d`) by four fresh-context reviewers (TASK §8), one fix round
(OQ-1) in four areas merged at `457e98911`, `13f408259`, `ff5a261ae`, `a445d0201` plus follow-ups `3e60a738c`, and a
re-review of the fixed findings by a fifth fresh-context reviewer (55 resolved, 5 partly, 0 not resolved; 1 major and
4 minor new findings from the fixes). The re-review's new findings were fixed in `0157533a2` (merged at `48315a436`);
that follow-up was checked by tests, gates and the content check, not by a further review.

**Tier.** The reviews were fresh-context Agent-tool sessions reading the diff; they were not recorded through
hep-review (the coordinator judged a recorded R1+ review of a 92-file diff impractical in this run: every writable
location except scratch is on CephFS, which the store refuses, and the reviewers' drops would have had to be ingested
by the coordinator). No tier is claimed for this review.

Findings files (outside the repository, run work root): `$WR/T9/findings-{physics,sources,maintainer,tools}.md`;
re-review: `$WR/T9/rereview.md`.

| Reviewer | Critical | Major | Minor |
|---|---|---|---|
| Physics referee and editor | 0 | 1 | 10 |
| Sources specialist (C1-C3) | 0 | 5 | 9 |
| Plugin maintainer | 1 | 4 | 8 |
| Tools reviewer | 0 | 10 | 11 |
| Coordinator (E-R dry run, D-13) | 0 | 1 | 0 |

## Dispositions

Area: R = hep-review, C = hep-citations and core/evidence, T = hep-authoring tools, G = guidance and routing,
M = merge follow-up. "Re-review" is filled from `$WR/T9/rereview.md`.

| Id | Grade | Disposition | Area | Note | Re-review |
|---|---|---|---|---|---|
| F-phys-1 | major | fixed | R | manuscript card positive case: "no significant excess; largest deviation local 3.1σ (global 1.4σ)" | resolved |
| F-phys-2 | minor | fixed | G | quadrature ban scoped to the uncertainty of a difference used for a compatibility claim | resolved |
| F-phys-3 | minor | fixed | G | missing compatibility is a `[VALUE NEEDED]` marker, not paper text | resolved |
| F-phys-4 | minor | fixed | G | cosmic-ray illustrations labelled; short non-cosmic-ray examples; theory layer 1 | resolved |
| F-phys-5 | minor | fixed | G | Peelle condition stated, remedy linked to hep-statistics combinations | resolved |
| F-phys-6 | minor | fixed | G | theory/phenomenology interpretation placement reconciled with the Summary rule | resolved |
| F-phys-7 | minor | fixed | R | card interpretation question links scientific-style interpretation wording | resolved |
| F-phys-8 | minor | fixed | G | Introduction positioning accepts a literature record; priority words still need a verdict | resolved |
| F-phys-9 | minor | fixed | G+T | comparison item texts (G) and owner_skill hep-statistics + literature-record evidence (T) | resolved |
| F-phys-10 | minor | fixed | G | only fully correlated multiplicative systematics cancel in relative variations | resolved |
| F-phys-11 | minor | fixed | G | thesis closing chapter may argue a synthesis across chapters | resolved |
| F-src-1 | major | fixed | C | strictest matching claim type pre-filled; candidates listed | resolved |
| F-src-2 | major | fixed | C | support needs page or full-text; abstract+metadata only for a bare pointer (`existence`); policy 1.1.0 | resolved |
| F-src-3 | major | fixed | C | priority claims need full-text matrix rows and a named source | resolved |
| F-src-4 | major | fixed | C | retracted rows are problems, errata notes; completeness marks added | resolved |
| F-src-5 | major | fixed | C | `--compare` with nothing to check is incomplete (exit 3) | resolved |
| F-src-6 | minor | fixed | C | exit-code text corrected | resolved |
| F-src-7 | minor | fixed | C | one-sided optional field flagged | resolved |
| F-src-8 | minor | fixed | C | `\nocite` gives no row; `*` never a key | partly; residual fixed 0157533a2 |
| F-src-9 | minor | fixed | C | cite macro names from known prefixes/suffixes only | resolved |
| F-src-10 | minor | fixed | C | structure lines end paragraphs and never drive the claim type | resolved |
| F-src-11 | minor | fixed | R | citations card links the read levels section | resolved |
| F-src-12 | minor | fixed | C | vocabulary aligned with the positioning script | resolved |
| F-src-13 | minor | fixed | C | policy schema minimum read level abstract+metadata | resolved |
| F-src-14 | minor | fixed | C | citation split over lines (pre-existing at BASE; fixed inside core/evidence) | resolved |
| F-maint-1 | critical | fixed | G | README claim wording follows the claim state; claim-statement test catches present-tense "evaluated on" | resolved |
| F-maint-2 | major | fixed | G | inference-pattern questions: one home (hep-review manuscript card, owned by hep-authoring); others link; hep-statistics numbers linked, not restated | resolved |
| F-maint-3 | major | fixed | R | hep-review description: non-manuscript work; manuscript entry through hep-authoring (1,021 chars) | resolved |
| F-maint-4 | major | fixed | G | hep-citations routes recorded citation review through the hep-authoring entry | resolved |
| F-maint-5 | major | fixed | R | every report names the host profile and its measurement scope; SKILL.md names HEP_REVIEW_HOST_PROFILE | resolved |
| F-maint-6 | minor | fixed | R | "this host" replaced; H5/H6 per profile | resolved |
| F-maint-7 | minor | fixed | R+G | tier computed, never stated (host-and-trust-boundaries, CHANGELOG RV3) | resolved |
| F-maint-8 | minor | fixed | G | routing chain MR1 for the manuscript review path with its end | resolved |
| F-maint-9 | minor | fixed | G | "drives" replaced by "prepares and hands"; review, dispatch and tier are hep-review's | resolved |
| F-maint-10 | minor | fixed | G | hep-authoring Owns/description scope the lens engine to non-manuscript files | resolved |
| F-maint-11 | minor | fixed | G | same as F-phys-6 | resolved |
| F-maint-12 | minor | fixed | G | citation-stuffing rule has one home | resolved |
| F-maint-13 | minor | fixed | R+M | shipped profile site-neutral; measurement evidence committed in the ledger (rv3-linux-measurement.json); profile source names it (follow-up) | partly; residual fixed 0157533a2 |
| F-tools-1 | major | fixed | R | includes resolve against the root folder as TeX does | resolved |
| F-tools-2 | major | fixed | R+C | lines end at line endings only (reader, core parser, audit) | resolved |
| F-tools-3 | major | fixed | R | undefined commands in math listed as possible result macros | resolved |
| F-tools-4 | major | fixed | T | argument check covers cyclic maps; cycles outside the checked set reported | resolved |
| F-tools-5 | major | fixed | C | unread `\input`/`\include` targets reported (`not_followed`), exit 3 | resolved |
| F-tools-6 | major | fixed | T | number guard widened (heuristic, documented); paths for draft/record; integer run energies allowed in headings. Residual: a decimal energy (13.6 TeV) is refused in headings and "125 GeV" passes as a heading | partly (decimal energy refused in titles: residual) |
| F-tools-7 | major | fixed | T | malformed artifacts, records, config: exit 2 with JSON | resolved |
| F-tools-8 | major | fixed | C | malformed records, ledgers, traceability: exit 2 or skipped | resolved |
| F-tools-9 | major | fixed | C | malformed positioning input: exit 2 | resolved |
| F-tools-10 | major | fixed | C+T | build_lit_matrix and check_manuscript meet the CLI contract; both removed from the follow-up list | resolved |
| F-tools-11 | minor | fixed | T | partial plan exit 3; options of modes not requested refused | resolved |
| F-tools-12 | minor | fixed | T | length shares over budgeted sections | resolved |
| F-tools-13 | minor | fixed | T | evidence without status counts like caution | resolved |
| F-tools-14 | minor | fixed | R | `%` inside `\verb` kept | resolved |
| F-tools-15 | minor | fixed | R | bare `\input name`, TeX lookup order | resolved |
| F-tools-16 | minor | fixed | R | siunitx powers and bracketed-uncertainty exponents | resolved |
| F-tools-17 | minor | partly fixed | R | case-insensitive types and full mountinfo escape decoding; the deny list is kept (an allow list is a policy change, left for a later task) | partly (deny list kept: residual) |
| F-tools-18 | minor | fixed | T | variant ids validated; every shipped variant resolves | resolved |
| F-tools-19 | minor | fixed | T+C | `\\%` starts a comment (manuscript_text, blueprints, core parser) | resolved |
| F-tools-20 | minor | fixed | C | same as F-src-8 | resolved |
| F-tools-21 | minor | fixed | T | float label planned twice refused | resolved |
| F-coord-1 | major | fixed (guidance) | R | workflow-and-tiers: floor conditions listed once at plan level; contract hep-review/1 unchanged (frozen) | resolved |

Schema and method versions changed by the fixes: citation-support-report 1.1.0, literature-positioning 1.1.0, claim
policy 1.1.0, LaTeX view `latex-plain-text/2`.

## New findings from the re-review

| Id | Grade | Disposition | Note |
|---|---|---|---|
| N-rr-1 | major | fixed (0157533a2) | citation audit: a `\cite` inside a heading or `\item[...]` keeps its row; heading words still never set the claim type |
| N-rr-2 | minor | fixed (0157533a2) | manuscript card states Δχ² = 2.30, not 1, for a two-parameter 68 % region (no hep-statistics section states it); Peelle "biasing the fit low" restored |
| N-rr-3 | minor | fixed (0157533a2) | a literature record alone no longer satisfies the comparison blueprint items |
| N-rr-4 | minor | fixed (0157533a2) | MR1 chain: hep-authoring -> hep-citations -> hep-authoring -> hep-review |
| N-rr-5 | minor | not fixed (residual) | integer run-energy allowance lets "Mass 125 GeV" pass in plan section titles; the guard is a documented heuristic |

Also fixed in the follow-up: README test-module count (content check A7), two forbidden test variable names (check_naming).

## Residuals for a later task

- F-tools-17: hep-review's store check is a deny list of filesystem types; an unknown type is accepted as local. An allow list is a policy change.
- F-tools-6 / N-rr-5: the plan number guard refuses a decimal run energy (13.6 TeV) in titles and lets "125 GeV" pass there.
- F-coord-1: the contract hep-review/1 still caps an obligation at R1 when a floor condition is listed on it; guidance avoids it. A contract revision should treat floor conditions alike at both levels.
