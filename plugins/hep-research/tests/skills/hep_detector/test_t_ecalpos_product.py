"""T-ECALPOS: calorimeter_cluster_shapes.py shapes --product, on calo-cluster-product/1 of the calo-cluster adapter.

A product written by hand here (header, one event, end line; the format of
adapters/calo-cluster/assets/calo_recipe/product.py) checks the conversion: MeV to GeV, cell units to mm with the stated
cell width, members and sharing fractions carried, the product's own energy and cell-unit position carried apart from the
recomputed ones, kind two-peak read as split. An incomplete product (no end line), an unknown format and a product without
its cell width are refused (exit 2): the negative controls. Two cell rows for one channel and a member listed twice in
one object are refused (strict-JSON exit 2 with the header's labels); a channel shared by two objects is not. When NumPy and SciPy import, one product is also made by the
adapter's reconstruct CLI from a hand-written calo-cells/1 readout and read back, and one calo-cluster-product/3 from a
labelled calo-cells/2 readout (label simulated-unvalidated) with the adapter's calo-cluster-configuration/2 (skipped with
the reason otherwise). Labels (the Stage D input-label rule): a /3 header's `label` and a /2 configuration's `label` carry
unvalidated (synthetic when the value says synthetic, toy or example), so --status observed is refused; the configuration
is read for its labels even with --noise-mev; an unlabelled /1 product with --status observed gives observed (negative
control). Expectations are computed here from the product text, never from the script's output.
"""
import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_cluster_shapes.py"
ASSETS = ROOT / "adapters" / "calo-cluster" / "assets"
CELL_MM = 22.0
HAVE_NUMERIC = all(importlib.util.find_spec(m) is not None for m in ("numpy", "scipy"))


def run(args, timeout=300):
    res = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout)
    return res.returncode, (json.loads(res.stdout) if res.stdout.strip() else None), res.stderr


def row(channel, e, comp, sat=0):
    return [channel, e, 0.0, e, 1.0, e, sat, comp]


def hand_product(fmt="calo-cluster-product/1", end=True, label=None, grid=None):
    ny = 8
    ch = lambda ix, iy: ix * ny + iy                          # noqa: E731  (the product's channel rule)
    cells = [row(ch(2, 2), 400.0, 0), row(ch(2, 3), 60.0, 0), row(ch(3, 2), 40.0, 0),
             row(ch(5, 5), 300.0, 1), row(ch(5, 6), 90.0, 1), row(ch(5, 7), 280.0, 1)]
    objects = [
        {"object": 0, "component": 0, "kind": "one-peak", "peak_channel": ch(2, 2), "energy": 500.0, "sigma_energy": 9.0,
         "x": 2.6, "y": 2.7, "sigma_x": 0.1, "sigma_y": 0.1, "uncertainty_status": "ok", "saturated": False,
         "energy_bound": "estimate", "members": [[ch(2, 2), 1.0], [ch(2, 3), 1.0], [ch(3, 2), 1.0]]},
        {"object": 1, "component": 1, "kind": "two-peak", "peak_channel": ch(5, 5), "energy": 345.0, "sigma_energy": 9.0,
         "x": 5.5, "y": 5.8, "sigma_x": 0.1, "sigma_y": 0.1, "uncertainty_status": "ok", "saturated": False,
         "energy_bound": "estimate", "members": [[ch(5, 5), 1.0], [ch(5, 6), 0.5]]},
        {"object": 2, "component": 1, "kind": "two-peak", "peak_channel": ch(5, 7), "energy": 325.0, "sigma_energy": 9.0,
         "x": 5.5, "y": 7.3, "sigma_x": 0.1, "sigma_y": 0.1, "uncertainty_status": "ok", "saturated": False,
         "energy_bound": "estimate", "members": [[ch(5, 6), 0.5], [ch(5, 7), 1.0]]}]
    header = {"format": fmt, "recipe": "reco.calo.cell-cluster/1", "product_id": "hand-1",
              "energy_kind": "clustered deposited energy", "energy_unit": "MeV", "position_unit": "cell",
              "grid": {"nx": 8, "ny": ny} if grid is None else grid, "events": 1}
    if label is not None:
        header["label"] = label
    event = {"event": 0, "cells": cells, "objects": objects, "components": [], "dead_channels": []}
    lines = [json.dumps(header), json.dumps(event)]
    if end:
        lines.append(json.dumps({"end": fmt, "events": 1}))
    return "\n".join(lines) + "\n", cells, objects, ny


