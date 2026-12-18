#!/usr/bin/env python3
"""Tests for the MEHLISSA GUI server (no simulator run needed).
Run: python3 -m unittest discover -s mehlissa2.0/tests/gui"""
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
        self.assertEqual(cfgs["transport_bp3d_icrp_vu.cfg"]["model"], "bp3d_icrp_vu")
        self.assertEqual(cfgs["transport_bp3d_icrp_vu.cfg"]["visModel"], "bp3d")


if __name__ == "__main__":
    unittest.main()
