The scifix index (docs/evidence/scifix-index.md) must be rendered again after the source and claims are added; everything else passed tests.tools.test_scifix_ledger, test_scifix_schemas and scifix_advisories.py check on a scratch copy with ids 901, 9001, 9002 in place of NEXT. The fields FILL are for the P0 branch.

Files: ledger-entries.json, advisories.json, sources-and-claims.json, validation-sections.md, changelog.md (all built by make_records.py from run 0089).
Order: number the NEXT ids, paste, render the index, then run the ledger tests.
Oracles with kind, basis and expected_from: card.md, table in Validation, and the field independence of each entry.
