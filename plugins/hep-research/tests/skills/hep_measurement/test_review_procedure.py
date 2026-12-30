"""ANA-P0-3: the generic measurement-review procedure. The template carries the three verdict values; the synthetic
defective spec fails the validator with exactly the defects the worked review ranks. Synthetic values only."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / 'skills' / 'hep-measurement'
sys.path.insert(0, str(ROOT))
from contracts.validate import validate_artifact  # noqa: E402

VERDICTS = ('blocked', 'needs-work', 'acceptable-with-open-inputs')


class ReviewProcedureTests(unittest.TestCase):
    def test_template_has_the_three_verdicts(self):
        text = (SKILL / 'assets' / 'measurement-review-template.md').read_text(encoding='utf-8')
        for v in VERDICTS:
            self.assertIn(f'`{v}`', text)

    def test_reference_defines_the_scale_once(self):
        text = (SKILL / 'references' / 'review-and-artifacts.md').read_text(encoding='utf-8')
        for v in VERDICTS:
            self.assertIn(f'- `{v}`:', text)

    def test_worked_review_lists_exactly_the_validator_findings(self):
        text = (SKILL / 'references' / 'review-and-artifacts.md').read_text(encoding='utf-8')
        listed = set(re.search(r'<!-- worked-review-codes: (.*?) -->', text).group(1).split())
        doc = json.loads((SKILL / 'assets' / 'review-example.synthetic.json').read_text(encoding='utf-8'))
        rep = validate_artifact(doc)
        self.assertFalse(rep.ok)
        found = {f.code for f in rep.findings if f.severity in ('error', 'unresolved')}
        self.assertEqual(found, listed)
        self.assertIn('Verdict: `blocked`', text)

    def test_skill_links_the_procedure(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        self.assertIn('references/review-and-artifacts.md', text)

    def test_profile_module_links_the_generic_procedure(self):
        text = (ROOT / 'profiles' / 'experiments' / 'ams-02' / 'modules' / 'methods' / 'analysis-artifacts.md').read_text(
            encoding='utf-8')
        self.assertIn('skills/hep-measurement/references/review-and-artifacts.md', text)


class ReviewScriptTests(unittest.TestCase):
    def test_draft_ranks_like_the_worked_review(self):
        sys.path.insert(0, str(SKILL / 'scripts'))
        import review_measurement_spec as rms
        doc = json.loads((SKILL / 'assets' / 'review-example.synthetic.json').read_text(encoding='utf-8'))
        out = rms.draft(doc)
        self.assertEqual(out['verdict'], 'blocked')
        self.assertEqual([d['code'] for d in out['defects']][:2],
                         ['measurement.normalization_double_counted', 'measurement.blinding_mask_missing'])
        template = json.loads((SKILL / 'assets' / 'measurement_spec.template.json').read_text(encoding='utf-8'))
        self.assertEqual(rms.draft(template)['verdict'], 'acceptable-with-open-inputs')
        self.assertIn('## Verdict', rms.markdown(out, 'x', 'synthetic'))

    def test_markdown_prints_the_warnings(self):
        """Every warning a spec triggers is printed, in the template's order; without warnings there is no section."""
        sys.path.insert(0, str(SKILL / 'scripts'))
        import review_measurement_spec as rms
        doc = json.loads((SKILL / 'assets' / 'worked-spec.cosmic-ray.synthetic.json').read_text(encoding='utf-8'))
        clean = rms.draft(doc)
        self.assertEqual(clean['warnings'], [])
        headings = [line for line in rms.markdown(clean, 'x', 'synthetic').splitlines() if line.startswith('#')]
        self.assertEqual(headings, ['# Measurement review: x', '## Verdict', '## Defects, largest impact first',
                                    '## Unresolved inputs', '## Not reviewed'])
        ext = doc['extension']
        pair = {'kind': 'subset', 'outcome': 'passed'}
        ext['cross_checks'] = [{'name': 'a', **pair, 'disposition': 'folded-into-systematic'},
                               {'name': 'b', **pair, 'disposition': 'real-effect-corrected'}]
        ext['method_validation_plan'] = [{'test': 'spurious-signal', 'threshold': 0.2}]
        ext['corrections'][0]['proxy_species'] = 'deuteron'
        ext['corrections'][0].pop('evidence_ids', None)
        ext['systematics'][0]['proposed_scheme'] = [{'model': 'guess'}]
        review = rms.draft(doc)
        codes = {w['code'] for w in review['warnings']}
        self.assertLessEqual({'crosscheck.passed_folded_into_systematic', 'crosscheck.disposition_mismatch',
                              'methodval.injection_plan_missing', 'signal.efficiency_unvalidated',
                              'covscheme.model_invalid'}, codes)
        text = rms.markdown(review, 'x', 'synthetic')
        section = text.split('\n## Warnings\n')[1].split('\n## ')[0]
        for warning in review['warnings']:
            with self.subTest(code=warning['code']):
                self.assertIn(f"- `{warning['field']}` ({warning['code']}): {warning['message']}\n", section)
        self.assertEqual(section.count('\n- '), len(review['warnings']))
        printed = [line for line in text.splitlines() if line.startswith('## ')]
        template = (SKILL / 'assets' / 'measurement-review-template.md').read_text(encoding='utf-8')
        self.assertEqual(printed, [line for line in template.splitlines()
                                   if line.startswith('## ') and line != '## Proposals'])

    def test_markdown_keeps_user_text_on_one_line(self):
        """A line break in a name must not start a heading, and a bar must not split a cell of the table."""
        sys.path.insert(0, str(SKILL / 'scripts'))
        import review_measurement_spec as rms
        name = 'a|b\n\n## Verdict'
        finding = {'field': name, 'evidence': name, 'message': name, 'why': name, 'owner': name, 'code': 'c', 'rank': 1}
        text = rms.markdown({'verdict': 'blocked', 'reason': 'r', 'note': 'n', 'defects': [finding],
                             'warnings': [finding], 'unresolved': [finding]}, name, 'synthetic')
        self.assertEqual([line for line in text.splitlines() if line == '## Verdict'], ['## Verdict'])
        row = next(line for line in text.splitlines() if line.startswith('| 1 |'))
        self.assertEqual(len(re.findall(r'(?<!\\)\|', row)), 5)
        self.assertTrue(text.startswith('# Measurement review: a|b ## Verdict\n'))

    def test_checklist_names_every_rule_of_the_script(self):
        page = (SKILL / 'references' / 'review-and-artifacts.md').read_text(encoding='utf-8')
        checklist = page.split('\n## Checklist\n')[1].split('\n## ')[0]
        script = (SKILL / 'scripts' / 'review_measurement_spec.py').read_text(encoding='utf-8')
        rules = set(re.findall(r"'((?:crosscheck|methodval|sfextrap|covscheme|signal|dis)\.[a-z_]+)'", script))
        self.assertEqual(len(rules), 8)
        for rule in rules:
            with self.subTest(rule=rule):
                self.assertIn(f'`{rule}`', checklist)


class WorkedSpecTests(unittest.TestCase):
    """ANA-P4-2 / P3-12: one collider and one cosmic-ray spec with backgrounds (control region, closure) and an active
    blinding mask, validated and reviewed."""

    def test_worked_specs(self):
        sys.path.insert(0, str(SKILL / 'scripts'))
        import review_measurement_spec as rms
        for name in ('measurement_spec.template.json', 'worked-spec.cosmic-ray.synthetic.json'):
            with self.subTest(spec=name):
                doc = json.loads((SKILL / 'assets' / name).read_text(encoding='utf-8'))
                ext = doc['extension']
                self.assertTrue(ext['backgrounds'])
                for b in ext['backgrounds']:
                    self.assertTrue(b.get('control_region') or b.get('constraint'))
                    self.assertIn('closure', b)
                self.assertTrue(ext['blinding']['blinded'])
                self.assertTrue(ext['blinding']['mask']['intervals'])
                self.assertIn('synthetic', doc['status'])
                self.assertTrue(validate_artifact(doc, strict=True).ok)
                self.assertEqual(rms.draft(doc)['verdict'], 'acceptable-with-open-inputs')


if __name__ == '__main__':
    unittest.main()
