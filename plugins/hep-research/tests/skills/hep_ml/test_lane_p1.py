"""Lane P1: the page detector-signal-ml.md and the links that lead to it from hep-detector.

The arithmetic printed in the page is recomputed here by other means: numerical integration, covariance algebra, simulation.
Needs NumPy and SciPy, no ML backend. Numbers of waveform_regressor.py and statements of publications are compared with their
records by docs/dev/hep-ml/lanes/p1/studies/check_records.py.
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

PAGE = checks.ML / "references" / "detector-signal-ml.md"
DETECTOR = checks.ML.parent / "hep-detector" / "references"
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
SIGNAL_ML = "../../hep-ml/references/detector-signal-ml.md#"
# Every sentence of hep-detector's references that names hep-ml: (page, words of the sentence, section of detector-signal-ml.md).
# None: the topic is not one of the four of this page (general classifiers, jets, fast simulation, astroparticle images).
HANDOFFS = (
    ("calibration-and-alignment.md", "Re-validate classifiers", None),
    ("calorimeter-cluster-reconstruction.md", "learned splitting", "cluster-and-hit-splitting"),
    ("calorimetry-ecal-hcal.md", "the kind of variable that a classifier will exploit", None),
    ("charge-confusion.md", "charge-sign confusion in ML", None),
    ("cherenkov-ring-reconstruction.md", "learned PID combination", "learned-particle-identification"),
    ("detector-measurement-framework.md", "domain shift and out-of-range inputs", None),
    ("detector-simulation.md", "Training it belongs to hep-ml", None),
    ("dis-kinematic-reconstruction.md", "Training belongs to hep-ml", None),
    ("event-reconstruction.md", "Training belongs to hep-ml", None),
    ("front-end-electronics-and-signal-processing.md", "ML waveform reconstruction", "waveforms"),
    ("imaging-atmospheric-cherenkov.md", "training such a classifier on simulated gamma showers", None),
    ("imaging-atmospheric-cherenkov.md", "learned methods on the raw images", None),
    ("multisample-pid-and-reference-pdfs.md", "neural-network estimators", "learned-particle-identification"),
    ("physics-objects-jets-btagging-met.md", "rather than a factorized analytic correction", None),
    ("readout-digitization-and-overlay.md", "learned fast digitization", "learned-digitization"),
    ("reconstruction-method-contract.md", "training vs application domain", None),
    ("silicon-hit-reconstruction.md", "splitting or charge networks", "cluster-and-hit-splitting"),
    ("simulation-calibration/index.md", "calibration of ML model outputs", None),
    ("transition-radiation-detectors.md", "training networks is hep-ml's", "learned-particle-identification"),
    ("trigger-system-design.md", "training: hep-ml", None),
)
# what WP-P asks each section to treat: (least number of words, terms)
TREATED = {
    "waveforms": (150, ("optimal filter", "template fit", "pedestal", "saturat", "phase", "autocorrelation", "charge injection",
                        "laser", "test beam", "--group-column channel", "time walk", "posterior mean")),
    "cluster-and-hit-splitting": (150, ("number of particles", "pull", "coverage", "merged rate", "split rate", "separation", "charge of a nucleus", "abundance ratio")),
    "learned-particle-identification": (150, ("likelihood ratio", "missing", "indicator", "not reached", "tag", "efficiency", "misidentification",
                                              "period")),
    "learned-digitization": (40, ("fast-simulation-validation.md", "noise")),
}


def slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", re.sub(r"[`*]", "", heading.strip().lower())).replace(" ", "-")


def section(text: str, anchor: str) -> str:
    """Body of the heading with this anchor, down to the next heading of the same or a higher level; '' without it."""
    body, level = [], 0
    for line in text.splitlines():
        head = re.match(r"(#{1,6})\s+(.*)$", line)
        if head and level and len(head.group(1)) <= level:
            break
        if level:
            body.append(line)
        elif head and slug(head.group(2)) == anchor:
            level = len(head.group(1))
    return "\n".join(body)


def rows(text: str, first_header: str) -> list[list[str]]:
    """Cells of the table whose first header cell is first_header."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"| {first_header} |"))
    found = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        found.append([cell.strip() for cell in line.strip("|").split("|")])
    return found


def value(cell: str) -> float:
    return float(cell.replace("−", "-"))


def sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.;])\s+", re.sub(r"\s+", " ", text))


