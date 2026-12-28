# collider_two_level

Written for `trigger-design/1-rc`: the gaps, forms and counts of findings below are those of that version. The JSON file is now at `trigger-design/1`; `../../schema-decisions.md` says what changed.

Main source: arXiv:2403.16134 (CMS), the 2018 data taking. arXiv:2006.10165 (CMS, Run 2) gives the unprescaled hardware seeds, the latency and the tag-and-probe method;
arXiv:2309.05466 (CMS) gives two numbers, the 2018 threshold of the isolated-muon path and the Run 2 capacity of the storage system. All three are the same experiment. arXiv:2007.12539 and 1611.09661 (ATLAS) were downloaded and searched by keyword only; nothing
in the file comes from them. Read in full text: the passages cited below, not the whole papers. The page is the printed page number.
Unit changes: kHz to Hz, ms and microseconds to s, GB/s to B/s (1e9), TB, MB and KB to bytes (1e12, 1e6, 1e3; the sources do not define KB). Luminosity keeps the source unit 1e34 cm^-2 s^-1.

## 1. Numbers

| JSON path (inside `extension`) | value | source id | place | sentence or cell |
| --- | --- | --- | --- | --- |
| `conditions.variables[0].high` | 2.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 2.0 / 54.0 / no dedicated trigger |
| `prescale_columns[0].intervals.instantaneous_luminosity.low` | 1.7 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `prescale_columns[0].intervals.instantaneous_luminosity.high` | 2.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 2.0 / 54.0 / no dedicated trigger |
| `prescale_columns[0].prescales.hw_central_muon_setting_1` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.sw_displaced_muon_setting_1` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.hw_central_muon_setting_2` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.sw_displaced_muon_setting_2` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.hw_central_muon_setting_3` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.sw_displaced_muon_setting_3` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.hw_central_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.sw_displaced_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.hw_central_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[0].prescales.sw_displaced_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67); Table 11 | No dedicated trigger logic is enabled for values of Linst above 1.7 × 10^34 cm−2 s−1. |
| `prescale_columns[1].intervals.instantaneous_luminosity.low` | 1.5 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `prescale_columns[1].intervals.instantaneous_luminosity.high` | 1.7 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `prescale_columns[1].prescales.hw_central_muon_setting_2` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.sw_displaced_muon_setting_2` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.hw_central_muon_setting_3` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.sw_displaced_muon_setting_3` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.hw_central_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.sw_displaced_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.hw_central_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[1].prescales.sw_displaced_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[2].intervals.instantaneous_luminosity.low` | 1.3 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `prescale_columns[2].intervals.instantaneous_luminosity.high` | 1.5 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `prescale_columns[2].prescales.hw_central_muon_setting_3` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[2].prescales.sw_displaced_muon_setting_3` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[2].prescales.hw_central_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[2].prescales.sw_displaced_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[2].prescales.hw_central_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[2].prescales.sw_displaced_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[3].intervals.instantaneous_luminosity.low` | 1.1 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `prescale_columns[3].intervals.instantaneous_luminosity.high` | 1.3 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `prescale_columns[3].prescales.hw_central_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[3].prescales.sw_displaced_muon_setting_4` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[3].prescales.hw_central_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[3].prescales.sw_displaced_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[4].intervals.instantaneous_luminosity.low` | 0.9 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `prescale_columns[4].intervals.instantaneous_luminosity.high` | 1.1 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `prescale_columns[4].prescales.hw_central_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[4].prescales.sw_displaced_muon_setting_5` | 0 | arxiv:2403.16134 | sec. 5.2.5 (p. 67) | each new setting corresponds to the enabling of new trigger logic with lower thresholds until the end of the LHC fill |
| `prescale_columns[5].intervals.instantaneous_luminosity.high` | 0.9 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `graph.stages[0].budget.rate_hz` | 90000.0 | arxiv:2403.16134 | sec. 5.2.3 (p. 65) | the total L1 trigger rate was restricted to 90 kHz to maintain acceptable dead time from the subdetector readout systems |
| `graph.stages[0].budget.latency_s` | 4e-06 | arxiv:2006.10165 | sec. 1 (p. 1) | select up to 100 kHz of the most interesting events with a latency of 4 µs |
| `graph.stages[0].dead_time.live_fraction_target` | 0.99 | arxiv:2403.16134 | sec. 5.2.4 (p. 66) | but not beyond so as to keep dead time from the subdetector readout systems to below ≈1% |
| `graph.stages[1].budget.cpu_s_per_event` | 0.6 | arxiv:2403.16134 | sec. 1.3 (p. 4) | In 2018, it corresponded to a limit of about 600 ms per event assuming 100 kHz of L1 throughput. |
| `graph.stages[1].budget.farm_cores` | 30000 | arxiv:2403.16134 | sec. 3.1 (p. 19) | total HLT farm resources, which in 2018 featured approximately 30,000 CPU cores |
| `graph.stages[2].budget.buffer_bytes` | 500000000000000.0 | arxiv:2309.05466 | Table 12 (p. 147), column Run 2 | Storage system capacity: 300 TB / 500 TB / 1.2 PB |
| `graph.stages[2].budget.storage_or_downlink_Bps` | 3000000000.0 | arxiv:2403.16134 | sec. 5.2.7 (p. 70) | for instance, a total of 3 GB/s when averaged over the timescale of a week |
| `graph.streams[0].event_size_bytes` | 1000000.0 | arxiv:2403.16134 | sec. 3.2 (p. 21) | about 10 KB per event, compared to roughly 1 MB in a typical standard event |
| `graph.streams[2].event_size_bytes` | 8900.0 | arxiv:2403.16134 | Table 3 (p. 21) | Scouting Calo muons and Calo HT / 5970 / 8.9 KB / 45 |
| `graph.streams[3].event_size_bytes` | 14800.0 | arxiv:2403.16134 | Table 3 (p. 21) | Scouting PF jets and PF HT / 1766 / 14.8 KB / 25 |
| `paths[0].logic.terms[0].value` | 22 | arxiv:2006.10165 | Table 2 (p. 8) | Single µ: pT > 22 & Tight quality |
| `paths[0].logic.terms[1].value` | 3 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Tight quality: muons with hits in at least 3 different muon stations. |
| `paths[0].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[1].logic.terms[0].value` | 15 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 15/7 GeV |
| `paths[1].logic.terms[1].value` | 7 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 15/7 GeV |
| `paths[1].logic.terms[2].value` | 2 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Medium quality: muons with hits in at least 2 different muon stations. |
| `paths[1].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[2].logic.terms[0].value` | 4.5 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, 7 < mµµ < 18 GeV |
| `paths[2].logic.terms[1].value` | 2.0 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, 7 < mµµ < 18 GeV |
| `paths[2].logic.terms[2].value` | -1 | arxiv:2403.16134 | Table 2 (p. 21) | caption: OS stands for opposite-sign muon pairs |
| `paths[2].logic.terms[3].value` | 7 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, 7 < mµµ < 18 GeV |
| `paths[2].logic.terms[4].value` | 18 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, 7 < mµµ < 18 GeV |
| `paths[3].logic.terms[0].value` | 4.5 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, mµµ > 7 GeV (not in 2017) |
| `paths[3].logic.terms[1].value` | 2.0 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, mµµ > 7 GeV (not in 2017) |
| `paths[3].logic.terms[2].value` | -1 | arxiv:2403.16134 | Table 2 (p. 21) | caption: OS stands for opposite-sign muon pairs |
| `paths[3].logic.terms[3].value` | 7 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4.5 GeV, \|η\| < 2.0, OS, mµµ > 7 GeV (not in 2017) |
| `paths[3].logic.terms[4].value` | 3 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Tight quality: muons with hits in at least 3 different muon stations. |
| `paths[3].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[4].logic.terms[0].value` | 0 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 0 GeV, \|η\| < 1.5, OS, ∆R < 1.4 |
| `paths[4].logic.terms[1].value` | 1.5 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 0 GeV, \|η\| < 1.5, OS, ∆R < 1.4 |
| `paths[4].logic.terms[2].value` | -1 | arxiv:2403.16134 | Table 2 (p. 21) | caption: OS stands for opposite-sign muon pairs |
| `paths[4].logic.terms[3].value` | 1.4 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 0 GeV, \|η\| < 1.5, OS, ∆R < 1.4 |
| `paths[4].logic.terms[4].value` | 3 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Tight quality: muons with hits in at least 3 different muon stations. |
| `paths[4].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[5].logic.terms[0].value` | 4 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4 GeV, \|η\| < 2.5, OS, ∆R < 1.2 |
| `paths[5].logic.terms[1].value` | 2.5 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4 GeV, \|η\| < 2.5, OS, ∆R < 1.2 |
| `paths[5].logic.terms[2].value` | -1 | arxiv:2403.16134 | Table 2 (p. 21) | caption: OS stands for opposite-sign muon pairs |
| `paths[5].logic.terms[3].value` | 1.2 | arxiv:2403.16134 | Table 2 (p. 21) | 2µ, pT > 4 GeV, \|η\| < 2.5, OS, ∆R < 1.2 |
| `paths[5].logic.terms[4].value` | 3 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Tight quality: muons with hits in at least 3 different muon stations. |
| `paths[5].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[6].logic.terms[0].value` | 5 | arxiv:2403.16134 | Table 2 (p. 21) | 3µ, pT > 5/3/3 GeV |
| `paths[6].logic.terms[1].value` | 3 | arxiv:2403.16134 | Table 2 (p. 21) | 3µ, pT > 5/3/3 GeV |
| `paths[6].logic.terms[2].value` | 3 | arxiv:2403.16134 | Table 2 (p. 21) | 3µ, pT > 5/3/3 GeV |
| `paths[6].logic.terms[3].value` | 2 | arxiv:2006.10165 | Table 2 (p. 8), terms used | Medium quality: muons with hits in at least 2 different muon stations. |
| `paths[6].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[7].logic.value` | 360 | arxiv:2403.16134 | Table 2 (p. 21) | HT > 360 GeV (200 GeV in 2016) |
| `paths[7].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[8].logic.value` | 180 | arxiv:2403.16134 | Table 2 (p. 21) | 1 jet, pT > 180 GeV |
| `paths[8].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[9].logic.terms[0].value` | 30 | arxiv:2403.16134 | Table 2 (p. 21) | 2 jets, pT > 30 GeV, \|η\| < 2.5, ∆η < 1.5, mjj > 300 GeV |
| `paths[9].logic.terms[1].value` | 2.5 | arxiv:2403.16134 | Table 2 (p. 21) | 2 jets, pT > 30 GeV, \|η\| < 2.5, ∆η < 1.5, mjj > 300 GeV |
| `paths[9].logic.terms[2].value` | 1.5 | arxiv:2403.16134 | Table 2 (p. 21) | 2 jets, pT > 30 GeV, \|η\| < 2.5, ∆η < 1.5, mjj > 300 GeV |
| `paths[9].logic.terms[3].value` | 300 | arxiv:2403.16134 | Table 2 (p. 21) | 2 jets, pT > 30 GeV, \|η\| < 2.5, ∆η < 1.5, mjj > 300 GeV |
| `paths[9].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[10].logic.value` | 60 | arxiv:2403.16134 | Table 2 (p. 21) | 1γ, pT > 60 GeV |
| `paths[10].prescale` | 1 | arxiv:2006.10165 | Table 2 (p. 8), sec. 4 (p. 7) | List of the most used unprescaled Level-1 trigger algorithms (seeds) during Run 2 |
| `paths[11].logic.terms[0].value` | 12 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `paths[11].logic.terms[1].value` | 1.5 | arxiv:2403.16134 | sec. 5.2.4 (p. 65) | each muon candidate is required to be found centrally in the detector by satisfying \|η\| < 1.5 |
| `paths[12].logic.terms[0].value` | 10 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `paths[12].logic.terms[1].value` | 1.5 | arxiv:2403.16134 | sec. 5.2.4 (p. 65) | each muon candidate is required to be found centrally in the detector by satisfying \|η\| < 1.5 |
| `paths[13].logic.terms[0].value` | 9 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `paths[13].logic.terms[1].value` | 1.5 | arxiv:2403.16134 | sec. 5.2.4 (p. 65) | each muon candidate is required to be found centrally in the detector by satisfying \|η\| < 1.5 |
| `paths[14].logic.terms[0].value` | 8 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `paths[14].logic.terms[1].value` | 1.5 | arxiv:2403.16134 | sec. 5.2.4 (p. 65) | each muon candidate is required to be found centrally in the detector by satisfying \|η\| < 1.5 |
| `paths[15].logic.terms[0].value` | 7 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `paths[15].logic.terms[1].value` | 1.5 | arxiv:2403.16134 | sec. 5.2.4 (p. 65) | each muon candidate is required to be found centrally in the detector by satisfying \|η\| < 1.5 |
| `paths[17].logic.value` | 24 | arxiv:2309.05466 | sec. 11.5 (p. 191), statement on 2018 | The pT threshold at the HLT for a single isolated muon was 24 GeV for the standard physics menu. |
| `paths[18].logic.terms[0].value` | 17 | arxiv:2403.16134 | sec. 3.4.1 (p. 27) | For the standard trigger strategy, these thresholds are 17 and 8 GeV, respectively. |
| `paths[18].logic.terms[1].value` | 8 | arxiv:2403.16134 | sec. 3.4.1 (p. 27) | For the standard trigger strategy, these thresholds are 17 and 8 GeV, respectively. |
| `paths[19].logic.value` | 3 | arxiv:2403.16134 | Table 2 (p. 21) | cells: Calo; muon seeds; HLT thresholds pT > 3 GeV |
| `paths[20].logic.value` | 250 | arxiv:2403.16134 | Table 2 (p. 21) | cells: Calo; HT > 360 GeV (200 GeV in 2016); HT > 250 GeV |
| `paths[21].logic.value` | 410 | arxiv:2403.16134 | Table 2 (p. 21) | cells: PF; HT > 360 GeV; HT > 410 GeV |
| `paths[23].logic.value` | 200 | arxiv:2403.16134 | Table 2 (p. 21) | cells: PF; 1γ, pT > 60 GeV; pT > 200 GeV |
| `paths[25].logic.terms[0].value` | 12 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `paths[25].logic.terms[1].value` | 6 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `paths[26].logic.terms[0].value` | 9 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `paths[26].logic.terms[1].value` | 6 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `paths[27].logic.terms[0].value` | 9 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `paths[27].logic.terms[1].value` | 5 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `paths[28].logic.terms[0].value` | 8 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `paths[28].logic.terms[1].value` | 5 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `paths[29].logic.terms[0].value` | 7 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `paths[29].logic.terms[1].value` | 4 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `rate_estimate.columns[0].stages[0].paths[0].rate_hz` | 20000.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `rate_estimate.columns[0].stages[1].paths[0].rate_hz` | 1500.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.7 / 45.9 / 12 / 12 / 6 / 20 / 1.5 / 92 ± 5 |
| `rate_estimate.columns[1].stages[0].paths[0].rate_hz` | 30000.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `rate_estimate.columns[1].stages[1].paths[0].rate_hz` | 2800.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.5 / 42.8 / 10 / 9 / 6 / 30 / 2.8 / 87 ± 4 |
| `rate_estimate.columns[2].stages[0].paths[0].rate_hz` | 32000.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `rate_estimate.columns[2].stages[1].paths[0].rate_hz` | 3000.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.3 / 35.1 / 9 / 9 / 5 / 32 / 3.0 / 86 ± 4 |
| `rate_estimate.columns[3].stages[0].paths[0].rate_hz` | 43000.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `rate_estimate.columns[3].stages[1].paths[0].rate_hz` | 3700.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 1.1 / 29.7 / 8 / 8 / 5 / 43 / 3.7 / 83 ± 4 |
| `rate_estimate.columns[4].stages[0].paths[0].rate_hz` | 53000.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `rate_estimate.columns[4].stages[1].paths[0].rate_hz` | 5400.0 | arxiv:2403.16134 | Table 11 (p. 68) | row: 0.9 / 24.3 / 7 / 7 / 4 / 53 / 5.4 / 59 ± 3 |
| `offline_binding[0].cut.low` | 20 | arxiv:2403.16134 | sec. 3.4.1 (p. 27) | offline muon pT requirements of 20 and 10 GeV in the standard dimuon triggers, and 4 GeV for both muons in the scouting dimuon trigger |
| `offline_binding[1].cut.low` | 10 | arxiv:2403.16134 | sec. 3.4.1 (p. 27) | offline muon pT requirements of 20 and 10 GeV in the standard dimuon triggers, and 4 GeV for both muons in the scouting dimuon trigger |
| `offline_binding[2].cut.low` | 4 | arxiv:2403.16134 | sec. 3.4.1 (p. 27) | offline muon pT requirements of 20 and 10 GeV in the standard dimuon triggers, and 4 GeV for both muons in the scouting dimuon trigger |
| `offline_binding[2].object_multiplicity` | 2 | arxiv:2403.16134 | sec. 3.4.1 (p. 27) | These selections include the reconstruction of at least two muons at the HLT, each with pT > 3 GeV. |