def expected(cells, objects, ny):
    e = {r[0]: r[5] for r in cells}
    out = []
    for o in objects:
        mem = o["members"]
        dep = sum(e[c] * f for c, f in mem) / 1000.0
        wx = sum(e[c] * f * ((c // ny) + 0.5) * CELL_MM for c, f in mem) / sum(e[c] * f for c, f in mem)
        wy = sum(e[c] * f * ((c % ny) + 0.5) * CELL_MM for c, f in mem) / sum(e[c] * f for c, f in mem)
        out.append((dep, wx, wy))
    return out


class Product(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR"))
        self.addCleanup(self.scratch.cleanup)

    def path(self, name, text):
        p = Path(self.scratch.name) / name
        p.write_text(text, encoding="utf-8")
        return str(p)

    def shapes(self, product, *extra):
        return run(["shapes", "--product", product, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster",
                    "--status", "synthetic", *extra])

    def test_hand_product_is_converted_and_carried(self):
        text, cells, objects, ny = hand_product()
        rc, out, err = self.shapes(self.path("p.jsonl", text), "--cell-size-mm", str(CELL_MM), "--noise-mev", "2.0")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["input"]["format"], "calo-cluster-product/1")
        self.assertEqual(out["energy_unit"], "GeV")
        got = out["clusters"]
        self.assertEqual(len(got), 3)
        for cl, (dep, wx, wy), o in zip(got, expected(cells, objects, ny), objects):
            self.assertAlmostEqual(cl["energy_deposited"], dep, places=12)
            self.assertAlmostEqual(cl["position"]["linear"]["x"], wx, places=9)
            self.assertAlmostEqual(cl["position"]["linear"]["y"], wy, places=9)
            self.assertEqual(cl["sharing_fractions"], [[c, f] for c, f in o["members"]])
            self.assertEqual(cl["product_energy_gev"], o["energy"] / 1000.0)
            self.assertEqual(cl["product_position_cells"], [o["x"], o["y"]])
            self.assertIsNone(cl["energy_corrected"])
        self.assertNotIn("split", got[0]["statuses"])
        self.assertIn("split", got[1]["statuses"])
        self.assertIn("split", got[2]["statuses"])

    def test_incomplete_or_unknown_product_is_refused(self):
        text, *_ = hand_product(end=False)
        rc, out, _ = self.shapes(self.path("noend.jsonl", text), "--cell-size-mm", "10", "--noise-mev", "2")
        self.assertEqual(rc, 2)
        self.assertIn("end line", out["error"])
        text, *_ = hand_product(fmt="calo-cluster-product/9")
        rc, out, _ = self.shapes(self.path("fmt.jsonl", text), "--cell-size-mm", "10", "--noise-mev", "2")
        self.assertEqual(rc, 2)
        text, *_ = hand_product()
        rc, out, _ = self.shapes(self.path("nosize.jsonl", text), "--noise-mev", "2")
        self.assertEqual(rc, 2)
        self.assertIn("cell-size", out["error"])

    def unlabelled(self, product, *extra, code=0):
        rc, out, err = run(["shapes", "--product", product, "--seed-threshold", "4", "--w0", "4", "--log-norm", "cluster",
                            "--cell-size-mm", str(CELL_MM), *extra])
        self.assertEqual(rc, code, f"{out} {err[-300:]}")
        self.assertNotIn("Traceback", err)
        return out

    def test_product_3_header_label_is_carried(self):
        for label, want in (("simulated-unvalidated", ["unvalidated"]), ("synthetic-toy", ["synthetic", "unvalidated"]),
                            ("example", ["synthetic", "unvalidated"]), ("validated-in-scope", ["unvalidated"])):
            with self.subTest(label=label):
                text, *_ = hand_product(fmt="calo-cluster-product/3", label=label)
                product = self.path("p3.jsonl", text)
                out = self.unlabelled(product, "--noise-mev", "2")
                self.assertEqual((out["status_label"], out["status_labels"]), (want[0], want))
                self.assertEqual(out["not_observed"], "synthetic" in want)
                if label != "validated-in-scope":               # a validated value is never adopted, never carried
                    out = self.unlabelled(product, "--noise-mev", "2", "--status", "observed", code=2)
                    self.assertEqual((out["status"], out["status_labels"]), ("rejected", want))
        text, *_ = hand_product(fmt="calo-cluster-product/3", label=7)
        out = self.unlabelled(self.path("p3bad.jsonl", text), "--noise-mev", "2", code=2)
        self.assertEqual(out["status"], "rejected")

    def test_provenance_producer_label_is_carried(self):
        # the sticky user-supplied that the zdcsim fixture tool writes into provenance.producer.label (T-LABELS)
        text, *_ = hand_product(fmt="calo-cluster-product/3", label="simulated-unvalidated")
        lines = text.splitlines()
        header = json.loads(lines[0])
        header["provenance"] = {"producer": {"name": "zdcsim", "source_sha256": "0" * 64, "label": "user-supplied"}}
        product = self.path("p3prov.jsonl", "\n".join([json.dumps(header)] + lines[1:]) + "\n")
        out = self.unlabelled(product, "--noise-mev", "2")
        self.assertEqual((out["status_label"], out["status_labels"]), ("user-supplied", ["user-supplied", "unvalidated"]))
        out = self.unlabelled(product, "--noise-mev", "2", "--status", "observed", code=2)
        self.assertEqual((out["status"], out["status_labels"]), ("rejected", ["user-supplied", "unvalidated"]))
        # negative control: a producer without a label adds nothing beyond the header's own label
        header["provenance"]["producer"].pop("label")
        product = self.path("p3noprov.jsonl", "\n".join([json.dumps(header)] + lines[1:]) + "\n")
        out = self.unlabelled(product, "--noise-mev", "2")
        self.assertEqual(out["status_labels"], ["unvalidated"])
        header["format"] = "calo-cluster-product/1"
        header.pop("label")
        end = json.dumps({"end": "calo-cluster-product/1", "events": 1})
        product = self.path("p1noprov.jsonl", "\n".join([json.dumps(header)] + lines[1:-1] + [end]) + "\n")
        out = self.unlabelled(product, "--noise-mev", "2", "--status", "observed")
        self.assertEqual(out["status_labels"], ["observed"])

    def test_bad_later_line_rejection_carries_the_header_labels(self):
        # rework 2, R/2: the header's labels are carried before a later line is parsed
        text, *_ = hand_product(fmt="calo-cluster-product/3", label="synthetic-toy")
        lines = text.splitlines()
        for bad in ("{not json", '{"event": 0, "cells": [[1, NaN]]}'):
            with self.subTest(bad=bad):
                out = self.unlabelled(self.path("p3late.jsonl", "\n".join([lines[0], bad] + lines[2:]) + "\n"),
                                      "--noise-mev", "2", code=2)
                self.assertEqual((out["status"], out["status_labels"]), ("rejected", ["synthetic", "unvalidated"]))
        out = self.unlabelled(self.path("p3badhead.jsonl", "\n".join(["{not json"] + lines[1:]) + "\n"), "--noise-mev", "2",
                              code=2)
        self.assertEqual(out["status_labels"], ["unvalidated"])        # negative control: a bad header carries nothing

    def test_unlabelled_product_accepts_observed(self):
        # negative control: a /1 product and a /1 configuration carry no label
        text, *_ = hand_product()
        out = self.unlabelled(self.path("p1.jsonl", text), "--configuration", str(ASSETS / "t08-grid-1.configuration.json"),
                              "--status", "observed")
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]), ("observed", ["observed"], False))

    def test_configuration_label_read_with_noise_mev(self):
        text, *_ = hand_product()
        product = self.path("p1.jsonl", text)
        conf = str(ASSETS / "zdcsim-prototype-v2.configuration.json")        # calo-cluster-configuration/2, labelled
        out = self.unlabelled(product, "--noise-mev", "2", "--configuration", conf)
        self.assertEqual((out["status_label"], out["status_labels"]), ("unvalidated", ["unvalidated"]))
        out = self.unlabelled(product, "--noise-mev", "2", "--configuration", conf, "--status", "observed", code=2)
        self.assertEqual((out["status"], out["status_labels"], out["not_observed"]), ("rejected", ["unvalidated"], False))
        conf2 = self.path("conf.json", json.dumps({"format": "calo-cluster-configuration/2", "label": "synthetic",
                                                   "noise_sigma_mev": None}))
        out = self.unlabelled(product, "--noise-mev", "2", "--configuration", conf2, "--status", "unvalidated")
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]),
                         ("synthetic", ["synthetic", "unvalidated"], True))

    def test_noise_that_underflows_in_the_gev_conversion_is_refused(self):
        # F-ECALPOS item 1: a finite positive noise in MeV whose noise_mev / 1000 is 0.0 (subnormal) gave a
        # ZeroDivisionError traceback at E / noise; now a labelled exit-2 rejection
        text, *_ = hand_product(fmt="calo-cluster-product/3", label="simulated-unvalidated")
        product = self.path("p3.jsonl", text)
        for noise in ("1e-321", "5e-324"):
            with self.subTest(noise_mev=noise):
                out = self.unlabelled(product, "--noise-mev", noise, code=2)
                self.assertEqual((out["status"], out["error_kind"], out["status_labels"]),
                                 ("rejected", "invalid-input", ["unvalidated"]))
                self.assertIn("noise", out["error"])
        conf = self.path("conf.json", json.dumps({"format": "calo-cluster-configuration/2", "label": "synthetic",
                                                  "noise_sigma_mev": 1e-322}))
        out = self.unlabelled(product, "--configuration", conf, code=2)
        self.assertEqual((out["status"], out["status_labels"]), ("rejected", ["synthetic", "unvalidated"]))
        self.assertIn("noise", out["error"])
        # negative controls: the smallest noise that stays positive in GeV runs, and so does the configuration's 2 MeV
        out = self.unlabelled(product, "--noise-mev", "1e-300")
        self.assertEqual(out["status_labels"], ["unvalidated"])
        conf = self.path("conf2.json", json.dumps({"format": "calo-cluster-configuration/2", "label": "synthetic",
                                                   "noise_sigma_mev": 2.0}))
        out = self.unlabelled(product, "--configuration", conf)
        self.assertEqual(out["status_labels"], ["synthetic", "unvalidated"])

    def test_grid_without_cells_along_an_axis_is_refused(self):
        # F-ECALPOS item 2: grid ny 0 gave a ZeroDivisionError traceback in divmod(channel, ny); nx 0 and ny 0 are refused
        for grid in ({"nx": 8, "ny": 0}, {"nx": 0, "ny": 8}, {"nx": 8, "ny": -1}):
            with self.subTest(grid=grid):
                text, *_ = hand_product(fmt="calo-cluster-product/3", label="simulated-unvalidated", grid=grid)
                out = self.unlabelled(self.path("g.jsonl", text), "--noise-mev", "2", code=2)
                self.assertEqual((out["status"], out["status_labels"]), ("rejected", ["unvalidated"]))
                self.assertIn("grid", out["error"])
        text, *_ = hand_product(fmt="calo-cluster-product/3", label="simulated-unvalidated", grid={"nx": 6, "ny": 8})
        # negative control: the smallest grid that holds the product's channels (up to 5 * 8 + 7 = 47) runs
        out = self.unlabelled(self.path("g1.jsonl", text), "--noise-mev", "2")
        self.assertEqual(out["status_labels"], ["unvalidated"])

    def test_malformed_event_structure_is_refused_with_its_labels(self):
        # F-ECALPOS session 2: malformed but finite structures gave AttributeError, TypeError or ValueError tracebacks in
        # read_product, and a float or negative channel was accepted (truncated, or a cell outside the grid)
        text, *_ = hand_product(fmt="calo-cluster-product/3", label="simulated-unvalidated")
        lines = text.splitlines()
        header, event = json.loads(lines[0]), json.loads(lines[1])

        def with_event(change):
            ev = json.loads(json.dumps(event))
            change(ev)
            return "\n".join([lines[0], json.dumps(ev), lines[2]]) + "\n"

        def with_grid(grid):
            h = dict(header, grid=grid)
            return "\n".join([json.dumps(h)] + lines[1:]) + "\n"

        def member(value):
            return lambda ev: ev["objects"][0].__setitem__("members", [value] + ev["objects"][0]["members"][1:])

        def row_channel(value):
            return lambda ev: ev["cells"][0].__setitem__(0, value)

        def channel(value):                     # the same channel in the cell row and in the member that names it
            def change(ev):
                ev["cells"][0][0] = value
                member([value, 1.0])(ev)
            return change

        cases = {"grid list": with_grid([1, 2]), "grid string": with_grid("x"), "grid number": with_grid(7),
                 "grid missing": "\n".join([json.dumps({k: v for k, v in header.items() if k != "grid"})] + lines[1:]) + "\n",
                 "channel string": with_event(channel("abc")),
                 "channel null": with_event(channel(None)),
                 "channel list": with_event(channel([0])),
                 "channel float": with_event(channel(18.5)),
                 "channel bool": with_event(channel(True)),
                 "channel negative": with_event(channel(-1)),
                 "channel past the grid": with_event(channel(64)),
                 # session 3: valid cell rows, only the member's channel unhashable
                 "member channel list, rows valid": with_event(member([[18], 1.0])),
                 "member channel dict, rows valid": with_event(member([{"c": 18}, 1.0])),
                 "member fraction negative": with_event(member([18, -1.0])),
                 "member fraction above one": with_event(member([18, 2.0])),
                 "member fraction string": with_event(member([18, "1"])),
                 "event id false": with_event(lambda ev: ev.__setitem__("event", False)),
                 "event id float": with_event(lambda ev: ev.__setitem__("event", 0.0)),
                 "event id string": with_event(lambda ev: ev.__setitem__("event", "0")),
                 "member one value": with_event(member([18])), "member three values": with_event(member([18, 1.0, 2])),
                 "member scalar": with_event(member(0)),
                 "members not a list": with_event(lambda ev: ev["objects"][0].__setitem__("members", 5)),
                 "objects number": with_event(lambda ev: ev.__setitem__("objects", 7)),
                 "objects dict": with_event(lambda ev: ev.__setitem__("objects", {"a": ev["objects"][0]})),
                 "object number": with_event(lambda ev: ev["objects"].__setitem__(0, 7)),
                 "cells number": with_event(lambda ev: ev.__setitem__("cells", 7)),
                 "row channel list": with_event(row_channel([18])),
                 "row channel float": with_event(row_channel(0.5)),
                 "row channel negative": with_event(row_channel(-3)),
                 "row channel past the grid": with_event(row_channel(64))}
        for name, product in cases.items():
            with self.subTest(case=name):
                out = self.unlabelled(self.path("bad.jsonl", product), "--noise-mev", "2", code=2)
                self.assertEqual((out["status"], out["error_kind"], out["status_labels"]),
                                 ("rejected", "invalid-input", ["unvalidated"]))
                self.assertIn("product", out["error"])
        # negative controls: the same product runs; so does the last channel of the grid (nx ny - 1 = 63) as a member
        out = self.unlabelled(self.path("ok.jsonl", text), "--noise-mev", "2")
        self.assertEqual(len(out["clusters"]), 3)

        def last(ev):
            ev["cells"].append(row(63, 10.0, 0))
            ev["objects"][0]["members"].append([63, 1.0])
        out = self.unlabelled(self.path("last.jsonl", with_event(last)), "--noise-mev", "2")
        self.assertIn([63, 1.0], out["clusters"][0]["sharing_fractions"])
        out = self.unlabelled(self.path("frac.jsonl", with_event(member([18, 0.0]))), "--noise-mev", "2")   # fraction 0 runs
        self.assertIn([18, 0.0], out["clusters"][0]["sharing_fractions"])

    def test_duplicate_cell_rows_and_members_are_refused_with_their_labels(self):
        # G-RING-ECAL-MINOR: two cell rows for one channel (the last one was used) and one member channel listed twice in
        # an object (each copy was counted) were accepted silently; now strict-JSON exit-2 rejections carrying the
        # header's labels (synthetic-toy: synthetic, unvalidated)
        text, cells, objects, ny = hand_product(fmt="calo-cluster-product/3", label="synthetic-toy")
        lines = text.splitlines()
        event = json.loads(lines[1])

        def with_event(change):
            ev = json.loads(json.dumps(event))
            change(ev)
            return "\n".join([lines[0], json.dumps(ev), lines[2]]) + "\n"

        def strict(stdout):
            def bad(token):
                raise ValueError(f"non-strict JSON constant {token}")
            return json.loads(stdout, parse_constant=bad)

        cases = {
            "cell row twice, other energy": (lambda ev: ev["cells"].append(row(18, 999.0, 0)), "more than one cell row"),
            "cell row twice, same values": (lambda ev: ev["cells"].append(list(ev["cells"][0])), "more than one cell row"),
            "cell row twice, unused channel": (lambda ev: ev["cells"].extend([row(40, 5.0, 0), row(40, 5.0, 0)]),
                                               "more than one cell row"),
            "member twice, same fraction": (lambda ev: ev["objects"][0]["members"].append([19, 1.0]),
                                            "listed more than once"),
            "member twice, other fraction": (lambda ev: ev["objects"][1]["members"].insert(1, [45, 0.25]),
                                             "listed more than once"),
        }
        for name, (change, message) in cases.items():
            with self.subTest(case=name):
                res = subprocess.run([sys.executable, "-B", str(SCRIPT), "shapes", "--product",
                                      self.path("dup.jsonl", with_event(change)), "--seed-threshold", "4", "--w0", "4",
                                      "--log-norm", "cluster", "--cell-size-mm", str(CELL_MM), "--noise-mev", "2"],
                                     capture_output=True, text=True, timeout=300)
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr[-300:])
                self.assertNotIn("Traceback", res.stderr)
                out = strict(res.stdout)
                self.assertEqual((out["status"], out["error_kind"], out["status_labels"]),
                                 ("rejected", "invalid-input", ["synthetic", "unvalidated"]))
                self.assertIn(message, out["error"])
                self.assertIn("event 0", out["error"])
        # negative controls: the product without duplicates runs, and a channel shared by two objects (channel 46 in
        # objects 1 and 2, fraction 0.5 each) is not a duplicate: each object counts it once, at its own fraction
        out = self.unlabelled(self.path("nodup.jsonl", text), "--noise-mev", "2")
        self.assertEqual(out["status_labels"], ["synthetic", "unvalidated"])
        self.assertEqual(len(out["clusters"]), 3)
        for cl, (dep, _, _) in zip(out["clusters"], expected(cells, objects, ny)):
            self.assertAlmostEqual(cl["energy_deposited"], dep, places=12)
        self.assertIn([46, 0.5], out["clusters"][1]["sharing_fractions"])
        self.assertIn([46, 0.5], out["clusters"][2]["sharing_fractions"])

    @unittest.skipUnless(HAVE_NUMERIC, "the calo-cluster adapter needs NumPy and SciPy, not importable here")
    def test_adapter_product_3_label_is_carried(self):
        sys.path.insert(0, str(ASSETS))
        try:
            from calo_recipe import cell_input
            import numpy
        finally:
            sys.path.remove(str(ASSETS))
        import hashlib
        n, events = 6, 2
        raw = numpy.zeros((events, n, n))
        raw[0, 2, 2], raw[0, 2, 3], raw[0, 3, 2] = 300.0, 40.0, 30.0
        raw[1, 3, 3], raw[1, 3, 4], raw[1, 4, 3] = 250.0, 35.0, 20.0
        live, sat = numpy.ones(raw.shape, bool), numpy.zeros(raw.shape, bool)
        h = hashlib.sha256(b"t-ecalpos hand-made").hexdigest()
        provenance = {"producer": {"name": "hand-made", "source_sha256": h}, "configuration": [{"sha256": h}],
                      "run": {"seed": 1, "events": events}, "input": {"sha256": h, "entries": events},
                      "conversion": {"rule": "hand-made test readout"}}
        d = Path(self.scratch.name)
        (d / "cells.bin").write_bytes(cell_input.cells_bytes(raw, live, sat, raw_unit="MeV", label="simulated-unvalidated",
                                                             provenance=provenance))
        ped = cell_input.payload_bytes("pedestal", "subtract", 0.0, n * n, "MeV", "nominal", "hand-made test constant")
        gain = cell_input.payload_bytes("gain", "multiply", 1.0, n * n, "MeV/MeV", "nominal", "hand-made test constant",
                                        derived_against=[hashlib.sha256(ped).hexdigest()])
        (d / "ped.json").write_bytes(ped)
        (d / "gain.json").write_bytes(gain)
        product = d / "product3.jsonl"
        conf = str(ASSETS / "zdcsim-prototype-v2.configuration.json")
        res = subprocess.run([sys.executable, "-B", str(ASSETS / "calo_cluster.py"), "reconstruct", "--cells", str(d / "cells.bin"),
                              "--pedestal-payload", str(d / "ped.json"), "--gain-payload", str(d / "gain.json"),
                              "--product", str(product), "--product-id", "t-ecalpos-3", "--configuration", conf],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 0, res.stdout[-400:] + res.stderr[-400:])
        header = json.loads(product.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual((header["format"], header["label"]), ("calo-cluster-product/3", "simulated-unvalidated"))
        self.assertNotIn("status", header)                     # the adapter writes no status key: only its label
        out = self.unlabelled(str(product), "--noise-mev", "1")
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]), ("unvalidated", ["unvalidated"], False))
        self.assertEqual(out["input"]["format"], "calo-cluster-product/3")
        self.assertTrue(out["clusters"])
        out = self.unlabelled(str(product), "--noise-mev", "1", "--status", "observed", code=2)
        self.assertEqual((out["status"], out["status_label"], out["status_labels"]), ("rejected", "unvalidated", ["unvalidated"]))
        out = self.unlabelled(str(product), "--noise-mev", "1", "--configuration", conf, "--status", "preliminary")
        self.assertEqual(out["status_labels"], ["preliminary", "unvalidated"])

    @unittest.skipUnless(HAVE_NUMERIC, "the calo-cluster adapter needs NumPy and SciPy, not importable here")
    def test_adapter_product_round_trip(self):
        sys.path.insert(0, str(ASSETS))
        try:
            from calo_recipe import cell_input
            import numpy
        finally:
            sys.path.remove(str(ASSETS))
        n = 40

        def g(i, c, w=1.0):
            return 0.5 * (math.erf((i + 1 - c) / (w * math.sqrt(2))) - math.erf((i - c) / (w * math.sqrt(2))))
        raw = numpy.zeros((2, n, n))
        for ev, showers in enumerate(([(2000.0, 12.3, 20.1)], [(2000.0, 18.4, 20.2), (1500.0, 21.9, 20.6)])):
            for amp, cx, cy in showers:
                for ix in range(n):
                    for iy in range(n):
                        raw[ev, ix, iy] += amp * g(ix, cx) * g(iy, cy)
        live, sat = numpy.ones(raw.shape, bool), numpy.zeros(raw.shape, bool)
        d = Path(self.scratch.name)
        (d / "cells.bin").write_bytes(cell_input.cells_bytes(raw, live, sat))
        ped = cell_input.payload_bytes("pedestal", "subtract", 0.0, n * n, "adc", "nominal", "hand-made test constant")
        import hashlib
        gain = cell_input.payload_bytes("gain", "multiply", 1.0, n * n, "MeV/adc", "nominal", "hand-made test constant",
                                        derived_against=[hashlib.sha256(ped).hexdigest()])
        (d / "ped.json").write_bytes(ped)
        (d / "gain.json").write_bytes(gain)
        product = d / "product.jsonl"
        res = subprocess.run([sys.executable, "-B", str(ASSETS / "calo_cluster.py"), "reconstruct", "--cells", str(d / "cells.bin"),
                              "--pedestal-payload", str(d / "ped.json"), "--gain-payload", str(d / "gain.json"),
                              "--product", str(product), "--product-id", "t-ecalpos-1"], capture_output=True, text=True,
                             timeout=300)
        self.assertEqual(res.returncode, 0, res.stdout[-400:] + res.stderr[-400:])
        lines = [json.loads(x) for x in product.read_text(encoding="utf-8").splitlines()]
        header, events = lines[0], lines[1:-1]
        objects = [(ev, o) for ev in events for o in ev["objects"]]
        rc, out, err = self.shapes(str(product), "--cell-size-mm", str(CELL_MM), "--configuration",
                                   str(ASSETS / "t08-grid-1.configuration.json"))
        self.assertEqual(rc, 0, err)
        self.assertEqual(out["input"]["format"], header["format"])
        self.assertEqual(len(out["clusters"]), len(objects))
        for cl, (ev, o) in zip(out["clusters"], objects):
            e = {r[0]: r[5] for r in ev["cells"]}
            self.assertAlmostEqual(cl["energy_deposited"], sum(e[c] * f for c, f in o["members"]) / 1000.0, places=12)
            self.assertEqual(cl["product_kind"], o["kind"])
            self.assertEqual("split" in cl["statuses"], o["kind"] == "two-peak" or cl["local_maxima"] > 1)
        self.assertEqual([o["kind"] for _, o in objects], ["one-peak", "two-peak", "two-peak"])


if __name__ == "__main__":
    unittest.main()