def handoff_problems(pages: dict[str, str], target: str) -> list[str]:
    """pages: name -> text of all references of hep-detector; target: text of detector-signal-ml.md."""
    problems, used = [], set()
    for name, text in pages.items():
        for sentence in sentences(text):
            if "hep-ml" not in sentence:
                continue
            entries = [entry for entry in HANDOFFS if entry[0] == name and entry[1] in sentence]
            if len(entries) != 1:
                problems.append(f"{name}: not in the list of hand-offs: {sentence[:90]}")
                continue
            used.add(entries[0])
            links = [link for link in LINK.findall(sentence) if "detector-signal-ml.md" in link]
            if links != ([SIGNAL_ML + entries[0][2]] if entries[0][2] else []):
                problems.append(f"{name}: '{entries[0][1]}' links to {links}")
    problems += [f"{entry[0]}: hand-off is gone: {entry[1]}" for entry in HANDOFFS if entry not in used]
    for anchor, (least, terms) in TREATED.items():
        body = section(target, anchor)
        if len(body.split()) < least:
            problems.append(f"#{anchor}: {len(body.split())} words")
        if "in preparation" in body.lower():
            problems.append(f"#{anchor}: in preparation")
        flat = re.sub(r"\s+", " ", body).lower()
        problems += [f"#{anchor}: nothing on '{term}'" for term in terms if term.lower() not in flat]
    return problems


def posterior_mean_moments(truth: float, upper: float) -> tuple[float, float]:
    """Mean and mean square of the posterior mean for a flat spectrum from 0 to upper and unit Gaussian noise.

    The posterior mean itself is a ratio of two sums over the spectrum, not the formula with the normal density."""
    grid = np.linspace(0, upper, 801)
    x = np.linspace(truth - 8, truth + 8, 321)
    density = norm.pdf(x[:, None] - grid[None, :])
    ends = np.ones(len(grid))
    ends[[0, -1]] = 0.5
    mean = (density * grid * ends).sum(1) / (density * ends).sum(1)
    weight = norm.pdf(x - truth)
    return np.trapezoid(mean * weight, x), np.trapezoid(mean ** 2 * weight, x)


def edge_bin(low: float, upper: float = 20.0) -> tuple[float, float, float]:
    """Bias, spread of estimate - truth and slope of the response in the bin [low, low + 1] below or at the upper edge."""
    truth = np.linspace(low, low + 1, 41)
    first, second = np.array([posterior_mean_moments(t, upper) for t in truth]).T
    bias = np.trapezoid(first - truth, truth)
    square = np.trapezoid(second - 2 * truth * first + truth ** 2, truth)
    return bias, np.sqrt(square - bias ** 2), first[-1] - first[0]


def separations(correlation: float) -> tuple[float, float, float]:
    """Claimed, reached and best separation of two unit Gaussians with means 2 and 1 apart."""
    d, cov = np.array([2.0, 1.0]), np.array([[1, correlation], [correlation, 1]])
    return np.sqrt(d @ d), d @ d / np.sqrt(d @ cov @ d), np.sqrt(d @ np.linalg.solve(cov, d))


def pile_up_sigmas() -> dict[str, float]:
    """White noise plus 0.5 deposits per period with exponential amplitudes of mean 1: covariance from a simulation of the deposits
    on a fine grid of arrival times (Poisson, so the covariances of the time cells add), not from the integral of Campbell."""
    step = 0.02
    starts = np.arange(-60, 12, step)
    t = np.arange(10)[:, None] - starts[None, :]
    traces = np.where(t > 0, (np.clip(t, 0, None) / 1.8) ** 4 * np.exp(4 * (1 - t / 1.8)), 0)
    mean_square = 2.0  # of an exponential amplitude with mean 1
    noise = np.eye(10) + 0.5 * step * mean_square * traces @ traces.T
    t = np.arange(10) - 3 + 1.8
    g = np.where(t > 0, (np.clip(t, 0, None) / 1.8) ** 4 * np.exp(4 * (1 - t / 1.8)), 0)
    pedestal = g / (g @ g)
    return {"believed": 1 / np.sqrt(g @ g), "true": np.sqrt(pedestal @ noise @ pedestal),
            "matched": 1 / np.sqrt(g @ np.linalg.solve(noise, g)), "lag": noise[0, 1] / noise[0, 0]}


def pulse_sigmas() -> dict[str, float]:
    """Filter sigmas for the pulse and noise that the page states: CR-(RC)^4, peak at 1.8 periods, 10 samples from 3 before it."""
    t = np.arange(10) - 3 + 1.8
    g = np.where(t > 0, (np.clip(t, 0, None) / 1.8) ** 4 * np.exp(4 * (1 - t / 1.8)), 0)
    noise = 0.7 ** np.abs(np.subtract.outer(np.arange(10), np.arange(10)))
    stale = g / (g @ g)
    return {"white": 1 / np.sqrt(g @ g), "matched": 1 / np.sqrt(g @ np.linalg.solve(noise, g)),
            "stale": np.sqrt(stale @ noise @ stale)}


