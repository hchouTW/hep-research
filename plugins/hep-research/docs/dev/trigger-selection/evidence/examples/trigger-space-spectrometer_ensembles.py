"""Truth ensembles behind the registered numbers of examples/trigger-space-spectrometer: choice of the objectives (10,000 replicas), closure without a
correlation (4000) and with the weak and the strong one (2000 each), and the expected power. No gate seed. SYNTHETIC. The functions are those of
tests/examples/test_trigger_space_spectrometer_closure.py. About 3 minutes with 8 processes; OMP_NUM_THREADS=1.
Usage: python3 trigger-space-spectrometer_ensembles.py [STUDY ...] writes trigger-space-spectrometer_ensembles_STUDY.json beside this script."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))
from tests.examples import test_trigger_space_spectrometer_closure as ensembles  # noqa: E402

PROCESSES = 8
STUDIES = {
    "objectives": lambda: ensembles.objective_ensemble(90210001, 10_000, PROCESSES),
    "closure_nominal": lambda: ensembles.closure_ensemble(90210012, 4000, 0.0, PROCESSES),
    "closure_weak": lambda: ensembles.closure_ensemble(90210013, 2000, ensembles.WEAK, PROCESSES),
    "closure_strong": lambda: ensembles.closure_ensemble(90210014, 2000, ensembles.STRONG, PROCESSES),
    "power": lambda: {"weak": ensembles.expected_power(ensembles.WEAK), "strong": ensembles.expected_power(ensembles.STRONG)}}

if __name__ == "__main__":
    for study in sys.argv[1:] or STUDIES:
        text = json.dumps(STUDIES[study](), indent=1, default=lambda x: x.tolist())
        (HERE / f"trigger-space-spectrometer_ensembles_{study}.json").write_text(text + "\n", encoding="utf-8")
