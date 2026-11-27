#!/usr/bin/env python3
"""Fit and validate local software-compensation weights for a segmented hadronic calorimeter.

Purpose: the Tool hooks of skills/hep-detector/references/hadronic-calorimeter-reconstruction.md (relation HC3,
local software compensation, arXiv:1207.4210 eq. 3.1). Per event,
    E_LC = E_ecal_track + (e/pi) [ sum_i w(rho_i, E_raw) E_i + E_tail ],   rho_i = E_i / V_i,
where E_i are EM-scale cell energies (GeV) of the hadronic section, V_i their volumes (cm^3, one volume definition,
active, absorber or whole cell, the same in training and application), E_ecal_track the ECAL energy of the incoming
track and E_tail the tail-catcher sum (both unweighted). The weights are constant inside each density bin and each
energy range. Detector constants (calibration in the plugin's sense), not simcal: no simulator parameter is fitted.

Subcommands:
  generate  synthetic two-component toy events (cells and events CSV) for the controls and the tests. Per event an
            electromagnetic fraction f_em is drawn from a beta distribution whose mean is the toy form
            1 - (E/1 GeV)^(0.82 - 1) (a generator choice, not a detector property); the EM part is visible with
            response 1 (EM scale), the hadronic part with h/e = 1/(e/h); a Gaussian term a sqrt(E/GeV) N(0, 1) GeV
            (a = generator.event_stochastic) added to the unweighted ECAL-track energy stands for fluctuations the
            weights cannot see, so a negative control keeps a finite resolution without any fluctuation that depends
            on density. true_deposit_gev is a cell's energy before the response and the cell-level fluctuation.
            EM cells get densities in the upper
            half of the density bins, hadronic cells in the lower half (log-uniform within a bin), so the dense cells
            are electromagnetic. --kind negative sets e/h = 1 and no cell-level fluctuation (the negative control);
            --kind positive uses the config's claimed_e_over_h and a per-cell gamma fluctuation of relative width
            generator.cell_fluctuation. Everything it writes is synthetic.
  fit       fit the weights per energy range by linear least squares, minimising sum_events (E_LC - E_ref)^2 over the
            selected training events (assigned to a range by the reference energy E_ref); the covariance is the
            inverse normal matrix times the residual variance. In application the uncorrected energy
            E_raw = E_ecal_track + (e/pi)(sum_i E_i + E_tail) selects the weight set. On the test split it reports the
            mean response (linearity) and sigma/E before and after per reference energy, with uncertainties, and a
            three-term resolution fit of each through calorimeter_resolution.fit_resolution (needs three distinct
            energies, else 'fitted': false with a warning).

Controls (run by every fit, on generated samples with the reference energies and split of the input's selected
events inside the trained ranges, and the same density bins and energy ranges): the negative control (e/h = 1, no
cell-level fluctuation) must give weights flat in density within their errors (combined chi2 of every range's weights
about their generalised-least-squares mean, p above control.flat_alpha), no resolution gain (after/before sigma/E
ratio within control.no_gain_z standard errors of 1 at every test energy) and, per range, a largest weight error no
larger than the positive control's (within the precision of an error estimate: a ratio up to
1 + no_gain_z / sqrt(2 ndof)); the positive control (claimed_e_over_h, with its basis stated in
claimed_e_over_h_basis: the detector's measured or claimed value, or the smallest non-compensation claimed corrected;
never a gross value) must show non-flat weights at p < control.detection_p. --bin-on-true bins the input cells on
true_deposit_gev / V instead (weights still multiply the EM-scale energies).

Statuses (status_label): synthetic when input_kind is synthetic; validated-in-scope when input_kind is data, the
reference is a beam energy or a stated non-calorimetric proxy (reference_kind beam, or proxy with
reference_description), both controls passed and no sticky label is carried (below); unvalidated otherwise (for
example simulation); failed when a
control fails, a (range, density bin) holds fewer than min_cells_per_bin training cells (reason empty-bin or
sparse-bin), a weight is unconstrained (too few events, or the smallest pivot of the unit-diagonal normal matrix below
min_pivot_ratio), or a test event's E_raw or E_ref lies outside the trained energy ranges (outside-trained-range);
outside-validated-range only when that last case is forced with --allow-outside-validated-range (the nearest range's
weights are applied). A train/test overlap (one event id with both split values, or a split value named as both) is
invalid input, not a status. Density below the first edge or above the last falls into the first or last bin.

Input labels (the Stage D input-label rule). Every input contributes labels: the config's top-level status_label,
status_labels (artifact labels only) and status (an artifact label, or a run status mapped by
core.status.artifact_labels(s, ()): nothing for ok, failed for fail, unvalidated for incomplete; a status after which
no artifact may exist, such as rejected, and any unknown token is invalid input), its input_kind (synthetic carries
synthetic, simulation unvalidated); in the CSVs a status_label, status_labels or status column, '# status_label: ...'
or '# status: ...' comment lines (keys case-insensitive, ':' or '='; '#' lines are comments anywhere in the file), or a
comment whose first word is SYNTHETIC or ASIMOV. Tokens split on commas, semicolons and whitespace, case-insensitive;
a non-string value is invalid input. Only the sticky labels (contracts.validate STICKY_STATUSES) are carried, never an
input's own observed, validated-in-scope or projection. --status LABEL (any core artifact label, default none) is
added, never replaces them; observed or validated-in-scope is invalid input when a sticky label is carried, and
validated-in-scope also when the fit's own verdict is not validated-in-scope. A carried sticky label bars the fit's
own validated-in-scope (it reports unvalidated unless synthetic, asimov, unvalidated or failed is already carried).
Every output carries status_label (the first of status_labels in the precedence failed, outside-validated-range,
synthetic, asimov, unvalidated, preliminary, user-supplied, projection, observed, validated-in-scope), status_labels
and not_observed (true with synthetic or asimov); the CSVs generate writes start with a '# SYNTHETIC ...' line and
'# status_label:', '# status_labels:' and '# not_observed:' comment lines, which fit reads back. The run status
(status, ok, exit code) is the run's own; a carried 'failed' changes the label, not the exit code.

Inputs. --cells CSV: event_id, cell_energy_gev, cell_volume_cm3 (> 0), optional true_deposit_gev. --events CSV:
event_id, e_reference_gev, e_ecal_track_gev, e_tail_gev, split, selected (0 or 1; the training selection, applied
alike to the test split). --config JSON: see skills/hep-detector/assets/software-compensation.example.json (keys
e_over_pi, volume_definition, density_edges_gev_per_cm3, energy_ranges_gev, split_train, split_test, input_kind
synthetic|simulation|data, reference_kind beam|proxy|truth, reference_description, claimed_e_over_h,
claimed_e_over_h_basis, min_cells_per_bin, min_pivot_ratio, control, generator). Energies in GeV, volumes in cm^3,
densities in GeV/cm^3. Standard library plus core.stats and core.status.

Output: one JSON object on stdout; "status" is the run status (ok, failed, rejected), "status_label" the artifact
status above. Exit codes: 0 ok; 1 failed (status_label failed, ok false); 2 invalid input (status rejected,
error_kind invalid-input, status_label and status_labels the labels carried so far, status_label null when none;
nothing is written).
Run: python3 <plugin root>/skills/hep-detector/scripts/software_compensation.py generate --config <plugin root>/skills/hep-detector/assets/software-compensation.example.json --kind positive --cells-out cells.csv --events-out events.csv
     python3 <plugin root>/skills/hep-detector/scripts/software_compensation.py fit --cells cells.csv --events events.csv --config <plugin root>/skills/hep-detector/assets/software-compensation.example.json
"""
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import csv
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the sibling calorimeter_resolution.py
from calorimeter_resolution import fit_resolution  # noqa: E402
from core.stats._linalg import LinAlgError, solve  # noqa: E402
from core.stats.statistical_toys import chi2_sf  # noqa: E402
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.status import ARTIFACT_LABELS, RUN_STATUSES, artifact_labels, exit_code  # noqa: E402