class LaneP1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PAGE.read_text(encoding="utf-8")
        cls.pages = {path.relative_to(DETECTOR).as_posix(): path.read_text(encoding="utf-8") for path in DETECTOR.rglob("*.md")}

    def test_sections_and_links(self):
        """The headings that other pages link to, and the links to the validation report and to the quantized model."""
        for heading in ("Waveforms", "Cluster and hit splitting", "Learned particle identification", "Learned digitization",
                        "Deployment"):
            self.assertIn(f"\n## {heading}\n", self.text)
        self.assertNotIn("numbers pending", self.text)
        self.assertIn("(fast-simulation-validation.md#validation-report)", self.text)
        self.assertIn("(ml-analysis-validation-and-deployment.md#comparing-a-quantized-model)", self.text)

    def test_every_handoff_reaches_a_section_that_treats_it(self):
        self.assertEqual(handoff_problems(self.pages, self.text), [])

    def test_all_links_of_the_page_resolve(self):
        for link in LINK.findall(self.text):
            path, _, anchor = link.partition("#")
            target = (PAGE.parent / path).resolve() if path else PAGE
            self.assertTrue(target.is_file(), link)
            if anchor:
                heads = {slug(h) for h in re.findall(r"^#{1,6}\s+(.*)$", target.read_text(encoding="utf-8"), re.M)}
                self.assertIn(anchor, heads, link)

    def test_shrinkage_at_the_edge_flat_spectrum(self):
        table = rows(self.text, "Bin below the upper edge")
        self.assertEqual(len(table), 4)
        for number, cells in enumerate(table):
            for printed, expected in zip(cells[1:4], edge_bin(19.0 - number), strict=True):
                self.assertAlmostEqual(value(printed), expected, delta=0.006, msg=str(cells))

    def test_shrinkage_gaussian_spectrum(self):
        """Slope k = S^2/(S^2 + sigma^2), bias (k - 1)(A - mean), spread k sigma, RMS error over the spectrum sqrt(k) sigma."""
        for formula in ("`k = S²/(S² + σ_F²)`", "`(k − 1)(A − μ)`", "`k σ_F`", "`√k σ_F`"):
            self.assertIn(formula, self.text)
        for width in (0.5, 2.0, 7.0):
            k = width ** 2 / (width ** 2 + 1)
            prior = np.linspace(-9 * width, 9 * width, 1201)
            x = np.linspace(-9, 9, 301)
            total = 0.0
            for truth, weight in zip(*np.polynomial.hermite_e.hermegauss(12), strict=True):
                truth, weight = truth * width, weight / np.sqrt(2 * np.pi)
                post = norm.pdf(truth + x[:, None] - prior[None, :]) * norm.pdf(prior / width)
                estimate = (post * prior).sum(1) / post.sum(1)
                mean = np.trapezoid(estimate * norm.pdf(x), x)
                spread = np.sqrt(np.trapezoid((estimate - mean) ** 2 * norm.pdf(x), x))
                self.assertAlmostEqual(mean - truth, (k - 1) * truth, delta=1e-6 * max(1, abs(truth)))
                self.assertAlmostEqual(spread, k, delta=1e-6)
                total += weight * (spread ** 2 + (mean - truth) ** 2)
            self.assertAlmostEqual(np.sqrt(total), np.sqrt(k), delta=1e-6)

    def test_correlated_identification_variables(self):
        table = rows(self.text, "Correlation")
        self.assertEqual([value(cells[0]) for cells in table], [-0.3, 0.0, 0.3, 0.5])
        for cells in table:
            for printed, expected in zip(cells[1:4], separations(value(cells[0])), strict=True):
                self.assertAlmostEqual(value(printed), expected, delta=0.006, msg=str(cells))

    def test_correlated_identification_variables_by_simulation(self):
        """AUC = Phi(separation / sqrt 2); the statistic is evaluated on 400,000 simulated pairs."""
        rng, n = np.random.default_rng(5), 400_000
        for correlation in (-0.3, 0.5):
            cov = np.array([[1, correlation], [correlation, 1]])
            noise = rng.standard_normal((2, n, 2)) @ np.linalg.cholesky(cov).T
            _, reached, best = separations(correlation)
            for weights, expected in ((np.array([2.0, 1.0]), reached), (np.linalg.solve(cov, [2.0, 1.0]), best)):
                signal, background = (noise[0] + [2.0, 1.0]) @ weights, noise[1] @ weights
                auc = np.mean(signal > background)  # independent pairs
                truth = norm.cdf(expected / np.sqrt(2))
                self.assertLess(abs(auc - truth), 5 * np.sqrt(truth * (1 - truth) / n))

    def test_filter_with_the_wrong_noise(self):
        sigmas = pulse_sigmas()
        white, correlated = rows(self.text, "Noise of the test pulses")
        for cell, name in ((white[1], "white"), (white[2], "white"), (correlated[1], "matched"), (correlated[2], "stale")):
            self.assertAlmostEqual(value(cell), sigmas[name], delta=0.0006, msg=name)

    def test_pile_up_is_missing_in_a_pedestal_run(self):
        sigmas = pile_up_sigmas()
        pedestal, random_trigger = rows(self.text, "Filter trained on")
        expected = ((pedestal, (sigmas["believed"], sigmas["true"], sigmas["true"] / sigmas["believed"], 0)),
                    (random_trigger, (sigmas["matched"], sigmas["matched"], 1, sigmas["lag"])))
        for cells, values in expected:
            for printed, number, tolerance in zip(cells[1:], values, (0.0006, 0.0006, 0.006, 0.006), strict=True):
                self.assertAlmostEqual(value(printed), number, delta=tolerance, msg=str(cells))

    def test_pile_up_by_simulation(self):
        """100,000 traces with single deposits at random times: the pull width that the page prints for the pedestal run."""
        rng, n = np.random.default_rng(8), 100_000
        t = np.arange(10) - 3 + 1.8
        g = np.where(t > 0, (np.clip(t, 0, None) / 1.8) ** 4 * np.exp(4 * (1 - t / 1.8)), 0)
        owner = np.repeat(np.arange(n), rng.poisson(0.5 * 30, n))
        t = np.arange(10) - rng.uniform(-20, 10, len(owner))[:, None]
        t = np.clip(t, 0, None)
        deposits = rng.exponential(1.0, len(owner))[:, None] * (t / 1.8) ** 4 * np.exp(4 * (1 - t / 1.8))
        traces = np.stack([np.bincount(owner, deposits[:, i], n) for i in range(10)], axis=1) + rng.standard_normal((n, 10))
        pulls = (traces @ g / (g @ g)) * np.sqrt(g @ g)
        printed = value(rows(self.text, "Filter trained on")[0][3])
        self.assertAlmostEqual(pulls.std(), printed, delta=0.03)  # about 5 standard errors with the tail of the deposits

    def test_noise_shared_by_channels(self):
        cov = np.full((25, 25), 0.1) + 0.9 * np.eye(25)
        printed = re.search(r"25 cells with\s+the correlation 0\.1 .*?is ([\d.]+) times the sum in quadrature", self.text, re.S)
        self.assertAlmostEqual(float(printed[1]), np.sqrt(cov.sum() / np.trace(cov)), delta=0.006)

    def test_a_composite_key_does_not_hold_out_channels(self):
        """The page warns: --group-column run channel leaves every channel on both sides, --group-column channel does not."""
        self.assertIn("`--group-column run channel`", self.text)
        with tempfile.TemporaryDirectory() as folder:
            table = Path(folder) / "pulses.csv"
            cells = [(run, channel) for run in range(20) for channel in range(20)]
            table.write_text("id,run,channel\n" + "".join(f"p{i},{r},{c}\n" for i, (r, c) in enumerate(cells)), encoding="utf-8")
            shared = {}
            for key in (("run", "channel"), ("channel",)):
                out = Path(folder) / "splits.json"
                subprocess.run([sys.executable, "-B", str(checks.ML / "scripts" / "make_grouped_splits.py"), str(table), "--id-column",
                                "id", "--group-column", *key, "--seed", "1", "--out", str(out)], check=True, capture_output=True, timeout=120)
                made = json.loads(out.read_text(encoding="utf-8"))
                seen, held_out = ({cells[int(i[1:])][1] for i in made[part]} for part in ("train", "test"))
                shared[key] = len(seen & held_out)
            self.assertGreater(shared["run", "channel"], 15)
            self.assertEqual(shared["channel",], 0)

    def test_limits_stand_with_the_recommendation(self):
        wanted = {"the-reference-to-beat": ("gain over the filter", "a fit that has the same freedom", "Where the filter or a converged fit is as good, use it"),
                  "training-example": ("`train_regressor` in Python, without weights", "reads no table and no split manifest",
                                       "`train_classifier.py --task regression`", "a value without σ"),
                  "deployment": ("#the-reference-to-beat", "only where it is needed"),
                  "comparing-at-equal-bias": ("edge", "3 σ_F inside", "bias"),
                  "overlapping-pulses": ("no advantage of the network", "`second_delay`", "82%", "not resolutions at equal bias", "converged",
                                         "3-4 and 4-5, left out here"),
                  "predicted-uncertainty": ("Outside the training domain", "too small", "not seen in training", "coverage", "cut at 12 in the test", "cut at 14 in training and test"),
                  "splits-by-run-and-by-channel": ("not seen in training", "number of channels", "comes on top", "same `set`"),
                  "noise": ("does not find", "Pile-up is noise too", "does not contain it", "random trigger", "Test the pull of sums")}
        for anchor, terms in wanted.items():
            body = re.sub(r"\s+", " ", section(self.text, anchor))
            for term in terms:
                self.assertIn(term, body, anchor)


if __name__ == "__main__":
    unittest.main()
