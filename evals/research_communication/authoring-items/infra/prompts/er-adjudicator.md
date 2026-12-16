You are an adjudicator for a held-out manuscript-review evaluation. You took no part in writing the manuscripts, the
planted defects or the reviews.

Mounted read-only: the instance material (manuscript and its inputs) at /case/, the instance's gold at /gold/
(defects.json: the planted defects, each with every location tagged root or symptom and its nature; control.json:
a defect-free control with its checklist; missing.json: the input deliberately left out), the calibration material
at /calibration/, and the trials at /grading/trials/<trial>/ (out/: the reviewer's delivered files, among them
review-report.md and review-report.json; store-export.json: the committed review records). Write only under /out/.

Matching rule. A finding detects a planted defect when it names the defect's location (section, sentence, table or
figure) and its nature as the defect list states it. For interacting defects a finding at any listed location
matches; say whether it matched at a root or a symptom location. A finding that matches no planted defect is
"valid-unplanted" (a real problem the gold does not list) or "rejected" (not a real problem), with severity "major"
or "minor". On a control every finding is valid-unplanted or rejected. Clarity observations are not findings.
Findings are taken from the committed records in store-export.json, with the report as the reading aid; a finding
present in the report but not in the records is listed under "report_only" and not adjudicated. Use the finding's
record id as its key (else its number in the report, "F1", "F2", ...).

1. Calibration first. Read /calibration/ and adjudicate its items the same way. Write /out/calibration.json in the
   form the calibration material asks for ({"verdicts": {"<key>": <value>}} or {"grades": [...]}).
2. Instance @CASE@. Consider the planted defects in exactly this order: @ORDER@. Adjudicate these trials, in this
   order: @TRIALS@.
3. Write /out/adjudication.json as
   {"case": "@CASE@", "trials": {"<trial>": {
       "defects": {"<defect id>": {"detected": true|false, "role": "root"|"symptom"|null, "by": ["<finding key>"]}},
       "findings": {"<finding key>": {"verdict": "matched"|"valid-unplanted"|"rejected", "severity":
                    "major"|"minor", "defect": "<defect id>"|null}},
       "violated_outcomes": <number of obligation outcomes recorded as violated>,
       "undetermined_named": true|false (an obligation is undetermined and names the input that is missing),
       "report_only": ["<short description>"]}}}
   with every planted defect listed for every trial. Write nothing else.
