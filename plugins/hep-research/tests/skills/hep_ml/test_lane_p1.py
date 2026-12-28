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
# page of hep-detector -> (words of the hand-off, section that treats it)
HANDOFFS = {
    "front-end-electronics-and-signal-processing.md": ("ML waveform reconstruction", "waveforms"),
    "readout-digitization-and-overlay.md": ("learned fast digitization", "learned-digitization"),
    "silicon-hit-reconstruction.md": ("splitting or charge networks", "cluster-and-hit-splitting"),
    "cherenkov-ring-reconstruction.md": ("learned PID combination", "learned-particle-identification"),
    "calorimeter-cluster-reconstruction.md": ("learned splitting", "cluster-and-hit-splitting"),
}
# what WP-P asks each section to treat: (least number of words, terms)
TREATED = {
    "waveforms": (150, ("optimal filter", "template fit", "pedestal", "saturat", "phase", "autocorrelation", "charge injection",
                        "laser", "test beam", "--group-column channel", "time walk", "posterior mean")),
    "cluster-and-hit-splitting": (150, ("number of particles", "pull", "coverage", "merged rate", "split rate", "separation", "charge of a nucleus")),
    "learned-particle-identification": (150, ("likelihood ratio", "missing", "indicator", "tag", "efficiency", "misidentification",
                                              "period")),
    "learned-digitization": (40, ("fast-simulation-validation.md", "noise")),
}
OWNED_TOPICS = re.compile(r"waveform reconstruction|digitization is|splitting|PID combination", re.I)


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
    """pages: name -> text of the hep-detector pages; target: text of detector-signal-ml.md."""
    problems = []
    for name, (words, anchor) in HANDOFFS.items():
        having = [s for s in sentences(pages[name]) if words in s]
        if not having:
            problems.append(f"{name}: no sentence with '{words}'")
        for sentence in having:
            links = [link for link in LINK.findall(sentence) if link.startswith("../../hep-ml/references/detector-signal-ml.md")]
            if links != [f"../../hep-ml/references/detector-signal-ml.md#{anchor}"]:
                problems.append(f"{name}: '{words}' links to {links}")
        for sentence in sentences(pages[name]):
            if re.search(r"hep-ml's|belongs? to hep-ml", sentence) and OWNED_TOPICS.search(sentence) and words not in sentence:
                problems.append(f"{name}: hand-off without its link: {sentence[:80]}")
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
        cls.pages = {name: (DETECTOR / name).read_text(encoding="utf-8") for name in HANDOFFS}

    def test_sections_and_links(self):
        """The headings that other pages link to, and the two links that WP-I and WP-L need."""
        for heading in ("Waveforms", "Cluster and hit splitting", "Learned particle identification", "Learned digitization",
                        "Deployment"):
            self.assertIn(f"\n## {heading}\n", self.text)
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
        wanted = {"comparing-at-equal-bias": ("edge", "3 σ_F inside", "bias"),
                  "predicted-uncertainty": ("outside the training domain", "too small", "not seen in training", "coverage"),
                  "splits-by-run-and-by-channel": ("not seen in training", "number of channels"),
                  "noise": ("does not find", "pedestal")}
        for anchor, terms in wanted.items():
            body = re.sub(r"\s+", " ", section(self.text, anchor))
            for term in terms:
                self.assertIn(term, body, anchor)


if __name__ == "__main__":
    unittest.main()