## 2. Constructs

| construct | JSON path (inside `extension`) |
| --- | --- |
| G1 budget vector | `graph.stages[0..2].budget`: rate and latency; CPU time and cores; storage throughput |
| G2 graph of stages | `graph.stages[].after`: hardware, software, local_storage_buffer; `paths[].seeds` |
| G6 prescale columns | `prescale_columns[0..5]` over `instantaneous_luminosity`, with `prescales` 0 and unknown |
| G7 several objects and the independence test | `efficiency_plan[1].combination`, `offline_binding[2].object_multiplicity` and `.combination` for `sw_scouting_dimuon`; the test is `unknown`, the source reports none |
| G9 streams | `graph.streams[0..4]`: event content and size of standard, parking, two scouting streams and the validation stream |
| also used: G5 | `efficiency_plan[0]` tag-and-probe, `efficiency_plan[1]` orthogonal reference |

## 3. Gaps

| # | what the source describes (place) | nearest form used | what the schema or a rule lacks | compatible change | severity |
| --- | --- | --- | --- | --- | --- |
| 1 | Parked data are kept unprocessed and reconstructed later; prompt data are reconstructed after about 48 h (2403.16134 sec. 1.3 p. 4, 5.2.7 p. 70) | text in `streams[].event_content` | a stream has no processing mode, delay or reconstruction resource, so parking and prompt streams differ in words only | optional `stream.processing` (prompt, delayed, none) and `processing_delay_s` | loses information |
| 2 | Separate throughput for parking (2 GB/s) and core streams (1 GB/s) (5.2.7 p. 70) | one limit of 3 GB/s on the buffer stage, split in its note | budgets belong to stages, not to streams | optional `stream.budget` with the same fields as a stage budget | loses information |
| 3 | The limit is 2 GB/s for data taking, and higher on average: "The effective limit on data throughput is higher because of the LHC inter-fill downtime; for instance, a total of 3 GB/s when averaged over the timescale of a week" (5.2.7 p. 70). The parking throughput may evolve during a fill while its average does not exceed 2 GB/s (5.2.5 p. 66) | the weekly value | a limit has no averaging time, and one component cannot have two limits. TD4 compares the usage of each prescale column with the limit, so a menu whose throughput is above it late in the fill and within it on average gets `td4_budget_exceeded`: an error outside `illustrative`, for a correct design | optional averaging time beside a limit, which TD4 compares with the time-weighted mean over the columns; or a list of limits | loses information; can refuse a correct design outside `illustrative` |
| 4 | Rate and bandwidth of each stream (Table 1 p. 20, Table 3 p. 21, Fig. 1 p. 5) | left out | rates exist for paths and stages; a stream rate follows only from a full bit-pattern table, which the source does not give | optional `stage_rates.streams[]` {stream, rate_hz, bandwidth_Bps} | loses information |
| 5 | The event size grows linearly with luminosity (5.2.5 p. 66); the standard stream holds data sets with 0.86 and 0.87 MB (Table 3 p. 21) | `event_size_bytes` unknown for parking, 1 MB for standard | one size per stream, no dependence on condition or data set | optional sizes by prescale column; data sets inside a stream | loses information |
| 6 | Thresholds are lowered as the luminosity falls; one trigger has five settings (Table 11 p. 68) | five paths for each level, prescale 0 before their setting starts | columns change prescales, not thresholds; that the five are one logical trigger is lost | optional `path.group` or `path.variant_of` | loses information |
| 7 | Peak rates of a setting (Table 11 p. 68) | `rate_estimate.columns[].stages[].paths[].rate_hz` with a note | a rate has no statistic: peak, mean, or at a stated luminosity | optional `rate_statistic` enum on `column_rates` or `path_rate` | loses information |
| 8 | Rates measured online during a fill (Table 11 p. 68, Fig. 40 p. 68) | `source_class` unknown | the enum describes samples, not the rate monitoring of a running trigger | add `online-monitoring` to `source_class` | loses information |
| 9 | Two scouting seeds have no software threshold, '-' (Table 2 p. 21) | path without `logic` (warning `td1_path_logic_not_stated`) | no operator says that the path accepts every seeded event; absent logic means not stated | add the operator `accept` | loses information |
| 10 | withdrawn, not a gap: opposite charge and muon quality are numeric, a charge product of -1 and at least 3 (Tight) or 2 (Medium) muon stations (2006.10165 Table 2 p. 8) | thresholds in `paths[0..6].logic` | nothing | none | withdrawn |
| 11 | pT and \|eta\| cuts apply to the same muon (5.2.4 p. 65) | `and` of two thresholds and a note | `and` does not say that its terms bind to one object; the pT and \|eta\| of different muons would satisfy it | optional `object` id on a node, equal for cuts on one candidate | loses information |
| 12 | Dead time from readout throttling (Fig. 38 and 40 captions, p. 65, 68) | `dead_time.model` unknown; the design target of 0.99 is stated | no model for throttling | add `throttled` to the models | loses information |
| 13 | The parking part is optimised for the number of recorded bb events, the rest of the menu has other aims (5.2.3 p. 65, 5.2.5 p. 67) | objective left out | one objective for each design; none for a stream or a set of paths | optional `paths` in `objective`, or a list of objectives | loses information |
| 14 | Pair efficiency in two dimensions because the muons are correlated (3.4.1 p. 28); no independence test reported | `built_from` event-level-measurement; text and `independence_test` unknown | `independence_test` allows a file or `unknown`, not 'not needed, because the pair is measured' | allow `not-applicable` in `independence_test` | cosmetic |
| 15 | The lowest setting holds below 0.9e34 without a lower end (Table 11 p. 68) | `low` unknown | no open interval; one unknown edge switches off the cover check of all columns | allow an `open` limit, and check the edges that are known | loses information |
| 16 | Prescale values of most triggers are not given | `prescale` unknown on each such path | an omitted `prescale` counts as 1 without a finding, so an encoder can state 'unprescaled' by leaving it out (seen in `prescales()` of the validator) | warning under `illustrative` when no prescale is stated; no schema change | loses information |
| 17 | Cuts are strict: pT > 22 (all tables) | `>=` | no strict comparison | add `>` and `<` | cosmetic |
| 18 | The software stage reads fully assembled events (2.2 p. 11) | `inputs` left out | input kinds are primitive and object only | add `full-event` | cosmetic |
| 19 | Processing time of about 600 ms per event at 100 kHz (2403.16134 sec. 1.3 p. 4) and about 30,000 cores (sec. 3.1 p. 19), for 2018; elsewhere less than about 300 ms per CPU core in Run 2 (2309.05466 sec. 11.4 p. 190); processes are given cores or hyperthreads (2309.05466 sec. 9.5.2 p. 154-155) | `cpu_s_per_event` 0.6 and `farm_cores` 30000 | the time has no basis (core or thread) and the farm has no threads per core. TD4 multiplies input rate and time and compares with the cores: the published limits need 60,000, so a design near them gets `td4_budget_exceeded`, an error outside `illustrative` | optional `threads_per_core` beside `farm_cores`, or a basis of `cpu_s_per_event` (core, thread) | loses information; can refuse a correct design outside `illustrative` |
| 20 | A prescale "can be any value greater than or equal to one" (2007.12539 p. 12) | none of the values used here is fractional | prescales are integers; 1.5 gives a schema error, also with the label `illustrative` | a number that is 0 or at least 1 | refuses a correct design |

