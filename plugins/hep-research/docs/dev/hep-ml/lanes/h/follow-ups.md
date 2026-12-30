# Follow-ups of lane H

- Set models in the network backend (particles of varying number); now only fixed columns.
- Replacing negative weights by positive ones before the training (Nachman and Thaler). Now signed training only.
- Merging the replicas of several calls. Each call writes its own `weights.npz`; the covariance over all of them has to be made by hand.
- Models are not stored, only the hash of their content. New simulated events need a new run.
- The support test sees single features, pairs and all together. A hole in three or more features that no pair shows is found only if the ball in all features sees it.
- Data minus background turned into positive weights first, as in step (i) of arXiv:2105.04448, and background inside the simulated sample, as in arXiv:2507.09582.
- A simulation smaller than the measured sample gives a warning. In the blind search all wrong `ok` results were there (7 of 145); a limit on the ratio of the sizes, or errors from replicas in the verdict, needs a study of its own.
- The tests at detector level see single features and pairs. A structure of three features passes.
- Truth events in a region of the particle level that the simulation leaves empty can not be seen by the tool.
