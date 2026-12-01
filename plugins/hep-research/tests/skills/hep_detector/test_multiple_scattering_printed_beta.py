"""DR-WP2-06-MS evidence, printed oracle: beta(R), the crossover and the MDR of multiple_scattering.py at the rows of a
printed muon table, for a muon and for a (2m, 2z) particle of the same m/z.

Added after the fix (follow-up evidence on H-DRMS, 2026-11-30); this file does not exist at the fix's parent.

Oracle (kind published, basis locator, expected value printed; nothing is imported from the module under test to
compute an expected value and no expected value is copied from its output). The PDG muon energy-loss table for iron
(Groom, Mokhov and Striganov, At. Data Nucl. Data Tables 78 (2001) 183; the PDG 2025 table muE_iron_Fe, header line 1:
"Muon with M = 105.65839 MeV") prints, for each kinetic energy T on its grid, the momentum p [MeV/c] (4 significant
figures) and beta (5 decimals). Those columns come from the table's own code, not from a formula in this repository.
For a charge-1 particle the rigidity in GV is p in GeV/c, so each row is a printed point (R_i, beta_i) of beta(R).
Rows T = 10 MeV - 3 GeV (the header: results below 10 MeV are not dependable; the minimum-ionization row has no beta
and is left out) are transcribed below as printed. R_i is computed from the grid value T (exact) and M as
sqrt(T (T + 2M)), and checked against the printed p to half a unit of its 4th figure.

Checks, for each row and for (m, z) = (M, 1) and (2M, 2) (beta enters through zR and m only as m/z):
- beta: the tool's output beta at rigidity R_i equals the printed beta_i;
- crossover: on a SYNTHETIC stack built so that its beta = 1 scattering term ms1 and Gluckstern slope k satisfy
  ms1 / beta_i = k R_i (x/X0 fixed at 0.05 over 10 measuring layers, B = 1 T, L = 1 m; the point resolution solved),
  the tool's crossover (ms1/beta(R) = k R) is R_i;
- MDR: on a SYNTHETIC stack with ms1 / beta_i = 0.3 and k R_i = sqrt(1 - 0.3^2), the tool's MDR (hypot(ms1/beta(R),
  k R) = 1, upper root) is R_i. ms1^2/beta(R)^2 + k^2 R^2 has a single minimum in R, and its slope at R_i is positive
  (1 - 0.3^2 > 0.3^2 (1 - beta_i^2)), so R_i is the upper root.
The crossover and MDR runs are evaluated at R = 100 GV, away from every R_i, so beta at the evaluation rigidity cannot
stand in for beta(R).
The stacks use the located closed forms of the two terms (Highland's 13.6 MeV sqrt(x/X0)/(c B L) at beta = 1 and
Gluckstern sigma sqrt(720/(N+4))/(c B L^2), c = 0.299792458 GeV/(T m)); they only place the crossover and the MDR on
a printed row: a shared error in those constants would move both sides together and is not what this oracle checks
(the analytic oracle in test_hep_detector_audit.py does). What this oracle checks is the fix: beta derived from
z R and m at every rigidity, and the crossover and MDR solved with it.

Negative control: the same stacks with beta fixed at 1 (no mass, the pre-fix behaviour, which the fixed-beta path
still has) give the crossover ms1/k = beta_i R_i, which misses R_i by more than the tolerance on every row.

Tolerances, fixed before the first run: beta, 5e-6 absolute (half a unit of the printed 5th decimal; M agrees with the
tool's input to all printed digits) plus 1e-12; crossover and MDR, 1e-5 relative: with beta_i rounded by at most
5e-6 and beta_i >= 0.4, the true crossover of the constructed stack lies within 5e-6 / (beta (2 - beta^2)) <= 6.8e-6
of R_i and the MDR within 2 (0.3^2) 5e-6 / beta / (2 (1 - 0.3^2 - 0.3^2 (1 - beta^2))) <= 1.4e-6; p, half a unit of
the 4th significant figure.
"""
import math
import os
import sys
import unittest
from pathlib import Path

PLUGIN = Path(os.environ.get('HEP_PLUGIN') or Path(__file__).resolve().parents[3])
SCRIPTS = PLUGIN / 'skills' / 'hep-detector' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import multiple_scattering  # noqa: E402

