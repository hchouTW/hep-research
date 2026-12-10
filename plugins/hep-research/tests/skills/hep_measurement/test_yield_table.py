"""CLI tests for <plugin root>/skills/hep-measurement/scripts/make_yield_table.py, including its error paths.

Run from the skill directory: python3 -m unittest discover -s tests -v
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # plugin root (tests/skills/<skill>/<this file>)
SCRIPT = ROOT / 'skills/hep-measurement/scripts/make_yield_table.py'


def run(csv_text=None, path=None, *extra):
    with tempfile.TemporaryDirectory() as tmp:
        if path is None:
            path = Path(tmp) / 'yields.csv'
            path.write_text(csv_text, encoding='utf-8')
        return subprocess.run([sys.executable, str(SCRIPT), '--input', str(path), '--status', 'synthetic', *extra],
                              capture_output=True, text=True, timeout=600)


class YieldTableTests(unittest.TestCase):
    def test_groups_by_region_and_sorts_samples(self):
        proc = run('region,sample,yield,uncertainty\nSR,ttbar,10.5,1.2\nCR,wjets,100,10\nSR,data,12,\n')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertLess(out.index('## CR'), out.index('## SR'))
        self.assertLess(out.index('| data |'), out.index('| ttbar |'))
        self.assertIn('| ttbar | 10.500 +/- 1.200 |', out)
        self.assertIn('| data | 12.000 |', out)  # blank uncertainty -> value only

    def test_negative_yield_is_reported_not_clipped(self):
        # Signed NLO weights can give a negative weighted yield; it must pass through unchanged.
        proc = run('region,sample,yield\nSR,ttV,-0.4\n', None, '--precision', '1')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('| ttV | -0.4 |', proc.stdout)

    def test_missing_required_column_fails(self):
        proc = run('region,sample\nSR,ttbar\n')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing required columns: ['yield']", proc.stderr)

    def test_missing_file_fails(self):
        proc = run(path=Path('/nonexistent/yields.csv'))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('does not exist', proc.stderr)

    def test_empty_file_fails(self):
        proc = run('')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('missing a header row', proc.stderr)

    def test_non_numeric_yield_fails(self):
        proc = run('region,sample,yield\nSR,ttbar,abc\n')
        self.assertNotEqual(proc.returncode, 0)

    def test_errors_are_reported_without_traceback(self):
        for proc in (run(path=Path('/nonexistent/yields.csv')), run(''), run('region,sample\nSR,ttbar\n'),
                     run('region,sample,yield\nSR,ttbar,abc\n')):
            self.assertEqual(proc.returncode, 2)  # P2-0: invalid input is exit 2
            self.assertNotIn('Traceback', proc.stderr)
            self.assertTrue(proc.stderr.startswith('make_yield_table.py: error: '), proc.stderr)


EXAMPLE = ROOT / 'skills/hep-measurement/assets/cutflow.synthetic.json'


def run_cutflow(doc=None, *extra, status='synthetic', path=None, script=SCRIPT):
    """make_yield_table.py --cutflow on the shipped example (doc None) or on a document written to a temporary file."""
    with tempfile.TemporaryDirectory() as work_dir:
        if path is None and doc is not None:
            path = Path(work_dir) / 'cutflow.json'
            path.write_text(json.dumps(doc), encoding='utf-8')
        return subprocess.run([sys.executable, '-I', '-B', str(script), '--cutflow', str(path or EXAMPLE),
                               '--status', status, *extra], capture_output=True, text=True, timeout=600)


def example_without_events():
    doc = json.loads(EXAMPLE.read_text(encoding='utf-8'))
    del doc['samples'][0]['events']
    return doc


class CutflowInputTests(unittest.TestCase):
    """hep-statistics R10b: make_yield_table.py reads cutflow/1 (R10 acceptance; R10a design section 8)."""

    def test_reads_the_shipped_example(self):
        proc = run_cutflow(None, '--totals')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertTrue(out.startswith('Status: synthetic'))
        self.assertLess(out.index('## cr_ttbar_njet_eq3'), out.index('## sr_njet_ge4'))
        self.assertIn('| ttbar_synthetic | synthetic | 8640.000 +/- 254.558 |', out)   # sqrt(64800)
        self.assertIn('| ttbar_synthetic | synthetic | 5472.000 +/- 197.454 |', out)   # sqrt(38988)
        self.assertIn('| pseudo_data | synthetic | 9050 |', out)                       # data: no uncertainty
        self.assertIn('| **Total (mc)** |  | 8640.000 +/- 254.558 |', out)
        self.assertNotIn('labels differ', out)

    def test_masked_entry_is_never_a_number(self):
        proc = run_cutflow(None)
        self.assertIn('| pseudo_data | synthetic | masked (blinded) |', proc.stdout)
        self.assertNotIn('6050', proc.stdout)            # 15100 - 9050: the recoverable value is not printed

    def test_label_column_and_difference_line(self):
        proc = run_cutflow(None, status='preliminary')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('Status: preliminary', proc.stdout)
        self.assertIn('labels differ: ttbar_synthetic: synthetic, pseudo_data: synthetic', proc.stdout)

    def test_steps_and_not_applicable(self):
        proc = run_cutflow(None, '--step', 'all_generated', '--step', 'njet_ge3')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        head = proc.stdout.split('## njet_ge3')[0]
        self.assertIn('| ttbar_synthetic | synthetic | 48000.000 +/- 600.000 |', head)
        self.assertNotIn('pseudo_data', head)            # not-applicable at the root: left out
        self.assertIn('| pseudo_data | synthetic | 15100 |', proc.stdout)
        proc = run_cutflow(None, '--step', 'no_such_step')
        self.assertEqual(proc.returncode, 2)
        self.assertIn('no_such_step', proc.stderr)

    def test_total_not_available_when_an_mc_entry_is_masked(self):
        doc = example_without_events()
        doc['samples'][0]['yields']['sr_njet_ge4'] = {'masked': {'reason': 'blinded'}}
        del doc['samples'][0]['weight_products']
        proc = run_cutflow(doc, '--totals')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('total not available: ttbar_synthetic masked', proc.stdout)

    def test_published_sample_shows_its_stated_uncertainty(self):
        doc = example_without_events()
        doc['samples'].append({'name': 'paper', 'kind': 'published', 'status_label': 'user-supplied',
                               'weights': 'signed', 'source': 'synthetic table',
                               'yields': {'cr_ttbar_njet_eq3': {'sumw': 8600.0, 'uncertainty': 300.0},
                                          'sr_njet_ge4': {'sumw': 5400.0},
                                          **{k: {'missing': 'not-applicable'}
                                             for k in ('all_generated', 'mass_window_100_300', 'njet_ge3')}}})
        proc = run_cutflow(doc, '--totals')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('| paper | user-supplied | 8600.000 +/- 300.000 |', proc.stdout)
        self.assertIn('| paper | user-supplied | 5400.000 |', proc.stdout)
        self.assertIn('| **Total (mc)** |  | 8640.000 +/- 254.558 |', proc.stdout)   # published not added

    def test_rejected_cutflow_exits_2(self):
        doc = example_without_events()
        doc['samples'][1]['yields']['njet_ge3']['n'] = 42000
        proc = run_cutflow(doc)
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr.startswith('make_yield_table.py: error: '), proc.stderr)
        self.assertIn('cf03_count_rises', proc.stderr)
        self.assertEqual(proc.stdout, '')

    def test_incomplete_cutflow_exits_3(self):
        doc = example_without_events()
        del doc['samples'][0]['yields']['sr_njet_ge4']['sumw2']
        proc = run_cutflow(doc)
        self.assertEqual(proc.returncode, 3)
        self.assertIn('cf04_sumw2_missing', proc.stderr)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1)
        self.assertEqual(proc.stdout, '')

    def test_missing_and_malformed_cutflow_exit_2(self):
        proc = run_cutflow(path=Path('/nonexistent/cutflow.json'))
        self.assertEqual(proc.returncode, 2)
        self.assertIn('does not exist', proc.stderr)
        with tempfile.TemporaryDirectory() as work_dir:
            bad = Path(work_dir) / 'c.json'
            bad.write_text('{"schema": ', encoding='utf-8')
            proc = run_cutflow(path=bad)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn('Traceback', proc.stderr)

    def test_copy_outside_the_plugin_exits_3_in_cutflow_mode_only(self):
        with tempfile.TemporaryDirectory() as work_dir:
            copy_ = Path(work_dir) / 'a' / 'b' / 'c' / 'make_yield_table.py'
            copy_.parent.mkdir(parents=True)
            copy_.write_text(SCRIPT.read_text(encoding='utf-8'), encoding='utf-8')
            proc = run_cutflow(None, script=copy_)
            self.assertEqual(proc.returncode, 3, proc.stderr)
            self.assertIn('needs the hep-research contracts package', proc.stderr)
            csv_path = Path(work_dir) / 'y.csv'
            csv_path.write_text('region,sample,yield\nSR,ttbar,1\n', encoding='utf-8')
            proc = subprocess.run([sys.executable, '-I', '-B', str(copy_), '--input', str(csv_path), '--status',
                                   'synthetic'], capture_output=True, text=True, timeout=600)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_input_and_cutflow_are_exclusive_and_step_needs_cutflow(self):
        proc = subprocess.run([sys.executable, str(SCRIPT), '--status', 'synthetic'], capture_output=True, text=True,
                              timeout=600)
        self.assertEqual(proc.returncode, 2)
        proc = run('region,sample,yield\nSR,ttbar,1\n', None, '--step', 'SR')
        self.assertEqual(proc.returncode, 2)
        self.assertIn('--step needs --cutflow', proc.stderr)


if __name__ == '__main__':
    unittest.main()
