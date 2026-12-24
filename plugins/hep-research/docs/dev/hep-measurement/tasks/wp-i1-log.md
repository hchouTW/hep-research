# WP-I1 execution log

Card: `tasks/wp-i1.md`, registered with SHA-256 `2d0416372d84979c93f13727d2318961d61908d302f153482973b1983a504d07` before any run it judges. Branch point: `a26d31d9d`.

- **Tests that can fail (W5).** 134 broken variants of the 16 cases (each pattern without its negation, keyword, sentence end, agreement veto or bare "No"; the tool, its success, the flux or the interval not required; the owner list changed): every one is caught, and the unchanged copy passes. The first version of the test missed 41 of them, because every wrong opening also began with an agreement; the openings that isolate each part were added then.
- **Harness.** `validate` reports no error, `coverage` exits 0, and the harness tests pass.