INPUT_KINDS = ('synthetic', 'simulation', 'data')
REFERENCE_KINDS = ('beam', 'proxy', 'truth')
VOLUME_DEFINITIONS = ('active', 'absorber', 'cell')
CONTROL_DEFAULTS = {'flat_alpha': 0.01, 'detection_p': 0.00135, 'no_gain_z': 3.0, 'seed': 1}
GENERATOR_DEFAULTS = {'energies_gev': [10.0, 20.0, 40.0, 80.0], 'events_per_energy': 300, 'test_fraction': 0.5,
                      'ecal_track_gev': 0.3, 'event_stochastic': 0.15, 'cell_volume_cm3': 10.0,
                      'cell_fluctuation': 0.1, 'seed': 7}
FEM_EXPONENT = 0.82  # toy mean f_em = 1 - (E / 1 GeV)^(FEM_EXPONENT - 1), clipped to [0.05, 0.95]
FEM_CONCENTRATION = 10.0  # beta(m c, (1 - m) c)
MAX_DISTINCT_ENERGIES = 20  # test events are grouped by distinct E_ref up to this many values, else by energy range


# the documented precedence of status_label; a label core adds later ranks after these
LABEL_PRECEDENCE = ('failed', 'outside-validated-range', 'synthetic', 'asimov', 'unvalidated', 'preliminary',
                    'user-supplied', 'projection', 'observed', 'validated-in-scope')
LABEL_KEYS = ('status_label', 'status_labels')
KIND_LABELS = {'synthetic': 'synthetic', 'simulation': 'unvalidated'}  # input_kind -> carried label


class InputError(ValueError):
    """Unusable input: exit 2."""


def ordered_labels(labels):
    """Unique labels in the documented precedence."""
    order = list(dict.fromkeys(LABEL_PRECEDENCE + tuple(ARTIFACT_LABELS)))
    rank = {label: i for i, label in enumerate(order)}
    return sorted(dict.fromkeys(labels), key=lambda label: rank.get(label, len(rank)))


def label_fields(labels):
    """status_label, status_labels and not_observed of an output."""
    labels = ordered_labels(labels)
    return {'status_label': labels[0] if labels else None, 'status_labels': labels,
            'not_observed': any(label in labels for label in NOT_OBSERVED_STATUSES)}


def _tokens(value, where):
    items = value if isinstance(value, list) else [value]
    if not all(isinstance(item, str) for item in items):
        raise InputError(f'{where}: a label value must be a string or a list of strings')
    tokens = [t for item in items for t in re.split(r'[,;\s]+', item.strip().lower()) if t]
    if not tokens:
        raise InputError(f'{where}: empty label value')
    return tokens


