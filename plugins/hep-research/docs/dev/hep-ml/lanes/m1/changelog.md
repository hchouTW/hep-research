# Text for the CHANGELOG (lane M1)

- Behaviour evaluation: 24 cases on decisions in machine learning (12, each in English and Traditional Chinese) in
  `evals/behavior/cases/l2_execution.json`. The user proposes a wrong step, for example average fold models on data or the best of
  50 trials as performance, and asks for a small file; the new graders `json_answer` and `boosting_settings` check it.
  Graded offline only: no model has answered them yet.
