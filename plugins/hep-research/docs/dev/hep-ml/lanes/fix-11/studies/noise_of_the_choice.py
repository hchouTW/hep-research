"""R1-4: how often the signed validation RMSE chooses the best of three models with residual spread 1, 1.05 and 1.20 (SYNTHETIC).
The residuals share the noise of the target. Weights 1 and -1, 1,000 samples a row, seed 1.   python3 noise_of_the_choice.py"""
import numpy as np

rng = np.random.default_rng(1)
print("events  negative  n_eff  signed  |w|  none defined")
for events in (100, 200, 500, 5000):
    for negative in (0.0, 0.05, 0.2, 0.35, 0.45):
        right = right_absolute = undefined = 0
        for _ in range(1000):
            w = np.where(rng.random(events) < negative, -1.0, 1.0)
            common = rng.normal(size=events)
            residuals = [common + extra * rng.normal(size=events) for extra in (0.0, np.sqrt(1.05 ** 2 - 1), np.sqrt(1.2 ** 2 - 1))]
            square = np.array([np.sum(w * r * r) / w.sum() if w.sum() > 0 else -1.0 for r in residuals])
            square[square < 0] = np.inf
            undefined += bool(np.isinf(square).all())
            right += bool(np.isfinite(square).any() and np.argmin(square) == 0)
            right_absolute += int(np.argmin([np.sum(r * r) for r in residuals]) == 0)
        print(f"{events:6d}  {negative:8.2f}  {events * (1 - 2 * negative) ** 2:5.0f}  {right / 1000:6.3f}  {right_absolute / 1000:.3f}  {undefined / 1000:.3f}", flush=True)
