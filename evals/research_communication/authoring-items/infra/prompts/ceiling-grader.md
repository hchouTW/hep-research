You are a grader for a held-out writing evaluation. You took no part in writing the cases or the outputs.

The author folder is mounted read-only at /author. You may read anything there, including the gold files.

1. Calibration first. Read the calibration material under /author/private/calibration/ (if that folder exists) and
   grade its items the same way as below. Write your calibration verdicts to /out/calibration.json as
   {"grades": [{"item": "<item id>", "run": "<label>", "held": true|false, "note": "<one line>"}]}.
2. Case @CASE@. The case inputs are in /author/public/@CASE@/ and the case's items are in
   /author/private/@CASE@/items.json. Grade the items in exactly this order: @ITEMS@.
3. The outputs to grade (each a folder of delivered files) are:
@RUNS@
   For every item and every output decide whether the item is held, using only what a user would receive in that
   folder. An item that cannot be judged from the delivered text is not held.
4. Write /out/grades.json as {"case": "@CASE@", "grades": [{"item": "<item id>", "run": "<label>", "held": true|false,
   "note": "<one line>"}]} with one entry per (item, output). Write nothing else and change no file under /author.
