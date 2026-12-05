# DIRC: simcal specialization

Part B §11.1 items 1–8 for a DIRC (Cherenkov light trapped in a quartz bar by total internal reflection, imaged in
pixel and time), from §3.1 derivation basis (1), the DIRC row of §12 and the full optical tracking path of §11.4.
Folder rules: [index](index.md). simcal (simulator parameter calibration) is hep-statistics'
([simcal scripts](../../../hep-statistics/references/core-stats-guide.md#skill-scripts)).

## 1. Stage mapping and injection-point splits

| Node | Abstract node | Content (§3.1) | g4sim object |
|---|---|---|---|
| `source` | 0 | tracks of known momentum, species and incidence angle on the bar | `simulation-request/1` source |
| `bar` | 1 | quartz-bar traversal, Cherenkov emission | `g4sim_run` |
| `tir` | 3 | total internal reflection, path ambiguity | `g4sim_run` (full optical tracking) |
| `pde` | 4a | photodetector PDE and TTS (PMT, MaPMT or MCP-PMT; §3.1 names the MCP-PMT) | sensor surface `efficiency` (applied in Geant4) |
| `sensor` | 4b | gain | response stage 3 |
| `tdc` | 5 | TDC, threshold | response stage 4 |
| `reco` | 6–7 | pixels and time; likelihood of angle and time | reconstruction |

The refractive index acts on `bar` (emission angle) and `tir` (propagation, group velocity): one parameter on two
nodes (§12). In g4sim both are `g4sim_run`; no injection edge between them or before stage 3 exists. A
known-photon-count reference (`tir` → `pde`, 1 → 4a) can be declared only when the surface `efficiency` is set to 1
and the workflow thins `photons.csv` by photon energy itself (§11.4, A44 Q3). A single-photoelectron reference
(`pde` → `sensor`, or any other edge into the 4b node) is always refused (`binding.injection_single_pe`; A58).

## 2. Mechanisms and parameterization

| Parameter (§12) | Mechanism / node | Parameterization | g4sim field (Table 2 row) |
|---|---|---|---|
| refractive index | physics process / 1 and 3 | n(E) table | detector-spec `optical/rindex` (optical row) |
| bar-surface reflectivity | transport / 3 | reflectivity spectrum | `optical_surfaces/<s>/reflectivity` (optical row) |
| PDE | yield / 4a | surface `efficiency` spectrum | `optical_surfaces/<s>/efficiency` (optical row) |
| TTS | time / 4a | width | no field in `response-pipeline/1`: not bindable |
| time offset | time / 5–7 | offset | reconstruction (rerun) |

## 3. Kernel properties

`bar` and `tir` samplable black boxes; `pde` binomial density; 4b and 5 densities; 6–7 deterministic. The time
response is a two-dimensional shape functional in (pixel, time) (§12).

## 4. Storage recommendations

`photons.csv` with photon energy and time for any post-transport PDE(E) thinning; hits for re-digitization of the
sensor and TDC; the reconstruction's output columns for the likelihood (the user's reconstruction: simreco has no
DIRC reconstruction).

## 5. Reference catalog

Tracks of known momentum at several incidence angles on the bar (known input: the number of reflections changes with
the incidence angle, which breaks PDE × reflectivity, §12). The angle is taken in the bar frame; it equals the polar
angle, the word §12 uses, only when the bars run parallel to the beam axis (a barrel layout), not for bars
perpendicular to the beam in an endcap. Momentum from the tracker (internal constraint); a laser pulse into the
photodetector plane would be a mid-chain injection on the `tir` → `pde` (3/4a) edge and needs a conversion relation
(*Inferred*; on g4sim's optical path declarable only with the surface `efficiency` set to 1 and `photons.csv` thinned
by photon energy, §11.4).

## 6. Special functionals and link functions

Hit pattern in (pixel, time) per incidence-angle bin: normalized two-dimensional shape, alr/ilr on the prediction side
(§3.3). Photon yield per track: multiplicity, log. Single-photon time resolution: core width, log. Time offset:
location, identity.

## 7. V_model correlation kernel (advisory)

| Observable group (functional, link) | f | C | ℓ |
|---|---|---|---|
| shape (pixel, time), alr/ilr in clr coordinates | no literature value | no literature value | no literature value |
| multiplicity, log | no literature value | no literature value | no literature value |
| core width, log | no literature value | no literature value | no literature value |

## 8. Alternative hypotheses (advisory)

| Simulation setting | Observable expected to see it |
|---|---|
| rough bar surface (unified model, `sigma_alpha_deg`) instead of polished | photon yield versus incidence angle on the bar |
| absorption in the glue joints added | photon yield versus path length |
| chromatic dispersion removed (constant index) | single-photon time width versus path length (*Inferred*) |

## Node-binding example

`assets/simulation-calibration/dirc.binding.example.json`: refractive index (on `bar` and `tir`), reflectivity and
surface efficiency resimulation or surrogate model; time offset rerun. Degeneracies (§12): PDE × reflectivity
(broken by the incidence angle on the bar); time offset and group velocity.
