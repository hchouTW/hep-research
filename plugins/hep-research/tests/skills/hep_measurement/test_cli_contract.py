"""ANA-P2-0: one CLI contract for every hep-measurement script.

--help exits 0; a NaN input exits 2; a malformed file (for scripts that read one) exits 2 without a traceback; a valid
run carries the `status` label. Exit codes follow the repository convention: 0 ok, 1 finding or failed computation,
2 usage or invalid input, 3 incomplete. Synthetic values only.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from core.status import RUN_STATUSES  # noqa: E402
SCRIPTS = ROOT / 'skills' / 'hep-measurement' / 'scripts'
sys.path.insert(0, str(ROOT))
CORE_STATUSES = sorted(json.loads((ROOT / 'contracts' / 'vocab' / 'core.json').read_text(encoding='utf-8'))
                       ['vocabularies']['artifact_statuses'])

HIST = {'edges': [0, 1, 2, 3, 4], 'values': [1, 2, 3, 4]}
NAN_HIST = '{"edges": [0, 1, 2], "values": [1, NaN]}'
SYS_JSON = {'nominal': [10, 20, 30], 'up': [11, 20, 30], 'down': [9, 20, 30]}
SPECTRUM = {'points': [[10, 1.0], [20, 0.18], [40, 0.03], [80, 0.006]]}
CHANGES = {'changes': [{'id': 'c1', 'parameter': 'p', 'old': 1, 'new': 2, 'motivation': 'new calibration',
                        'evidence': {'control_sample': 'Z->ee', 'evidence_ids': [], 'independent_of_signal_region': True},
                        'looked_at': ['control-region data']}]}
TRANSFORM = {'variable': 'rigidity', 'edges': [2, 4, 8], 'values': [1.0, 0.2], 'Z': 2,
             'composition': {'kind': 'fixed', 'isotopes': [{'A': 4, 'fraction': 1.0}]}}
YIELDS = 'region,sample,yield,uncertainty\nSR,ttbar,10.5,1.2\n'
SYST_CSV = ('name,source,effect,applied_via,affected_processes,correlation_key,payload,validation\n'
            'jes,calibration,shape,rerun,all,jes,p,v\n')

PERIODS_CFG = json.dumps({"key": "period", "start_column": "start_s", "duration_column": "duration_s", "live_fraction_column": "live_fraction", "quality_cuts": [], "transmission": {"cutoff_column": "cutoff_gv", "safety_factors": [1.0]}, "x": {"variable": "rigidity", "unit": "GV", "edges": [1, 2, 4]}, "time_edges": [0, 1000], "eras": [{"id": "e1", "start": 0, "end": 1000}]})
PERIODS = 'period,start_s,duration_s,live_fraction,cutoff_gv\np1,0,100,0.9,1.5\n'
ISO_CFG = json.dumps(dict(json.loads((ROOT / 'skills' / 'hep-measurement' / 'assets' / 'isotope-fraction.example.json')
                                     .read_text(encoding='utf-8')), mc_events_per_isotope=2000))
ISO_DATA = json.dumps({'bins': [[3] * 15, [3] * 15]})
AFG_CFG = json.dumps({'generation': {'surface': 'plane', 'area_m2': 1.0, 'angular': 'cosine', 'n_generated': 100,
                                     'spectrum': {'kind': 'power-law', 'index': 2.0, 'x_min': 1, 'x_max': 8}},
                      'x': {'variable': 'rigidity', 'unit': 'GV', 'edges': [1, 2, 4, 8]}})
AFG_EVENTS = 'x\n1.5\n3.0\n'
ANI_EVENTS = 'ra_deg\n10.0\n200.0\n300.0\n'

# script: (valid args, NaN args, malformed-file args or None, how the status is reported)
# '{f}' is replaced by a file written from the given text; a dict of texts writes one file per placeholder ('{f}',
# '{g}'). 'json' reports the status label under status; 'run-json' (core/status.py, F-04) a run status under status
# and the label under status_label.
METHODS = json.dumps({'analyses': [{'id': 'fit', 'values': [100.0], 'sigmas': [5.0]},
                                   {'id': 'count', 'values': [110.0], 'sigmas': [13.0]}], 'sigma_0': [3.0]})
CASES = {
    'extract_names.py': ((['--surface', 'N9', '--root', str(ROOT / 'skills' / 'hep-measurement' / 'assets'), '--out',
                           'inv.json'], None), (['--surface', 'N99', '--root', '.', '--out', 'inv.json'], None), None,
                         'run-json'),
    'anisotropy.py': ((['harmonic', '--events', '{f}'], ANI_EVENTS), (['harmonic', '--events', '{f}'], 'ra_deg\nnan\n'),
                      (['harmonic', '--events', '{f}'], 'ra_deg\n"x'), 'run-json'),
    'acceptance_from_generation.py': ((['--config', '{f}', '--events', '{g}'], {'{f}': AFG_CFG, '{g}': AFG_EVENTS}),
                                      (['--config', '{f}', '--events', '{g}'],
                                       {'{f}': AFG_CFG.replace('"area_m2": 1.0', '"area_m2": NaN'), '{g}': AFG_EVENTS}),
                                      (['--config', '{f}', '--events', '{g}'], {'{f}': '{"generation": ', '{g}': AFG_EVENTS}),
                                      'run-json'),
    'check_systematic_variations.py': ((['--json', '{f}'], json.dumps(SYS_JSON)),
                                       (['--json', '{f}'], '{"nominal": [1, NaN], "up": [1, 2], "down": [1, 2]}'),
                                       (['--json', '{f}'], '{"nominal": [1, 2'), 'json'),
    'collection_time.py': ((['accumulate', '--config', '{f}', '{g}'], {'{f}': PERIODS_CFG, '{g}': PERIODS}),
                           (['accumulate', '--config', '{f}', '{g}'],
                            {'{f}': PERIODS_CFG.replace('"time_edges": [0, 1000]', '"time_edges": [0, NaN]'),
                             '{g}': PERIODS}),
                           (['accumulate', '--config', '{f}', '{g}'], {'{f}': '{"key": ', '{g}': PERIODS}), 'run-json'),
    'cosmic_ray_flux.py': ((['--counts', '4', '--exposure', '2e7', '--bin-width', '700', '--bin-width-unit', 'GV'], None),
                           (['--counts', '4', '--exposure', 'nan', '--bin-width', '700', '--bin-width-unit', 'GV'], None),
                           None, 'json'),
    'counting_reference.py': ((['--observed', '3', '--background', '1'], None),
                              (['--observed', '3', '--background', 'nan'], None), None, 'json'),
    'cr_spectrum_powerlaw_fit.py': ((['--input', '{f}'], json.dumps(SPECTRUM)),
                                    (['--input', '{f}'], '{"points": [[10, NaN], [20, 1], [30, 0.5]]}'),
                                    (['--input', '{f}'], '{"points": [[10, 1]'), 'json'),
    'geomagnetic_cutoff.py': ((['--latitude', '40'], None), (['--latitude', 'nan'], None), None, 'json'),
    'make_yield_table.py': ((['--input', '{f}', '--status', 'synthetic'], YIELDS),
                            (['--input', '{f}', '--status', 'synthetic'], 'region,sample,yield\nSR,ttbar,nan\n'),
                            (['--input', '{f}', '--status', 'synthetic'], 'region,sample\nSR,ttbar\n'), 'text'),
    'mask_blinded_bins.py': ((['--hist', '{f}', '--low', '1', '--high', '2'], json.dumps(HIST)),
                             (['--hist', '{f}', '--low', '1', '--high', '2'], NAN_HIST),
                             (['--hist', '{f}', '--low', '1', '--high', '2'], '{"edges": [0, 1'), 'json'),
    'orbit_averaged_geomagnetic_cutoff.py': ((['--inclination', '51.6', '--n-samples', '50'], None),
                                             (['--inclination', 'nan'], None), None, 'json'),
    'particle_ratio_with_uncertainty.py': ((['--n1', '3', '--sigma1', '1.7', '--n2', '5', '--sigma2', '2.2'], None),
                                           (['--n1', 'nan', '--sigma1', '1', '--n2', '5', '--sigma2', '2'], None),
                                           None, 'json'),
    'review_analysis_change.py': ((['{f}'], json.dumps(CHANGES)),
                                  (['{f}'], '{"changes": [{"id": "c", "old": NaN}]}'),
                                  (['{f}'], '{"changes": ['), 'json'),
    'compare_analyses.py': ((['bounds', '--input', '{f}'], METHODS),
                            (['bounds', '--input', '{f}'], METHODS.replace('13.0', 'NaN')),
                            (['bounds', '--input', '{f}'], '{"analyses": ['), 'run-json'),
    'review_measurement_spec.py': ((['{f}'], (ROOT / 'skills/hep-measurement/assets/measurement_spec.template.json').read_text()),
                                   (['{f}'], '{"artifact_type": "measurement-spec", "x": NaN}'),
                                   (['{f}'], '{"artifact_type": '), 'json'),
    'solar_modulation_force_field.py': ((['--modulate', '--energy', '1', '--mass', '0.938272', '--charge', '1',
                                          '--phi', '0.5', '--lis-normalization', '1e4', '--lis-index', '2.7'], None),
                                        (['--modulate', '--energy', '1', '--mass', '0.938272', '--charge', '1',
                                          '--phi', '0.5', '--lis-normalization', '1e4', '--lis-index=nan'], None),
                                        (['--modulate', '--energy', '1', '--mass', '0.938272', '--charge', '1',
                                          '--phi', '0.5', '--lis-table', '{f}'], '{"variable": '),
                                        'json'),
    'solar_modulation_models.py': ((['modulate', '--model', 'force-field', '--param', 'phi_gv=0.5', '--energy', '1',
                                     '--mass', '0.938272', '--charge', '1', '--lis-normalization', '1e4',
                                     '--lis-index', '2.7'], None),
                                    (['modulate', '--model', 'force-field', '--param', 'phi_gv=nan', '--energy', '1',
                                      '--mass', '0.938272', '--charge', '1', '--lis-normalization', '1e4',
                                      '--lis-index', '2.7'], None),
                                    (['modulate', '--model', 'force-field', '--param', 'phi_gv=0.5', '--energy', '1',
                                      '--mass', '0.938272', '--charge', '1', '--lis-table', '{f}'], '{"variable": '),
                                    'json'),
    'spectrum_transform.py': ((['{f}', '--to', 'kinetic_energy_per_nucleon'], json.dumps(TRANSFORM)),
                              (['{f}', '--to', 'kinetic_energy_per_nucleon'], json.dumps(TRANSFORM).replace('0.2', 'NaN')),
                              (['{f}', '--to', 'kinetic_energy_per_nucleon'], '{"variable": '), 'run-json'),
    'isotope_fraction.py': ((['fit', '--config', '{f}', '--data', '{g}', '--seed', '1', '--no-nuisances'],
                             {'{f}': ISO_CFG, '{g}': ISO_DATA}),
                            (['fit', '--config', '{f}', '--data', '{g}', '--seed', '1', '--no-nuisances'],
                             {'{f}': ISO_CFG, '{g}': ISO_DATA.replace('3', 'NaN', 1)}),
                            (['fit', '--config', '{f}', '--data', '{g}', '--seed', '1'], {'{f}': ISO_CFG, '{g}': '{"bins": ['}),
                            'run-json'),
    'systematics_table_tex.py': ((['--input', '{f}', '--status', 'synthetic'], SYST_CSV),
                                 (['--input', '{f}', '--status', 'synthetic'], SYST_CSV.replace(',p,v', ',nan,v')),
                                 (['--input', '{f}', '--status', 'synthetic', '--columns', 'nonexistent'], SYST_CSV),
                                 'text'),
}


def run(script, spec):
    args, text = spec
    with tempfile.TemporaryDirectory() as tmp:
        texts = text if isinstance(text, dict) else {} if text is None else {'{f}': text}
        for k, (placeholder, body) in enumerate(texts.items()):
            f = Path(tmp) / f'input{k}.txt'
            f.write_text(body, encoding='utf-8')
            args = [str(f) if a == placeholder else a for a in args]
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPTS / script), *args], capture_output=True,
                              text=True, timeout=120, cwd=tmp)


class CliContractTests(unittest.TestCase):
    def test_every_script_is_covered(self):
        self.assertEqual(sorted(p.name for p in SCRIPTS.glob('*.py')), sorted(CASES))

    def test_help_documents_status_and_exit_codes(self):
        for script in CASES:
            with self.subTest(script=script):
                p = run(script, (['--help'], None))
                self.assertEqual(p.returncode, 0, p.stderr)
                text = ' '.join(p.stdout.split()).lower()
                self.assertIn('exit code', text)
                self.assertIn('status', text)

    def test_valid_run_carries_status(self):
        for script, (valid, _, _, kind) in CASES.items():
            with self.subTest(script=script):
                p = run(script, valid)
                self.assertIn(p.returncode, (0, 1), p.stderr)
                if kind == 'json':
                    self.assertIn(json.loads(p.stdout)['status'], CORE_STATUSES)
                elif kind == 'run-json':
                    doc = json.loads(p.stdout)
                    self.assertIn(doc['status'], RUN_STATUSES)
                    self.assertIn(doc['status_label'], CORE_STATUSES)
                else:
                    self.assertTrue('synthetic' in p.stdout.lower(), p.stdout)

    def test_nan_input_exits_2(self):
        for script, (_, nan, _, _) in CASES.items():
            with self.subTest(script=script):
                p = run(script, nan)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertNotIn('Traceback', p.stderr)

    def test_malformed_file_exits_2_without_traceback(self):
        for script, (_, _, bad, _) in CASES.items():
            if bad is None:
                continue
            with self.subTest(script=script):
                p = run(script, bad)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertNotIn('Traceback', p.stderr)
                self.assertTrue(p.stderr.strip())
                self.assertIn('error', p.stderr.strip().splitlines()[-1].lower())  # the reason is one line

    def test_status_lists_match_the_core_vocabulary(self):
        sys.path.insert(0, str(SCRIPTS))
        import importlib
        for name in ('cosmic_ray_flux', 'counting_reference', 'cr_spectrum_powerlaw_fit', 'geomagnetic_cutoff',
                     'mask_blinded_bins', 'particle_ratio_with_uncertainty', 'review_analysis_change',
                     'review_measurement_spec',
                     'solar_modulation_force_field', 'check_systematic_variations', 'make_yield_table'):
            with self.subTest(script=name):
                self.assertEqual(sorted(importlib.import_module(name).STATUSES), CORE_STATUSES)
        import systematics_table_tex
        self.assertEqual(sorted(set(systematics_table_tex.STATUSES) - {'published'}), CORE_STATUSES)

    def test_flux_tool_contract_failure_states_match(self):
        contract = json.loads((ROOT / 'contracts' / 'tool_contracts' / 'cosmic_ray_flux.json').read_text(encoding='utf-8'))
        declared = {f['exit_code'] for f in contract['operations'][0]['failure_states']}
        self.assertEqual(declared, {1, 2, 3})


if __name__ == '__main__':
    unittest.main()
