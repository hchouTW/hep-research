"""The period grammar of the modulation parameters phi_<period>_gv (cr-flux-fits plan r15, Canonical parameter names;
work package G3, the core minor on top of CORE_VERSION 2.0.0, number set at CP1).

The period slot of phi_<period>_gv holds a time label only. Charge sign is never encoded in it: a label such as
'2013_pos' would read as another period, so the slot is a whitelist, implemented once here and called wherever a period
label enters (core/provider's declaration and point checks; propagation_fit.py on its provider-side and fit-side
paths; the spline mode of the time-series fit). Charge sign is carried per term of an observable by the dataset field
'charge_sign' (check_charge_sign below), and charge dependence by a modulation model's own parameters.

Admitted forms (PERIOD_FORMS):
  br<NNNN>                                 a Bartels rotation, four digits (br2426)
  YYYY                                     a year (2013)
  YYYY_YYYY                                a year range, first <= last (2011_2016, as USINE's phi_2011_2016_gv)
  YYYY_MM[_DD]_to_YYYY_MM[_DD]             a date range, start <= end (2011_05_to_2016_05, 2013_01_01_to_2013_06_30)
  p<N>                                     a synthetic configuration only (N >= 1; datasets with status synthetic)
Anything else is refused, with the reason. Standard library only; nothing here raises on bad input.
"""
from __future__ import annotations

import re

PERIOD_FORMS = {
    "bartels-rotation": re.compile(r"^br(\d{4})$"),
    "year": re.compile(r"^(\d{4})$"),
    "year-range": re.compile(r"^(\d{4})_(\d{4})$"),
    "date-range": re.compile(r"^(\d{4})_(\d{2})(?:_(\d{2}))?_to_(\d{4})_(\d{2})(?:_(\d{2}))?$"),
    "synthetic": re.compile(r"^p([1-9]\d*)$"),
}
SYNTHETIC_FORM = "synthetic"
SYNTHETIC_LABEL = "synthetic"  # the artifact status a dataset needs for a p<N> period
PHI_NAME = re.compile(r"^phi_(.+)_gv$")
CHARGE_SIGNS = ("pos", "neg")
TERMS = {"flux": 1, "ratio": 2}  # charged terms per quantity; a fraction has two or more


def period_form(label) -> str | None:
    """The form of an admitted period label (a key of PERIOD_FORMS), or None when the label is not admitted."""
    if not isinstance(label, str):
        return None
    for form, pattern in PERIOD_FORMS.items():
        m = pattern.match(label)
        if not m:
            continue
        if form == "year-range" and int(m.group(1)) > int(m.group(2)):
            return None
        if form == "date-range":
            y0, m0, d0, y1, m1, d1 = m.groups()
            if not (1 <= int(m0) <= 12 and 1 <= int(m1) <= 12) \
                    or any(d is not None and not 1 <= int(d) <= 31 for d in (d0, d1)) \
                    or (int(y0), int(m0), int(d0 or 1)) > (int(y1), int(m1), int(d1 or 31)):
                return None
        return form
    return None


def period_label_problem(label, synthetic: bool = True) -> str | None:
    """Why a period label is refused, or None when it is admitted. synthetic=False refuses the synthetic form p<N>
    (a dataset without the status synthetic)."""
    form = period_form(label)
    if form is None:
        return (f"period {label!r} is not an admitted label (a Bartels rotation br<NNNN>, a year YYYY, a year range "
                "YYYY_YYYY, a date range YYYY_MM[_DD]_to_YYYY_MM[_DD], or p<N> for a synthetic configuration); the "
                "period slot holds time only, never a charge sign (give charge_sign per term instead)")
    if form == SYNTHETIC_FORM and not synthetic:
        return f"period {label!r} (p<N>) is for synthetic configurations only (status {SYNTHETIC_LABEL})"
    return None


def modulation_period(name) -> str | None:
    """The period label of a parameter name phi_<period>_gv, or None when the name is not of that shape."""
    m = PHI_NAME.match(name) if isinstance(name, str) else None
    return m.group(1) if m else None


def check_charge_sign(value, quantity, n_terms: int | None = None) -> str | None:
    """Why a dataset's charge_sign is refused, or None: one of CHARGE_SIGNS for a flux, a list of them with one entry
    per term for a ratio (two) or a fraction (n_terms, at least two: the numerator's species, then the others of the
    sum). quantity is the observable's quantity."""
    if quantity == "flux":
        return None if value in CHARGE_SIGNS else f"charge_sign of a flux is one of {list(CHARGE_SIGNS)}"
    if quantity in ("ratio", "fraction"):
        want = TERMS.get(quantity, n_terms)
        if not isinstance(value, list) or any(v not in CHARGE_SIGNS for v in value):
            return f"charge_sign of a {quantity} is a list with one of {list(CHARGE_SIGNS)} per term"
        if quantity == "fraction" and want is None:
            return None if len(value) >= 2 else "charge_sign of a fraction has one entry per term (at least two)"
        if len(value) != want:
            return f"charge_sign of a {quantity} has {want} entries (one per term), got {len(value)}"
        return None
    return f"charge_sign is given per charged term of a flux, ratio or fraction, not of a {quantity!r}"
