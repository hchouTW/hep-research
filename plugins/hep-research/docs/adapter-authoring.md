# Writing an adapter

An adapter connects the plugin to an external tool (pyhf, CMS Combine, ROOT, uproot, a generator, a recasting
framework). It is optional: no skill or core module may require one, and everything mandatory works without it.

## Layout

```
adapters/<name>/
  adapter.json   # declaration, checked by tests/adapters/test_adapter_declarations.py
  assets/        # templates and starting points
  tests/         # tests that run the tool (needed before any status above "proposed")
```

## adapter.json

| Field | Content |
|---|---|
| `id` | `adapter:<name>`, the name profiles use in `adapters.required` / `adapters.optional` |
| `version` | SemVer of the adapter |
| `status` | a capability state from `contracts/vocab/core.json` (`proposed`, `documented`, `demonstrated-on-synthetic-data`, `tested-in-declared-environment`, `unavailable`) |
| `purpose` | one sentence |
| `tools` | each tool with its own `status` and the versions it was actually run with (`tested_versions`, empty until run) |
| `environment` | where the tests ran (OS, Python, tool builds), or "none declared" |
| `assets`, `tests` | relative paths; every listed file must exist |
| `owner_skill` | the core skill that owns the method the adapter executes |
| `provider` | optional (contracts 3.14.0): one cr-provider/1 declaration or a list (schema `contracts/schemas/cr_provider.json#/$defs/declaration`): `id`, `entrypoint` (relative to the adapter folder), `protocol` `cr-provider/1`, `domain` (canonical parameter names, each `{min, max}`), optional `axis_ranges`, `observables`, `axes` (`rigidity`, `ekn`, and `energy` from CV-G3), `decomposable`, `deterministic`, `output_units`, optional `version` (default: the adapter's), optional `modulation` (contracts 3.15.0; below), optional `observable_semantics` and `wants` (CV-G3; below). A `profile.json` takes the same field. `tools/provider_registry.py` builds the registry from these fields; the declaration test checks them |

## Provider entrypoints (cr-provider/1)

A propagation provider (a closed form, an external code, an emulator) answers requests of the protocol
`cr-provider/1`: parameter points in the canonical parameter names, observables with bins on the `rigidity` (GV),
`ekn` (GeV/n) or `energy` (GeV, CV-G3) axis, and `want` limited to `lis`, `components` and `isotopic-lis`. Providers never modulate unless the declaration
carries a `modulation` block (contracts 3.15.0, `validate.MODULATION_FROM`) that names the force-field model, the
implementation, the `phi_<period>_gv` parameters it reads (each in the domain, and every `phi_<period>_gv` of the domain
listed) and a passing conformance result: at a reference point the provider's modulated output equals the plugin's
force-field tool applied to its own isotopic LIS within a tolerance no looser than 1e-3
(`python3 tools/provider_registry.py --conformance PROVIDER_ID`), recorded with the provider version the gate ran at
(`result.provider_version`, contracts 3.16.0): the registry refuses a declaration whose result names another version
than the provider's, so a provider version bump means rerunning the gate and declaring its new result. Without the
block a top-of-atmosphere prediction is an invalid response; with it a point carrying two modulation parameters is
refused (modulated twice). A provider whose behaviour changes takes a new `version`: the cache key (the point hash)
includes it, so values cached under the old version are never served for the new one. The entrypoint
is a
Python script that declares itself and calls `core.provider.entrypoint.provider_main(declaration, evaluate_point)`;
that gives it `--request R --response S`, `--serve` (JSON Lines) and `--allow-outside-validated-range`, and applies
the protocol's refusals (out-of-domain, unsupported-want, ...) before `evaluate_point` runs. Callers never search for
providers: they pass the registry written by `python3 tools/provider_registry.py --write "$CRPROP_OUT/registry.json"`
(not committed) to `core.provider.runner.ProviderRunner` or `python3 core/provider/runner.py --provider-registry`;
only listed entrypoints run, a cache under a caller-given folder is keyed by the point hash, and a crash is reported
as `failed` with the reason. The closed-form provider of the `cr-secondary-ratio` theory profile
(`scripts/provider.py`) is the worked example.

Observables, axes and the isotopic LIS (CV-G3, planned as the contracts minor after 3.29.0; the core minor on top of `CORE_VERSION` 2.0.0; numbers set at CP1; cr-flux-fits work package
G3). A declaration may describe each observable in `observable_semantics`: `quantity` (`flux`, `ratio` or `fraction`),
`species` (`[{name, charge_sign}]`, `charge_sign` `pos` or `neg`; one species for a flux, numerator and denominator for a
ratio, the numerator's species then the other terms of the sum for a fraction), `axis` (the axes it is served on, among
the declared `axes`), `level` (`lis` and/or `top-of-atmosphere`, the latter only with a `modulation` block) and
`bin_semantics` (`point`, `bin-averaged`, `bin-integrated`). A fraction is the bin-integrated num/(sum of its terms)
(r3 P2 extended): it is declared `bin-integrated`, and when its terms' fluxes come in the same result the runner checks
that it equals the integral of the first term over the sum of the terms' integrals within 1e-12; a fraction formed at
a representative energy, or as the bin average of the pointwise fraction, is an invalid response. `wants` lists the
items served (default `lis`, plus `components` for a decomposable provider); `isotopic-lis` is served only when listed,
any other provider refuses it with `unsupported-want`. With `isotopic-lis` a result carries `isotopic_lis`: the
unmodulated per-isotope tables behind each requested observable (`variable` `kinetic_energy_per_nucleon`, `unit` GeV/n,
`flux_unit`, `isotopes` nuclide -> `{charge, mass_number, ekn, flux}`, `observables` `[{id, numerator, denominator}]`
in request order), for fit-side modulation per isotope (P17); a point with a nonzero `phi_<period>_gv` cannot ask for it
(`invalid-request`). The new requirements apply only to a declaration that uses `quantity`, `axis`, `level` or
`isotopic-lis`: it gives `bin_semantics` for every observable, its predictions must carry the declared quantity,
bin_semantics and level and the unit of the requested axis (`core.provider.protocol.check_semantics`), and
`propagation_fit.py` then needs `bin_semantics` on both sides; a declaration without them validates and runs as before.
The period of every `phi_<period>_gv` follows the grammar of `core/provider/periods.py` (a Bartels rotation `br<NNNN>`,
a year `YYYY`, a year range `YYYY_YYYY`, a date range `YYYY_MM[_DD]_to_YYYY_MM[_DD]`, or `p<N>` for synthetic
configurations): time only, never a charge sign (a dataset entry carries `charge_sign` per term instead). The USINE
provider (`assets/usine_provider.py`) is the worked example of `isotopic-lis`: its tables are those of its conformance
hook `isotope_tables`.

Conformance (PRV-1, PRV-2) is the same for every provider. An adapter's test module adds one class:

```python
from tests.core.provider_conformance import ProviderConformance

class UsineProviderConformance(ProviderConformance, unittest.TestCase):
    PROVIDER_ID = "usine"            # the id in the adapter.json provider field
    REQUEST = {...}                  # one small in-domain request at the registered provider_version
    def unavailable_reason(self):    # skip, with the reason, when the external code is not installed
        return None if os.environ.get("HEP_USINE_BIN") else "HEP_USINE_BIN unset"
```

It writes a fresh registry, runs `core/provider/conformance.py` (direct single-shot and `--serve` calls, the
unsupported-want, out-of-domain and outside-validated-range cases, the unregistered refusal and the runner) and
validates every response against the contract schema. The same checks run from the command line:
`python3 core/provider/conformance.py --provider-registry R --provider ID --request REQUEST.json` (exit 0 pass,
1 a check failed). A profile's tests may not import the plugin's `tests` package, so they call
`core.provider.conformance.run_conformance` and the schema directly (see that profile's `tests/test_provider.py`).

## Honesty rules

- A tool status above `documented` needs tests that run the tool, a declared environment, and tested versions; a
  tool not run lists no versions. The adapter status is the lowest of its tools' statuses. The declaration test
  fails otherwise.
- Never name a tool, version or feature as supported unless a test ran it. Untested names stay `proposed`.
- A missing tool at run time yields an artifact with status `failed` and the reason, never a silent fallback.
- Outputs pass through the plugin's contracts (`contracts/validate.py`), so the comparison gate and status labels
  apply to adapter results like any other.
- Keep the capability matrix row (`docs/capability-matrix.md`) in step with `adapter.json`; a test compares them.

## Changing an adapter

Bump its version, rerun its tests in the declared environment, record the run in `VALIDATION.md` (date, commit,
environment, command, result), and update the matrix. A tool upgrade that changes numbers beyond the declared
tolerance is a breaking change.

`adapters/pyhf-combine` is `demonstrated-on-synthetic-data`: its pyhf part with pyhf 0.7.6 and its Combine part with
Combine 11.1.0 (conda-forge, ROOT 6.40.04 and 6.36.14 builds), which the Combine test reaches through `HEP_COMBINE_WRAPPER`. `adapters/root-uproot` is `demonstrated-on-synthetic-data`
(ROOT 6.40.04, uproot 5.7.6, awkward 2.14.0); its ROOT tests find ROOT through `HEP_ROOT_PYTHON` or `HEP_ROOT_CONFIG`.

`adapters/batch-schedulers` is `demonstrated-on-synthetic-data`: HTCondor 24.12.16 (CERN) and Slurm 24.05.1 (NSTCCore)
each ran synthetic campaigns; the fake schedulers in `tests/adapters/batch_shims/` alone cannot raise a tool above
`documented`; real-tool tests are gated by `HEP_SLURM_TEST=1` / `HEP_HTCONDOR_TEST=1` plus `HEP_SLURM_CONFIG` /
`HEP_HTCONDOR_CONFIG` naming a user-reviewed configuration. `adapters/literature-lookup` (owned by hep-citations) opens
network connections: it states the hosts in `environment`, reaches them only when run live
(never under `--replay` or in its offline tests, which patch `urlopen` to fail), reads the ADS token from the
environment and never records it; its live smoke test runs only with `HEP_LIVE_LOOKUP_TEST=1`. `adapters/crdb` (owned by hep-theory, `tested-in-declared-environment` on CRDB V4.2) also opens network
connections, to `lpsc.in2p3.fr` and only in its `fetch` command; it has no default experiment filter (an experiment profile
passes its own), labels every row secondary and writes a provenance sidecar. CRDB is a secondary compilation: HEPData
records or the paper's tables are primary, and a CRDB value is a cross-check or a fallback labelled secondary. `adapters/cr-propagation` (owned by hep-computing) is `proposed` because GALPROP and USINE are; its DRAGON2 tool is `tested-in-declared-environment` (commit cd588707 built from source on E2): `dragon2_run.py` builds a run directory from a JSON spec without touching the DRAGON2 tree and records the run as a `computational-run`, and `dragon2_to_prediction.py` turns each run into one grid-node `prediction`; its offline tests replay recorded runs and the live rerun needs `HEP_DRAGON2_LIVE_TEST=1` with `HEP_DRAGON2_BIN` and `HEP_DRAGON2_DATA`. Python code in an adapter may import only `core` and `contracts`.