class Carry:
    """Sticky labels carried from the inputs (and --status), with where each came from."""

    def __init__(self):
        self.labels = []
        self.sources = []

    def _add(self, label, where):
        if label in STICKY_STATUSES:  # an input's own non-sticky label is never adopted
            if label not in self.labels:
                self.labels.append(label)
            self.sources.append({'source': where, 'label': label})

    def label_value(self, value, where):
        for token in _tokens(value, where):
            if token not in ARTIFACT_LABELS:
                raise InputError(f'{where}: {token!r} is not an artifact status label; known: {list(ARTIFACT_LABELS)}')
            self._add(token, where)

    def status_value(self, value, where):
        for token in _tokens(value, where):
            if token in ARTIFACT_LABELS:
                self._add(token, where)
            elif token in RUN_STATUSES:
                mapped = artifact_labels(token, ())
                if mapped is None:
                    raise InputError(f'{where}: run status {token!r}: no artifact may exist from such a run')
                for label in mapped:
                    self._add(label, where)
            else:
                raise InputError(f'{where}: {token!r} is neither an artifact status label nor a run status')

    def field(self, key, value, where):
        """A status_label, status_labels or status field (key case-insensitive); other keys are ignored."""
        name = key.strip().lower()
        if name in LABEL_KEYS:
            self.label_value(value, f'{where} {name}')
        elif name == 'status':
            self.status_value(value, f'{where} status')

    def comment(self, text, where):
        """A '#' comment line of a CSV (without the '#')."""
        match = re.match(r'\s*(status_labels?|status)\s*[:=]\s*(.*?)\s*$', text, re.I)
        if match:
            self.field(match.group(1), match.group(2), where)
            return
        first = re.match(r'\s*([A-Za-z]+)', text)
        if first and first.group(1).lower() in NOT_OBSERVED_STATUSES:
            self._add(first.group(1).lower(), f'{where} header comment')


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input. Subparsers inherit it."""

    def error(self, message):
        print(json.dumps(dict({'status': 'rejected'}, **label_fields([]), ok=False, error_kind='invalid-input',
                              error=message), indent=2))
        self.print_usage(sys.stderr)
        self.exit(2, f'{self.prog}: error: {message}\n')


# ----------------------------------------------------------------------------------------------- config and inputs

def _number(value, name, low=None, strict=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InputError(f'{name} must be a finite number')
    if low is not None and (value <= low if strict else value < low):
        raise InputError(f'{name} must be {">" if strict else ">="} {low}')
    return float(value)


def _labels(value, name):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v for v in value):
        raise InputError(f'{name} must be a non-empty string or list of strings')
    return set(value)


def load_config(path, carry=None):
    carry = Carry() if carry is None else carry
    try:
        with open(path, encoding='utf-8') as handle:
            cfg = json.load(handle)
    except OSError as exc:
        raise InputError(f'cannot read {path}: {exc}')
    except ValueError as exc:
        raise InputError(f'{path} is not valid JSON: {exc}')
    if not isinstance(cfg, dict):
        raise InputError('the config must be a JSON object')
    for key, value in cfg.items():
        carry.field(key, value, f'{path}')
    out = {}
    out['e_over_pi'] = _number(cfg.get('e_over_pi', 1.0), 'e_over_pi', 0.0, strict=True)
    volume = cfg.get('volume_definition')
    if volume not in VOLUME_DEFINITIONS:
        raise InputError(f'volume_definition must be one of {list(VOLUME_DEFINITIONS)}')
    out['volume_definition'] = volume
    edges = cfg.get('density_edges_gev_per_cm3')
    if not isinstance(edges, list) or len(edges) < 3:
        raise InputError('density_edges_gev_per_cm3 must list at least three edges (two density bins)')
    edges = [_number(e, 'density edge', 0.0) for e in edges]
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise InputError('density_edges_gev_per_cm3 must be strictly increasing')
    out['edges'] = edges
    ranges = cfg.get('energy_ranges_gev')
    if not isinstance(ranges, list) or not ranges:
        raise InputError('energy_ranges_gev must be a non-empty list of [low, high] pairs')
    parsed = []
    for item in ranges:
        if not isinstance(item, list) or len(item) != 2:
            raise InputError('each energy range must be a [low, high] pair')
        low, high = (_number(v, 'energy range bound', 0.0, strict=True) for v in item)
        if high <= low:
            raise InputError('an energy range must have high > low')
        parsed.append((low, high))
    parsed.sort()
    if any(b[0] < a[1] for a, b in zip(parsed, parsed[1:])):
        raise InputError('energy ranges must not overlap')
    out['ranges'] = parsed
    out['split_train'] = _labels(cfg.get('split_train', 'train'), 'split_train')
    out['split_test'] = _labels(cfg.get('split_test', 'test'), 'split_test')
    if out['split_train'] & out['split_test']:
        raise InputError('train/test overlap: split value(s) '
                         f'{sorted(out["split_train"] & out["split_test"])} are named as both training and test')
    if cfg.get('input_kind') not in INPUT_KINDS:
        raise InputError(f'input_kind must be one of {list(INPUT_KINDS)}')
    out['input_kind'] = cfg['input_kind']
    if cfg['input_kind'] in KIND_LABELS:
        carry.label_value(KIND_LABELS[cfg['input_kind']], f'{path} input_kind {cfg["input_kind"]}')
    if cfg.get('reference_kind') not in REFERENCE_KINDS:
        raise InputError(f'reference_kind must be one of {list(REFERENCE_KINDS)}')
    out['reference_kind'] = cfg['reference_kind']
    description = cfg.get('reference_description', '')
    if not isinstance(description, str):
        raise InputError('reference_description must be a string')
    if out['reference_kind'] == 'proxy' and not description.strip():
        raise InputError('reference_kind proxy needs reference_description (the non-calorimetric proxy)')
    out['reference_description'] = description
    claimed = _number(cfg.get('claimed_e_over_h'), 'claimed_e_over_h')
    if claimed <= 1.0:
        raise InputError('claimed_e_over_h must exceed 1 (the positive control needs non-compensation)')
    out['claimed_e_over_h'] = claimed
    basis = cfg.get('claimed_e_over_h_basis')
    if not isinstance(basis, str) or not basis.strip():
        raise InputError('claimed_e_over_h_basis must say where the claimed e/h comes from')
    out['claimed_e_over_h_basis'] = basis
    out['min_cells_per_bin'] = int(_number(cfg.get('min_cells_per_bin', 10), 'min_cells_per_bin', 1))
    out['min_pivot_ratio'] = _number(cfg.get('min_pivot_ratio', 1e-8), 'min_pivot_ratio', 0.0, strict=True)
    for key, defaults in (('control', CONTROL_DEFAULTS), ('generator', GENERATOR_DEFAULTS)):
        block = cfg.get(key, {})
        if not isinstance(block, dict):
            raise InputError(f'{key} must be an object')
        unknown = sorted(set(block) - set(defaults))
        if unknown:
            raise InputError(f'unknown {key} key(s): {unknown}')
        out[key] = dict(defaults, **block)
    ctl = out['control']
    ctl['flat_alpha'] = _number(ctl['flat_alpha'], 'control.flat_alpha', 0.0, strict=True)
    ctl['detection_p'] = _number(ctl['detection_p'], 'control.detection_p', 0.0, strict=True)
    if ctl['flat_alpha'] >= 1 or ctl['detection_p'] >= 1:
        raise InputError('control.flat_alpha and control.detection_p must be below 1')
    ctl['no_gain_z'] = _number(ctl['no_gain_z'], 'control.no_gain_z', 0.0, strict=True)
    ctl['seed'] = int(_number(ctl['seed'], 'control.seed', 0))
    gen = out['generator']
    energies = gen['energies_gev']
    if not isinstance(energies, list) or not energies:
        raise InputError('generator.energies_gev must be a non-empty list')
    gen['energies_gev'] = [_number(e, 'generator energy', 0.0, strict=True) for e in energies]
    gen['events_per_energy'] = int(_number(gen['events_per_energy'], 'generator.events_per_energy', 1))
    gen['test_fraction'] = _number(gen['test_fraction'], 'generator.test_fraction', 0.0)
    if gen['test_fraction'] >= 1:
        raise InputError('generator.test_fraction must be below 1')
    gen['ecal_track_gev'] = _number(gen['ecal_track_gev'], 'generator.ecal_track_gev', 0.0)
    gen['event_stochastic'] = _number(gen['event_stochastic'], 'generator.event_stochastic', 0.0)
    gen['cell_volume_cm3'] = _number(gen['cell_volume_cm3'], 'generator.cell_volume_cm3', 0.0, strict=True)
    gen['cell_fluctuation'] = _number(gen['cell_fluctuation'], 'generator.cell_fluctuation', 0.0)
    gen['seed'] = int(_number(gen['seed'], 'generator.seed', 0))
    if any(e <= gen['ecal_track_gev'] for e in gen['energies_gev']):
        raise InputError('every generator energy must exceed generator.ecal_track_gev')
    return out


def _read_csv(path, required, carry, optional=()):
    """Rows as (line number, dict); '#' lines are comments (their labels are carried), label columns are carried."""
    lines, numbers = [], []
    try:
        with open(path, newline='', encoding='utf-8') as handle:
            for n, line in enumerate(handle, 1):
                stripped = line.strip()
                if stripped.startswith('#'):
                    carry.comment(stripped[1:], f'{path} line {n}')
                    continue
                lines.append(line)
                numbers.append(n)
        reader = csv.DictReader(lines)
        fields = reader.fieldnames or []
        missing = [c for c in required if c not in fields]
        if missing:
            raise InputError(f'{path}: missing column(s) {missing}')
        rows = []
        for row in reader:
            rows.append((numbers[min(reader.line_num, len(numbers)) - 1], row))
    except OSError as exc:
        raise InputError(f'cannot read {path}: {exc}')
    except UnicodeDecodeError as exc:
        raise InputError(f'{path}: not UTF-8 text: {exc}')
    except csv.Error as exc:
        raise InputError(f'{path}: malformed CSV: {exc}')
    label_columns = [c for c in fields if c and c.strip().lower() in LABEL_KEYS + ('status',)]
    seen = set()
    for n, row in rows:
        for column in label_columns:
            value = row.get(column)
            if value is None or not value.strip() or (column, value) in seen:
                continue
            seen.add((column, value))
            carry.field(column, value, f'{path} line {n} column')
    return rows, [c for c in optional if c in fields]


def _float(text, what):
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise InputError(f'{what}: {text!r} is not a number')
    if not math.isfinite(value):
        raise InputError(f'{what}: non-finite value {text!r}')
    return value


def bin_index(density, edges):
    """Density bin; below the first edge -> first bin, at or above the last edge -> last bin."""
    nbins = len(edges) - 1
    for k in range(nbins - 1):
        if density < edges[k + 1]:
            return k
    return nbins - 1


def load_inputs(cells_path, events_path, cfg, bin_on_true, carry):
    erows, _ = _read_csv(events_path, ('event_id', 'e_reference_gev', 'e_ecal_track_gev', 'e_tail_gev', 'split',
                                       'selected'), carry)
    crows, optional = _read_csv(cells_path, ('event_id', 'cell_energy_gev', 'cell_volume_cm3'), carry,
                                ('true_deposit_gev',))
    if bin_on_true and 'true_deposit_gev' not in optional:
        raise InputError('--bin-on-true needs a true_deposit_gev column in the cells CSV')
    nbins = len(cfg['edges']) - 1
    events = {}
    splits = {}
    for n, row in erows:
        eid = row['event_id']
        split = row['split']
        splits.setdefault(eid, set()).add(split)
        if eid in events:
            continue
        selected = row['selected'].strip()
        if selected not in ('0', '1'):
            raise InputError(f'{events_path} line {n}: selected must be 0 or 1')
        e_ref = _float(row['e_reference_gev'], f'{events_path} line {n} e_reference_gev')
        if e_ref <= 0:
            raise InputError(f'{events_path} line {n}: e_reference_gev must be positive')
        events[eid] = {'id': eid, 'e_ref': e_ref,
                       'e_ecal': _float(row['e_ecal_track_gev'], f'{events_path} line {n} e_ecal_track_gev'),
                       'e_tail': _float(row['e_tail_gev'], f'{events_path} line {n} e_tail_gev'),
                       'split_value': split, 'selected': selected == '1',
                       'sums': [0.0] * nbins, 'counts': [0] * nbins, 'raw': 0.0}
    both = sorted(eid for eid, values in splits.items()
                  if values & cfg['split_train'] and values & cfg['split_test'])
    if both:
        raise InputError(f'train/test overlap: event id(s) {both[:5]} appear in both the training and the test split')
    seen = {}
    for _, row in erows:
        seen[row['event_id']] = seen.get(row['event_id'], 0) + 1
    duplicated = sorted(eid for eid, count in seen.items() if count > 1)
    if duplicated:
        raise InputError(f'duplicate event id(s) in {events_path}: {duplicated[:5]}')
    for n, row in crows:
        event = events.get(row['event_id'])
        if event is None:
            raise InputError(f'{cells_path} line {n}: event_id {row["event_id"]!r} is not in the events CSV')
        energy = _float(row['cell_energy_gev'], f'{cells_path} line {n} cell_energy_gev')
        volume = _float(row['cell_volume_cm3'], f'{cells_path} line {n} cell_volume_cm3')
        if volume <= 0:
            raise InputError(f'{cells_path} line {n}: cell_volume_cm3 must be positive')
        basis = _float(row['true_deposit_gev'], f'{cells_path} line {n} true_deposit_gev') if bin_on_true else energy
        k = bin_index(basis / volume, cfg['edges'])
        event['sums'][k] += energy
        event['counts'][k] += 1
        event['raw'] += energy
    out = []
    for event in events.values():
        split = event.pop('split_value')
        event['split'] = 'train' if split in cfg['split_train'] else 'test' if split in cfg['split_test'] else None
        out.append(event)
    return out


# --------------------------------------------------------------------------------------------------------- generator

def _mean_fem(energy):
    return min(0.95, max(0.05, 1.0 - energy ** (FEM_EXPONENT - 1.0)))


def _draw_cells(rng, rng_cells, total, bins, edges, volume, fluctuation, true_factor):
    """Split a visible energy into cells with densities log-uniform inside the given bins."""
    cells = []
    remaining = total
    while remaining > 1e-12:
        k = rng.choice(bins)
        low = edges[k] if edges[k] > 0 else edges[k + 1] / 10.0
        rho = math.exp(rng.uniform(math.log(low), math.log(edges[k + 1])))
        vol = volume
        energy = rho * vol
        if energy >= remaining:
            energy, vol = remaining, remaining / rho
        remaining -= energy
        true = energy * true_factor
        if fluctuation > 0:
            shape = 1.0 / (fluctuation * fluctuation)
            energy *= rng_cells.gammavariate(shape, 1.0 / shape)
        cells.append((energy, vol, true))
    return cells


def generate_event(seed, index, e_ref, cfg, e_over_h, fluctuation, ecal):
    """One toy event: (cells, ECAL-track energy). EM cells in the upper half of the density bins, hadronic in the
    lower half.

    Each event has its own random streams, seeded by (seed, index), and the cell-level fluctuation a stream of its
    own: a negative and a positive sample with the same seed share f_em, the ECAL-track term and the cell densities
    (common random numbers), so their weight errors are compared at nearly the same design."""
    rng = random.Random(f'{seed}:{index}')
    rng_cells = random.Random(f'{seed}:{index}:cells')
    gen = cfg['generator']
    nbins = len(cfg['edges']) - 1
    lower, upper = list(range(nbins // 2)), list(range(nbins // 2, nbins))
    e_had = e_ref - ecal
    mean = _mean_fem(e_had)
    f_em = rng.betavariate(mean * FEM_CONCENTRATION, (1.0 - mean) * FEM_CONCENTRATION)
    e_ecal = ecal + gen['event_stochastic'] * math.sqrt(e_ref) * rng.gauss(0.0, 1.0)
    h_over_e = 1.0 / e_over_h
    volume = gen['cell_volume_cm3']
    cells = _draw_cells(rng, rng_cells, f_em * e_had, upper, cfg['edges'], volume, fluctuation, 1.0)
    cells += _draw_cells(rng, rng_cells, (1.0 - f_em) * e_had * h_over_e, lower, cfg['edges'], volume, fluctuation,
                         e_over_h)
    return cells, e_ecal


def control_events(cfg, template, kind, seed):
    """Generated events with the reference energies and split of the template events; bin sums only."""
    e_over_h = 1.0 if kind == 'negative' else cfg['claimed_e_over_h']
    fluctuation = 0.0 if kind == 'negative' else cfg['generator']['cell_fluctuation']
    nbins = len(cfg['edges']) - 1
    out = []
    for i, ev in enumerate(template):
        sums, counts, raw = [0.0] * nbins, [0] * nbins, 0.0
        cells, e_ecal = generate_event(seed, i, ev['e_ref'], cfg, e_over_h, fluctuation, 0.0)
        for energy, vol, _ in cells:
            k = bin_index(energy / vol, cfg['edges'])
            sums[k] += energy
            counts[k] += 1
            raw += energy
        out.append({'id': f'{kind}-{i}', 'e_ref': ev['e_ref'], 'e_ecal': e_ecal, 'e_tail': 0.0, 'split': ev['split'],
                    'selected': True, 'sums': sums, 'counts': counts, 'raw': raw})
    return out


def cmd_generate(args, cfg, carry):
    carry.label_value('synthetic', 'generate')
    if args.status in UPGRADED:
        raise InputError(f'--status {args.status}: the generated events are synthetic; an upgrading label is refused')
    labels = label_fields(carry.labels + ([args.status] if args.status else []))
    gen = cfg['generator']
    seed = gen['seed'] if args.seed is None else args.seed
    rng_split = random.Random(f'{seed}:split')
    if args.kind == 'negative':
        e_over_h, fluctuation = 1.0, 0.0
    else:
        e_over_h = cfg['claimed_e_over_h'] if args.e_over_h is None else args.e_over_h
        fluctuation = gen['cell_fluctuation'] if args.cell_fluctuation is None else args.cell_fluctuation
    if not (math.isfinite(e_over_h) and e_over_h > 0) or not (math.isfinite(fluctuation) and fluctuation >= 0):
        raise InputError('--e-over-h must be positive and --cell-fluctuation non-negative')
    per_energy = gen['events_per_energy'] if args.events_per_energy is None else args.events_per_energy
    if per_energy < 1:
        raise InputError('--events-per-energy must be at least 1')
    train_label, test_label = sorted(cfg['split_train'])[0], sorted(cfg['split_test'])[0]
    ncells = 0
    nevents = 0
    try:
        with open(args.cells_out, 'w', newline='', encoding='utf-8') as cfile, \
                open(args.events_out, 'w', newline='', encoding='utf-8') as efile:
            cw, ew = csv.writer(cfile), csv.writer(efile)
            for handle in (cfile, efile):
                handle.write('# SYNTHETIC toy events written by software_compensation.py generate; not the performance '
                             'of any detector\n')
                handle.write(f'# status_label: {labels["status_label"]}\n')
                handle.write(f'# status_labels: {", ".join(labels["status_labels"])}\n')
                handle.write(f'# not_observed: {"true" if labels["not_observed"] else "false"}\n')
            cw.writerow(['event_id', 'cell_energy_gev', 'cell_volume_cm3', 'true_deposit_gev'])
            ew.writerow(['event_id', 'e_reference_gev', 'e_ecal_track_gev', 'e_tail_gev', 'split', 'selected'])
            for energy in gen['energies_gev']:
                for _ in range(per_energy):
                    eid = f'e{nevents}'
                    nevents += 1
                    split = test_label if rng_split.random() < gen['test_fraction'] else train_label
                    cells, e_ecal = generate_event(seed, nevents - 1, energy, cfg, e_over_h, fluctuation,
                                                   gen['ecal_track_gev'])
                    ew.writerow([eid, repr(energy), repr(e_ecal), '0.0', split, '1'])
                    for e_cell, vol, true in cells:
                        cw.writerow([eid, repr(e_cell), repr(vol), repr(true)])
                    ncells += len(cells)
    except OSError as exc:
        raise InputError(f'cannot write the outputs: {exc}')
    return {'status': 'ok', **labels, 'input_labels': carry.sources, 'ok': True, 'kind': args.kind, 'e_over_h': e_over_h,
            'cell_fluctuation': fluctuation, 'event_stochastic': gen['event_stochastic'], 'seed': seed,
            'events': nevents, 'cells': ncells, 'energies_gev': gen['energies_gev'],
            'ecal_track_gev': gen['ecal_track_gev'], 'cells_csv': str(args.cells_out),
            'events_csv': str(args.events_out),
            'note': 'synthetic toy events (two-component model); not the performance of any detector'}


# --------------------------------------------------------------------------------------------------------------- fit

def _range_of(energy, ranges):
    for r, (low, high) in enumerate(ranges):
        if low <= energy < high:
            return r
    return None


def _nearest_range(energy, ranges):
    return min(range(len(ranges)), key=lambda r: min(abs(energy - ranges[r][0]), abs(energy - ranges[r][1])))


def _flatness(weights, covariance):
    """chi2 of the weights about their generalised-least-squares mean (full covariance), ndf = K - 1."""
    k = len(weights)
    identity = [[1.0 if i == j else 0.0 for j in range(k)] for i in range(k)]
    inverse = solve(covariance, identity, what='weight covariance')
    ones = [sum(inverse[i]) for i in range(k)]
    denom = sum(ones)
    mean = sum(ones[i] * weights[i] for i in range(k)) / denom
    delta = [w - mean for w in weights]
    chi2 = sum(delta[i] * inverse[i][j] * delta[j] for i in range(k) for j in range(k))
    return max(chi2, 0.0), k - 1, mean


def fit_range(train, cfg):
    """Weights of one energy range by linear least squares, with the covariance and the flatness chi2."""
    nbins = len(cfg['edges']) - 1
    epi = cfg['e_over_pi']
    out = {'training_events': len(train), 'cells_per_bin': [sum(ev['counts'][k] for ev in train)
                                                            for k in range(nbins)], 'failures': []}
    empty = [k for k, c in enumerate(out['cells_per_bin']) if c == 0]
    sparse = [k for k, c in enumerate(out['cells_per_bin']) if 0 < c < cfg['min_cells_per_bin']]
    if empty:
        out['failures'].append({'reason': 'empty-bin', 'bins': empty})
    if sparse:
        out['failures'].append({'reason': 'sparse-bin', 'bins': sparse, 'min_cells_per_bin': cfg['min_cells_per_bin']})
    if len(train) <= nbins:
        out['failures'].append({'reason': 'unconstrained-weight',
                                'detail': f'{len(train)} training events for {nbins} weights'})
    if out['failures']:
        return out
    rows = [[epi * s for s in ev['sums']] for ev in train]
    targets = [ev['e_ref'] - ev['e_ecal'] - epi * ev['e_tail'] for ev in train]
    a = [[math.fsum(r[i] * r[j] for r in rows) for j in range(nbins)] for i in range(nbins)]
    b = [math.fsum(r[i] * t for r, t in zip(rows, targets)) for i in range(nbins)]
    if any(a[i][i] <= 0 for i in range(nbins)):
        out['failures'].append({'reason': 'unconstrained-weight', 'detail': 'a density bin holds no energy'})
        return out
    diag = [math.sqrt(a[i][i]) for i in range(nbins)]
    scaled = [[a[i][j] / (diag[i] * diag[j]) for j in range(nbins)] for i in range(nbins)]
    info = {}
    try:
        inv_scaled = solve(scaled, [[1.0 if i == j else 0.0 for j in range(nbins)] for i in range(nbins)],
                           what='normal matrix', info=info)
    except LinAlgError:
        info['min_pivot_ratio'] = 0.0
        inv_scaled = None
    out['min_pivot_ratio'] = info.get('min_pivot_ratio')
    if inv_scaled is None or info['min_pivot_ratio'] < cfg['min_pivot_ratio']:
        out['failures'].append({'reason': 'unconstrained-weight',
                                'detail': 'smallest pivot of the unit-diagonal normal matrix '
                                          f'{info["min_pivot_ratio"]:.3g} < min_pivot_ratio '
                                          f'{cfg["min_pivot_ratio"]:g}'})
        return out
    inverse = [[inv_scaled[i][j] / (diag[i] * diag[j]) for j in range(nbins)] for i in range(nbins)]
    weights = [math.fsum(inverse[i][j] * b[j] for j in range(nbins)) for i in range(nbins)]
    residuals = [t - math.fsum(w * x for w, x in zip(weights, r)) for r, t in zip(rows, targets)]
    ndof = len(train) - nbins
    variance = math.fsum(x * x for x in residuals) / ndof
    covariance = [[variance * inverse[i][j] for j in range(nbins)] for i in range(nbins)]
    out['weights'] = weights
    out['weight_errors'] = [math.sqrt(max(covariance[i][i], 0.0)) for i in range(nbins)]
    out['covariance'] = covariance
    out['residual_rms_gev'] = math.sqrt(variance)
    out['flatness'] = None  # an exact fit (zero residuals) has no error scale to judge flatness against
    if variance > 0:
        try:
            chi2, ndf, mean = _flatness(weights, covariance)
        except LinAlgError:
            pass
        else:
            out['flatness'] = {'chi2': chi2, 'ndf': ndf, 'p_value': chi2_sf(chi2, ndf), 'weighted_mean': mean}
    return out


def _group_stats(values):
    n = len(values)
    mean = statistics.fmean(values)
    std = statistics.stdev(values) if n > 1 else 0.0
    return n, mean, std


def analyse(events, cfg, allow_outside):
    """Fit per range on the training split, apply on the test split; returns the result and its failures."""
    ranges = cfg['ranges']
    epi = cfg['e_over_pi']
    failures = []
    warnings = []
    train = [ev for ev in events if ev['split'] == 'train' and ev['selected']]
    test_events = [ev for ev in events if ev['split'] == 'test' and ev['selected']]
    per_range = [[] for _ in ranges]
    outside_train = 0
    for ev in train:
        r = _range_of(ev['e_ref'], ranges)
        if r is None:
            outside_train += 1
        else:
            per_range[r].append(ev)
    if outside_train:
        warnings.append(f'{outside_train} training event(s) have a reference energy outside every energy range '
                        'and are not used')
    fits = []
    for r, subset in enumerate(per_range):
        fit = fit_range(subset, cfg)
        fit['energy_range_gev'] = list(ranges[r])
        for f in fit['failures']:
            failures.append(dict(f, energy_range_gev=list(ranges[r])))
        fits.append(fit)
    if not test_events:
        failures.append({'reason': 'no-test-events', 'detail': 'the test split has no selected events'})
    outside = []
    applied = []
    for ev in test_events:
        e_raw = ev['e_ecal'] + epi * (ev['raw'] + ev['e_tail'])
        r = _range_of(e_raw, ranges)
        ref_in = _range_of(ev['e_ref'], ranges) is not None
        if r is None or not ref_in:
            outside.append(ev['id'])
            if not allow_outside:
                continue
            if r is None:
                r = _nearest_range(e_raw, ranges)
        fit = fits[r]
        if 'weights' not in fit:
            continue
        e_lc = ev['e_ecal'] + epi * (math.fsum(w * s for w, s in zip(fit['weights'], ev['sums'])) + ev['e_tail'])
        applied.append((ev['e_ref'], e_raw, e_lc, r))
    forced = False
    if outside:
        if allow_outside:
            forced = True
            warnings.append(f'{len(outside)} test event(s) outside the trained energy ranges were corrected with the '
                            'nearest range (forced with --allow-outside-validated-range)')
        else:
            failures.append({'reason': 'outside-trained-range', 'events': len(outside), 'first_ids': outside[:5],
                             'trained_ranges_gev': [list(r) for r in ranges]})
    distinct = sorted({e for e, _, _, _ in applied})
    by_energy = len(distinct) <= MAX_DISTINCT_ENERGIES
    groups = {}
    for e_ref, e_raw, e_lc, r in applied:
        key = e_ref if by_energy else _range_of(e_ref, ranges)
        groups.setdefault(key, []).append((e_ref, e_raw / e_ref, e_lc / e_ref))
    per_energy = []
    points_before, points_after = [], []
    for key in sorted(k for k in groups if k is not None):
        rows = groups[key]
        n, mean_e, _ = _group_stats([x[0] for x in rows])
        if n < 2:
            warnings.append(f'test group at {mean_e:g} GeV has one event; no resolution')
            continue
        entry = {'e_reference_gev': mean_e, 'events': n}
        for label, idx, points in (('before', 1, points_before), ('after', 2, points_after)):
            _, mean_r, std_r = _group_stats([x[idx] for x in rows])
            res = std_r / mean_r if mean_r > 0 else None
            entry[label] = {'mean_response': mean_r, 'mean_response_error': std_r / math.sqrt(n),
                            'sigma_over_e': res,
                            'sigma_over_e_error': None if res is None else res / math.sqrt(2.0 * (n - 1))}
            if res is not None and 0 < res <= 1:
                points.append([mean_e, res, res / math.sqrt(2.0 * (n - 1))])
        rb, ra = entry['before']['sigma_over_e'], entry['after']['sigma_over_e']
        if rb and ra:
            ratio = ra / rb
            entry['resolution_ratio_after_over_before'] = ratio
            # both relative errors 1/sqrt(2(n-1)) added in quadrature (ignores their positive correlation: conservative)
            entry['resolution_ratio_error'] = ratio * math.sqrt(2.0 / (2.0 * (n - 1)))
        per_energy.append(entry)
    resolution_fit = {}
    for label, points in (('before', points_before), ('after', points_after)):
        try:
            resolution_fit[label] = dict(fit_resolution(points), fitted=True)
        except ValueError as exc:
            resolution_fit[label] = {'fitted': False, 'reason': str(exc)}
            warnings.append(f'three-term resolution fit ({label}) not done: {exc}')
    flat = [f['flatness'] for f in fits if f.get('flatness')]
    combined = None
    if flat and len(flat) == len(fits):
        chi2 = math.fsum(f['chi2'] for f in flat)
        ndf = sum(f['ndf'] for f in flat)
        combined = {'chi2': chi2, 'ndf': ndf, 'p_value': chi2_sf(chi2, ndf)}
    return {'fits': fits, 'test_events': len(test_events), 'test_events_corrected': len(applied),
            'grouping': 'reference-energy' if by_energy else 'energy-range', 'per_energy': per_energy,
            'resolution_fit': resolution_fit, 'weights_flatness': combined, 'forced_outside': forced,
            'failures': failures, 'warnings': warnings}


def evaluate_controls(events, cfg, allow_outside):
    """Negative (e/h = 1) and positive (claimed e/h) controls of the same size, energies, split and binning."""
    ctl = cfg['control']
    # the events whose reference energy is inside the trained ranges: the control verdict does not depend on the
    # domain check, which the input fit reports on its own
    template = [ev for ev in events if ev['selected'] and ev['split'] in ('train', 'test')
                and _range_of(ev['e_ref'], cfg['ranges']) is not None]
    results = {}
    for kind in ('negative', 'positive'):  # the same seed: common random numbers
        res = analyse(control_events(cfg, template, kind, ctl['seed']), cfg, allow_outside)
        results[kind] = res
    neg, pos = results['negative'], results['positive']
    nrep = {'e_over_h': 1.0, 'cell_fluctuation': 0.0, 'events': len(template),
            'fit_failures': neg['failures'], 'weights': [f.get('weights') for f in neg['fits']],
            'weight_errors': [f.get('weight_errors') for f in neg['fits']], 'flatness': neg['weights_flatness']}
    prep = {'e_over_h': cfg['claimed_e_over_h'], 'basis': cfg['claimed_e_over_h_basis'],
            'cell_fluctuation': cfg['generator']['cell_fluctuation'], 'events': len(template),
            'fit_failures': pos['failures'], 'weights': [f.get('weights') for f in pos['fits']],
            'weight_errors': [f.get('weight_errors') for f in pos['fits']], 'flatness': pos['weights_flatness']}
    reasons = []
    nf, pf = neg['weights_flatness'], pos['weights_flatness']
    nrep['flat'] = bool(not neg['failures'] and nf is not None and nf['p_value'] > ctl['flat_alpha'])
    gains = []
    for entry in neg['per_energy']:
        ratio = entry.get('resolution_ratio_after_over_before')
        if ratio is None:
            continue
        z = (ratio - 1.0) / entry['resolution_ratio_error'] if entry['resolution_ratio_error'] > 0 else 0.0
        gains.append({'e_reference_gev': entry['e_reference_gev'], 'ratio': ratio,
                      'ratio_error': entry['resolution_ratio_error'], 'z': z})
    nrep['resolution_ratios'] = gains
    nrep['no_gain'] = bool(gains) and all(abs(g['z']) <= ctl['no_gain_z'] for g in gains)
    larger = []
    ratios = []
    if not neg['failures'] and not pos['failures']:
        for r, (fn, fp) in enumerate(zip(neg['fits'], pos['fits'])):
            # an error estimate is itself uncertain by about 1/sqrt(2 ndof): "no larger" within no_gain_z of that
            ndof = fn['training_events'] - len(fn['weights'])
            allowed = 1.0 + ctl['no_gain_z'] / math.sqrt(2.0 * ndof)
            ratio = max(fn['weight_errors']) / max(fp['weight_errors'])
            ratios.append({'energy_range_gev': list(cfg['ranges'][r]), 'ratio': ratio, 'allowed': allowed})
            if ratio > allowed:
                larger.append(list(cfg['ranges'][r]))
    nrep['max_error_ratio_negative_over_positive'] = ratios
    nrep['errors_not_larger'] = bool(not neg['failures'] and not pos['failures'] and not larger)
    nrep['ranges_with_larger_errors'] = larger
    nrep['passed'] = nrep['flat'] and nrep['no_gain'] and nrep['errors_not_larger']
    prep['detected'] = bool(not pos['failures'] and pf is not None and pf['p_value'] < ctl['detection_p'])
    prep['resolution_ratios'] = [{'e_reference_gev': e['e_reference_gev'],
                                  'ratio': e.get('resolution_ratio_after_over_before')} for e in pos['per_energy']]
    prep['passed'] = prep['detected']
    if not nrep['flat']:
        reasons.append('negative-control-not-flat')
    if not nrep['no_gain']:
        reasons.append('negative-control-resolution-gain')
    if not nrep['errors_not_larger']:
        reasons.append('negative-control-errors-larger')
    if not prep['detected']:
        reasons.append('control-not-detected')
    return {'flat_alpha': ctl['flat_alpha'], 'detection_p': ctl['detection_p'], 'no_gain_z': ctl['no_gain_z'],
            'seed': ctl['seed'], 'negative': nrep, 'positive': prep}, reasons


def cmd_fit(args, cfg, carry):
    events = load_inputs(args.cells, args.events, cfg, args.bin_on_true, carry)
    carried = list(carry.labels)
    if args.status in UPGRADED and carried:
        raise InputError(f'--status {args.status}: the inputs carry {ordered_labels(carried)}; an upgrading label is '
                         'refused')
    result = analyse(events, cfg, args.allow_outside_validated_range)
    controls, control_reasons = evaluate_controls(events, cfg, args.allow_outside_validated_range)
    reasons = sorted({f['reason'] for f in result['failures']} | set(control_reasons))
    if reasons:
        label = 'failed'
        why = 'failed: ' + ', '.join(reasons)
    elif result['forced_outside']:
        label = 'outside-validated-range'
        why = 'test events outside the trained energy ranges were corrected (forced)'
    elif carried or args.status in STICKY_STATUSES:
        sticky = ordered_labels(carried + ([args.status] if args.status in STICKY_STATUSES else []))
        label = None if set(sticky) & {'synthetic', 'asimov', 'unvalidated', 'failed'} else 'unvalidated'
        why = f'carried label(s) {sticky}' + ('' if label is None else ': validated-in-scope is barred')
    elif cfg['input_kind'] == 'data' and cfg['reference_kind'] in ('beam', 'proxy'):
        label = 'validated-in-scope'
        why = ('data with a known reference energy independent of the calorimeter, a disjoint test split and both '
               'controls passed')
    else:
        label = 'unvalidated'
        why = (f'input_kind {cfg["input_kind"]} with reference_kind {cfg["reference_kind"]}: validated-in-scope needs '
               'data with a beam or non-calorimetric proxy reference')
    if args.status == 'validated-in-scope' and label != 'validated-in-scope':
        raise InputError(f'--status validated-in-scope: the fit\'s own verdict is {label or ordered_labels(carried)}')
    ok = label != 'failed'
    labels = label_fields(carried + [x for x in (label, args.status) if x])
    weights = []
    for fit in result['fits']:
        weights.append({k: fit.get(k) for k in ('energy_range_gev', 'training_events', 'cells_per_bin', 'weights',
                                                'weight_errors', 'covariance', 'flatness', 'min_pivot_ratio',
                                                'residual_rms_gev', 'failures')})
    out = {'status': 'ok' if ok else 'failed', **labels, 'input_labels': carry.sources, 'ok': ok,
           'status_reason': why,
           'failure_reasons': reasons,
           'method': ('local software compensation, E_LC = E_ecal_track + (e/pi)[sum_i w(rho_i, E_raw) E_i + E_tail] '
                      '(HC3); linear least squares per energy range on the training split; E_raw selects the set'),
           'e_over_pi': cfg['e_over_pi'], 'volume_definition': cfg['volume_definition'],
           'density_basis': 'true_deposit_gev / volume' if args.bin_on_true else 'cell_energy_gev / volume',
           'density_edges_gev_per_cm3': cfg['edges'], 'energy_ranges_gev': [list(r) for r in cfg['ranges']],
           'input_kind': cfg['input_kind'], 'reference_kind': cfg['reference_kind'],
           'reference_description': cfg['reference_description'],
           'weight_sets': weights, 'weights_flatness': result['weights_flatness'],
           'test_events': result['test_events'], 'test_events_corrected': result['test_events_corrected'],
           'test_grouping': result['grouping'], 'linearity_and_resolution': result['per_energy'],
           'resolution_fit': result['resolution_fit'], 'controls': controls,
           'failures': result['failures'], 'warnings': result['warnings']}
    return out


def main(argv=None):
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    gen = sub.add_parser('generate', help='write synthetic control or test events')
    gen.add_argument('--config', required=True, help='config JSON (density bins, energy ranges, generator block)')
    gen.add_argument('--kind', choices=('negative', 'positive'), required=True,
                     help='negative: e/h = 1, no cell-level fluctuation; positive: claimed_e_over_h')
    gen.add_argument('--cells-out', required=True, help='cells CSV to write')
    gen.add_argument('--events-out', required=True, help='events CSV to write')
    gen.add_argument('--e-over-h', type=float, default=None, help='positive kind: override claimed_e_over_h')
    gen.add_argument('--cell-fluctuation', type=float, default=None,
                     help='positive kind: override generator.cell_fluctuation')
    gen.add_argument('--events-per-energy', type=int, default=None, help='override generator.events_per_energy')
    gen.add_argument('--seed', type=int, default=None, help='override generator.seed')
    fit = sub.add_parser('fit', help='fit and validate the weights')
    fit.add_argument('--cells', required=True, help='cells CSV')
    fit.add_argument('--events', required=True, help='events CSV')
    fit.add_argument('--config', required=True, help='config JSON')
    fit.add_argument('--allow-outside-validated-range', action='store_true',
                     help='correct test events outside the trained ranges with the nearest set '
                          '(status outside-validated-range instead of failed)')
    fit.add_argument('--bin-on-true', action='store_true',
                     help='density from true_deposit_gev instead of the cell energy')
    for command in (gen, fit):
        command.add_argument('--status', choices=ARTIFACT_LABELS, default=None,
                             help='artifact label added to the labels carried from the inputs (default none); '
                                  'observed or validated-in-scope is refused when a sticky label is carried')
    args = parser.parse_args(argv)
    carry = Carry()
    try:
        cfg = load_config(args.config, carry)
        out = cmd_generate(args, cfg, carry) if args.command == 'generate' else cmd_fit(args, cfg, carry)
        text = json.dumps(out, indent=2, allow_nan=False)
    except InputError as exc:
        # what was carried so far; an upgrading --status is reported only on a run that is not rejected
        so_far = carry.labels + ([args.status] if args.status and args.status not in UPGRADED else [])
        print(json.dumps(dict({'status': 'rejected'}, **label_fields(so_far), ok=False, error_kind='invalid-input',
                              error=str(exc)), indent=2))
        print(f'software_compensation.py: error: {exc}', file=sys.stderr)
        return exit_code('rejected')
    except ValueError as exc:  # a non-finite number in the result
        so_far = carry.labels + ([args.status] if args.status else [])
        print(json.dumps(dict({'status': 'failed'}, **label_fields(so_far + ['failed']), ok=False,
                              error_kind='failed', error=str(exc)), indent=2))
        print(f'software_compensation.py: error: {exc}', file=sys.stderr)
        return exit_code('failed')
    print(text)
    return exit_code(out['status'])


if __name__ == '__main__':
    raise SystemExit(main())