## Validator findings (no error)

| severity | finding | count |
| --- | --- | --- |
| unresolved | `trigger_design.input_unresolved` | 94 |
| unresolved | `trigger_design.td0_input_unknown` | 1 |
| warning | `trigger_design.online_inputs_not_stated` | 1 |
| warning | `trigger_design.project_check_required` | 1 |
| warning | `trigger_design.td0_no_output_stream` | 1 |
| warning | `trigger_design.td0_seeds_not_stated` | 1 |
| warning | `trigger_design.td10_input_unknown` | 1 |
| warning | `trigger_design.td11_objective_not_stated` | 1 |
| warning | `trigger_design.td12_multiplicity_not_stated` | 2 |
| warning | `trigger_design.td13_rate_samples_not_stated` | 1 |
| warning | `trigger_design.td1_bias_check_missing` | 2 |
| warning | `trigger_design.td1_input_unknown` | 1 |
| warning | `trigger_design.td1_path_logic_not_stated` | 1 |
| warning | `trigger_design.td1_plan_missing` | 26 |
| warning | `trigger_design.td1_probed_variables_missing` | 26 |
| warning | `trigger_design.td2_budget_share_missing` | 1 |
| warning | `trigger_design.td2_path_not_sized` | 1 |
| warning | `trigger_design.td2_sizing_missing` | 2 |
| warning | `trigger_design.td3_rate_uncertainty_not_stated` | 1 |
| warning | `trigger_design.td4_column_missing` | 7 |
| warning | `trigger_design.td4_input_unknown` | 34 |
| warning | `trigger_design.td4_robustness_not_stated` | 1 |
| warning | `trigger_design.td4_usage_missing` | 5 |
| warning | `trigger_design.td4_usage_without_limit` | 1 |
| warning | `trigger_design.td5_turn_on_missing` | 3 |
| warning | `trigger_design.td5_variable_not_bound` | 27 |

