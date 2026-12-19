"""simulator_inference: the simulator-inference engine (hep-statistics R3, Part B section 4 R3; not SBI). Its interface
is `engine.py`: the components design, emulator, likelihood, fit, closure and pooling (implemented in core/simcal,
reached through the engine), the response models that replace an expensive simulator (the error enters the
covariance, P10), the emulator-error helpers, the generic closure driver `closure_study` (G8 for any client) and the
command-line operation check. Clients: the simcal scripts and propagation_fit.py (engine.CLIENTS). Standard library
only at import (NumPy and SciPy for the models). Steward: core/OWNERS.json."""
