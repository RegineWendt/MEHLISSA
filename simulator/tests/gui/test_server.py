#!/usr/bin/env python3
"""Tests for the MEHLISSA GUI server (no simulator run needed).
Run: python3 -m unittest discover -s simulator/tests/gui"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "gui"))
import server  # noqa: E402


class OptionTests(unittest.TestCase):
    def test_all_options_parsed(self):
        """Every po::value in start-mehlissa.cc is found by the parser."""
        src = open(server.SOURCE).read()
        names = {o["name"] for o in server.parse_options()}
        self.assertEqual(len(names), src.count("po::value<"))
        for n in ["numOfParticles", "simulationDuration", "seed", "config",
                  "flowLog", "legacySkip", "transitTimeFile"]:
            self.assertIn(n, names)

    def test_defaults(self):
        o = {x["name"]: x for x in server.parse_options()}
        self.assertEqual(o["seed"]["default"], "5489")
        self.assertEqual(o["simFile"]["default"], "csvNano.csv")
        self.assertEqual(o["legacySkip"]["type"], "bool")

    def test_check_value(self):
        o = {x["name"]: x for x in server.parse_options()}
        self.assertEqual(server.check_value(o["legacySkip"], "true"), "1")
        self.assertEqual(server.check_value(o["numOfParticles"], " 20 "), "20")
        self.assertRaises(ValueError, server.check_value, o["numOfParticles"], "2.5")
        self.assertRaises(ValueError, server.check_value, o["seed"], "-1")
        self.assertRaises(ValueError, server.check_value, o["kind2TransitTime"], "x")

    def test_configs(self):
        cfgs = {c["file"]: c for c in server.list_configs()}
        self.assertEqual(cfgs["transport_old95.cfg"]["visModel"], "old95")
        self.assertEqual(cfgs["variants/transport_bp3d_icrp_vu.cfg"]["model"], "bp3d_icrp_vu")
        self.assertEqual(cfgs["variants/transport_bp3d_icrp_vu.cfg"]["visModel"], "bp3d")
        # main configs first, then the variants
        self.assertFalse(list(cfgs)[0].startswith("variants/"))

    def test_config_path(self):
        self.assertTrue(server.config_path("variants/transport_old95_icrpT.cfg")
                        .endswith("variants/transport_old95_icrpT.cfg"))
        for bad in ("../x.cfg", "/etc/passwd", "variants/../../x.cfg", ""):
            with self.assertRaises(ValueError):
                server.config_path(bad)

class InjectionSiteTests(unittest.TestCase):
    def table(self, cfg):
        values, _ = server.read_cfg(os.path.join(server.CONFIGS, cfg))
        return server.vessel_table(values)

    def test_old95(self):
        t = self.table("transport_old95.cfg")
        self.assertEqual(len(t["vessels"]), 95)
        sites = {s["key"]: s for s in t["sites"]}
        self.assertEqual(sites["aorta"]["id"], 1)
        self.assertEqual(sites["arm_left"]["name"], "V basilica cephalica (s)")

    def test_bp3d(self):
        t = self.table("variants/transport_bp3d_icrp_vu.cfg")
        values, _ = server.read_cfg(os.path.join(
            server.CONFIGS, "variants/transport_bp3d_icrp_vu.cfg"))
        sites = {s["key"]: s for s in t["sites"]}
        # all strategic sites are found in the BP3D model
        self.assertEqual(len(sites), 11)
        # the aorta site is the injection vessel of the generated configs
        self.assertEqual(str(sites["aorta"]["id"]), values["injectionVessel"])
        kinds = {v[0]: v[2] for v in t["vessels"]}
        self.assertEqual(kinds[sites["arm_left"]["id"]], 1)
        self.assertEqual(sites["arm_left"]["name"], "left median cubital vein")
        # venous sites start at the peripheral end: nothing of the same
        # vein flows into the chosen segment
        net = server.read_network(os.path.normpath(os.path.join(
            server.WORKDIR, values["networkFile"])))
        for key in ["femoral_vein_left", "jugular_right"]:
            vid = sites[key]["id"]
            name = sites[key]["name"]
            names = {v[0]: v[1] for v in t["vessels"]}
            preds = [w for w, (k, a, b) in net.items()
                     if b == net[vid][1] and names.get(w) == name]
            self.assertEqual(preds, [], key)


if __name__ == "__main__":
    unittest.main()