## Remarks

- Read as written, the two software limits do not fit together: 600 ms at 100 kHz needs 60,000 busy cores, and about 30,000 are quoted (gap 19). With the 300 ms per CPU core of 2309.05466 the product is 30,000. That the 600 ms count per thread, with two threads per core, is a reading of ours; no source read says it. The file keeps the value that is stated for 2018.
- Table 3: rate times event size is not the quoted bandwidth (for example 600 Hz and 0.86 MB against 485 MB/s). The file holds the sizes only.
- The text says that the single-muon seed adds up to 40 kHz (p. 66), while Table 11 lists peak rates up to 53 kHz. The file uses Table 11.
- `prescale` 0 stands for "no dedicated trigger enabled"; the source writes no 0. `prescale` 1 stands for "unprescaled" (2006.10165 p. 7: "a prescale value of one in all columns").
- Fig. 3 of 2006.10165 shows prescale columns for 1.5, 1.7 and 2.0e34; the prescales in them are not published there.
- `live_fraction_target` 0.99 is one minus the "below ≈1%" of the source. The charge product of -1 is the numeric form of "opposite sign"; the source writes no number.
- Muon quality comes from 2006.10165 Table 2, for the seeds that both papers list. The scouting table (2403.16134 Table 2) states no quality; `hw_dimuon_mass_window` is in that table only, and has none.
- Tight and Medium follow the definition below Table 2 of 2006.10165, a station count. Sec. 6.6 (p. 15) describes criteria that depend on the track finder: all barrel tracks pass the tight criteria; tracks of the overlap and endcap finders need primitives in at least three layers, and in the endcap one of them in the innermost layer. The file does not hold this detail.
- `probed_variables` of `hw_single_muon` include the station count: the measured efficiency is that of the trigger with Tight quality (2006.10165 Fig. 8 p. 18).
- The probe of the tag-and-probe plan is any second offline muon separated from the tag; it passes when a hardware muon of the triggering bunch crossing matches it (2006.10165 p. 16).
- The hardware seeds of the standard dimuon path are not named in the passages read; `seeds` is left out.