MUON_MASS_MEV = 105.65839  # muE_iron_Fe header line 1
C_GEV_PER_T_M = 0.299792458
# (T [MeV], p [MeV/c], beta) as printed in muE_iron_Fe (PDG 2025), rows T = 10 MeV - 3 GeV
PRINTED_ROWS = (
    ('1.000E+01', '4.704E+01', '0.40675'),
    ('1.200E+01', '5.177E+01', '0.43998'),
    ('1.400E+01', '5.616E+01', '0.46937'),
    ('1.700E+01', '6.230E+01', '0.50792'),
    ('2.000E+01', '6.802E+01', '0.54129'),
    ('2.500E+01', '7.686E+01', '0.58827'),
    ('3.000E+01', '8.509E+01', '0.62720'),
    ('3.500E+01', '9.285E+01', '0.66011'),
    ('4.000E+01', '1.003E+02', '0.68834'),
    ('4.500E+01', '1.074E+02', '0.71286'),
    ('5.000E+01', '1.143E+02', '0.73434'),
    ('5.500E+01', '1.210E+02', '0.75332'),
    ('6.000E+01', '1.276E+02', '0.77019'),
    ('7.000E+01', '1.403E+02', '0.79887'),
    ('8.000E+01', '1.527E+02', '0.82227'),
    ('9.000E+01', '1.647E+02', '0.84166'),
    ('1.000E+02', '1.764E+02', '0.85794'),
    ('1.200E+02', '1.994E+02', '0.88361'),
    ('1.400E+02', '2.218E+02', '0.90278'),
    ('1.700E+02', '2.546E+02', '0.92363'),
    ('2.000E+02', '2.868E+02', '0.93835'),
    ('2.500E+02', '3.396E+02', '0.95485'),
    ('3.000E+02', '3.917E+02', '0.96548'),
    ('3.500E+02', '4.432E+02', '0.97274'),
    ('4.000E+02', '4.945E+02', '0.97793'),
    ('4.500E+02', '5.455E+02', '0.98176'),
    ('5.000E+02', '5.964E+02', '0.98467'),
    ('5.500E+02', '6.471E+02', '0.98693'),
    ('6.000E+02', '6.977E+02', '0.98873'),
    ('7.000E+02', '7.987E+02', '0.99136'),
    ('8.000E+02', '8.995E+02', '0.99317'),
    ('9.000E+02', '1.000E+03', '0.99447'),
    ('1.000E+03', '1.101E+03', '0.99542'),
    ('1.200E+03', '1.301E+03', '0.99672'),
    ('1.400E+03', '1.502E+03', '0.99753'),
    ('1.700E+03', '1.803E+03', '0.99829'),
    ('2.000E+03', '2.103E+03', '0.99874'),
    ('2.500E+03', '2.604E+03', '0.99918'),
    ('3.000E+03', '3.104E+03', '0.99942'),
)
BETA_TOL = 5e-6 + 1e-12
ROOT_REL_TOL = 1e-5
MAX_DETECTABLE_RIGIDITY_MS_OVER_BETA = 0.3
N_LAYERS = 10
EVALUATION_GV = 100.0  # rigidity at which the crossover and MDR runs are evaluated


def rigidity_gv(t_mev):
    return math.sqrt(t_mev * (t_mev + 2 * MUON_MASS_MEV)) / 1000.0


def stack(total_x_over_x0, point_resolution_um):
    return {'name': 'synthetic printed-row stack', 'field_tesla': 1.0, 'lever_arm_m': 1.0,
            'point_resolution_um': point_resolution_um,
            'layers': [{'x_over_x0': total_x_over_x0 / N_LAYERS, 'measuring': True} for _ in range(N_LAYERS)]}


def ms1_of(total_x_over_x0):
    return 0.0136 * math.sqrt(total_x_over_x0) / C_GEV_PER_T_M


def resolution_um_for(slope):
    return slope * C_GEV_PER_T_M / math.sqrt(720.0 / (N_LAYERS + 4)) * 1e6


def crossover_stack(beta, rigidity):
    budget = 0.05
    return stack(budget, resolution_um_for(ms1_of(budget) / (beta * rigidity)))


def max_detectable_rigidity_stack(beta, rigidity):
    budget = (MAX_DETECTABLE_RIGIDITY_MS_OVER_BETA * beta * C_GEV_PER_T_M / 0.0136) ** 2
    return stack(budget, resolution_um_for(math.sqrt(1 - MAX_DETECTABLE_RIGIDITY_MS_OVER_BETA ** 2) / rigidity))


class PrintedMuonBetaOracle(unittest.TestCase):

    def test_printed_momentum_matches_the_grid(self):
        for t, p, _ in PRINTED_ROWS:
            with self.subTest(t=t):
                half_unit = 0.5 * 10 ** (math.floor(math.log10(float(p))) - 3)
                self.assertLessEqual(abs(rigidity_gv(float(t)) * 1000 - float(p)), half_unit)

    def test_beta_crossover_and_max_detectable_rigidity_at_printed_muon_rows(self):
        mass = MUON_MASS_MEV / 1000.0
        for t, _, printed_beta in PRINTED_ROWS:
            r, beta = rigidity_gv(float(t)), float(printed_beta)
            for m, z in ((mass, 1), (2 * mass, 2)):
                with self.subTest(t=t, z=z):
                    out = multiple_scattering.summarize(crossover_stack(beta, r), r, charge=z, mass_gev=m)
                    self.assertLessEqual(abs(out['beta'] - beta), BETA_TOL)
                    # the roots are evaluated away from R_i, so beta at the evaluation rigidity cannot stand in
                    out = multiple_scattering.summarize(crossover_stack(beta, r), EVALUATION_GV, charge=z, mass_gev=m)
                    self.assertLessEqual(abs(out['crossover_rigidity_gv'] / r - 1), ROOT_REL_TOL)
                    out = multiple_scattering.summarize(max_detectable_rigidity_stack(beta, r), EVALUATION_GV,
                                                        charge=z, mass_gev=m)
                    self.assertIsNotNone(out['maximum_detectable_rigidity_gv'])
                    self.assertLessEqual(abs(out['maximum_detectable_rigidity_gv'] / r - 1), ROOT_REL_TOL)

    def test_negative_control_beta_one_misses_every_row(self):
        for t, _, printed_beta in PRINTED_ROWS:
            r, beta = rigidity_gv(float(t)), float(printed_beta)
            with self.subTest(t=t):
                out = multiple_scattering.summarize(crossover_stack(beta, r), r)
                self.assertGreater(abs(out['crossover_rigidity_gv'] / r - 1), ROOT_REL_TOL)


if __name__ == '__main__':
    unittest.main()
