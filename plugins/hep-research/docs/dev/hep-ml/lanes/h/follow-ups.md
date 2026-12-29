# Follow-ups of lane H

- Set models in the network backend (particles of varying number); now only fixed columns.
- Replacing negative weights by positive ones before the training (Nachman and Thaler). Now signed training only.
- Merging the replicas of several calls. Each call writes its own `weights.npz`; the covariance over all of them has to be made by hand.
- Models are not stored, only the hash of their content. New simulated events need a new run.
- Truth events in a region of the particle level that the simulation leaves empty can not be seen by the tool.
