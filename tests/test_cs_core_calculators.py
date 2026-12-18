#!/usr/bin/env python3
"""Textbook-answer tests for the CS-fundamentals calculators (skills/als/domains/cs_core.py)."""
import json
import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "skills", "als", "scripts")
sys.path.insert(0, SCRIPTS_DIR)

from lesson_builder import (  # noqa: E402
    CALCULATOR_REGISTRY,
    calculate_bplus_tree,
    calculate_complexity_budget,
    calculate_cpu_schedule,
    calculate_effective_access_time,
    calculate_hash_table,
    calculate_link_efficiency,
    calculate_master_theorem,
    calculate_normal_form,
    calculate_page_replacement,
    calculate_subnet,
)

CONVOY = [{"pid": "P1", "arrival": 0, "burst": 24}, {"pid": "P2", "arrival": 0, "burst": 3}, {"pid": "P3", "arrival": 0, "burst": 3}]
SILBERSCHATZ_REFS = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]


class CpuSchedulingTests(unittest.TestCase):
    def test_fcfs_convoy_effect(self):
        self.assertEqual(calculate_cpu_schedule(CONVOY, "fcfs")["average_waiting"], 17.0)

    def test_round_robin_quantum_4(self):
        res = calculate_cpu_schedule(CONVOY, "rr", quantum=4)
        self.assertEqual(res["average_waiting"], 5.67)
        self.assertEqual([(g["pid"], g["start"], g["end"]) for g in res["gantt"]],
                         [("P1", 0, 4), ("P2", 4, 7), ("P3", 7, 10), ("P1", 10, 30)])

    def test_sjf_and_srtf(self):
        sjf = [{"pid": "P1", "burst": 6}, {"pid": "P2", "burst": 8}, {"pid": "P3", "burst": 7}, {"pid": "P4", "burst": 3}]
        self.assertEqual(calculate_cpu_schedule(sjf, "sjf")["average_waiting"], 7.0)
        srtf = [{"pid": "P1", "arrival": 0, "burst": 8}, {"pid": "P2", "arrival": 1, "burst": 4},
                {"pid": "P3", "arrival": 2, "burst": 9}, {"pid": "P4", "arrival": 3, "burst": 5}]
        self.assertEqual(calculate_cpu_schedule(srtf, "srtf")["average_waiting"], 6.5)

    def test_idle_gap_is_recorded(self):
        res = calculate_cpu_schedule([{"pid": "A", "arrival": 0, "burst": 2}, {"pid": "B", "arrival": 5, "burst": 1}], "fcfs")
        self.assertIn({"pid": "idle", "start": 2, "end": 5}, res["gantt"])
        self.assertLess(res["cpu_utilization_pct"], 100.0)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            calculate_cpu_schedule(CONVOY, "lottery")
        with self.assertRaises(ValueError):
            calculate_cpu_schedule([], "fcfs")


class MemoryTests(unittest.TestCase):
    def test_page_replacement_textbook_counts(self):
        self.assertEqual(calculate_page_replacement(SILBERSCHATZ_REFS, 3, "fifo")["page_faults"], 15)
        self.assertEqual(calculate_page_replacement(SILBERSCHATZ_REFS, 3, "lru")["page_faults"], 12)
        self.assertEqual(calculate_page_replacement(SILBERSCHATZ_REFS, 3, "opt")["page_faults"], 9)

    def test_beladys_anomaly(self):
        refs = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
        three = calculate_page_replacement(refs, 3, "fifo")["page_faults"]
        four = calculate_page_replacement(refs, 4, "fifo")["page_faults"]
        self.assertEqual((three, four), (9, 10))

    def test_effective_access_time(self):
        self.assertEqual(calculate_effective_access_time(100, 20, 0.8)["effective_access_ns"], 140.0)
        two_level = calculate_effective_access_time(100, 20, 0.8, page_table_levels=2)
        self.assertEqual(two_level["effective_access_ns"], 160.0)


class DatabaseTests(unittest.TestCase):
    def test_bplus_tree_height(self):
        res = calculate_bplus_tree(1_000_000)
        self.assertEqual(res["tree_height"], 3)
        self.assertEqual(res["point_lookup_ios"], 4)
        self.assertGreater(res["full_scan_ios"], res["point_lookup_ios"] * 1000)

    def test_normal_forms(self):
        self.assertEqual(calculate_normal_form(["A", "B", "C", "D"], ["A,B->C", "C->D"])["highest_normal_form"], "2NF")
        three_nf = calculate_normal_form(["A", "B", "C"], ["A,B->C", "C->B"])
        self.assertEqual(three_nf["highest_normal_form"], "3NF")
        self.assertEqual(three_nf["candidate_keys"], [["A", "B"], ["A", "C"]])
        self.assertEqual(calculate_normal_form(["S", "C", "N", "G"], ["S->N", "S,C->G"])["highest_normal_form"], "1NF")
        self.assertEqual(calculate_normal_form(["A", "B"], ["A->B"])["highest_normal_form"], "BCNF")

    def test_normal_form_rejects_unknown_attribute(self):
        with self.assertRaises(ValueError):
            calculate_normal_form(["A", "B"], ["A->Z"])


class NetworkTests(unittest.TestCase):
    def test_subnetting(self):
        res = calculate_subnet("192.168.10.0/24", 4)
        self.assertEqual(res["usable_hosts"], 254)
        self.assertEqual(res["subnet_count"], 4)
        self.assertEqual(res["subnets"][1]["network"], "192.168.10.64")
        self.assertEqual(res["subnets"][1]["usable_hosts"], 62)

    def test_stop_and_wait_vs_window(self):
        sw = calculate_link_efficiency(1, 1000, 10)
        self.assertAlmostEqual(sw["utilisation_pct"], 28.57, places=1)
        self.assertEqual(sw["window_for_full_utilisation"], 4)
        self.assertEqual(calculate_link_efficiency(1, 1000, 10, window_frames=4)["utilisation_pct"], 100.0)


class AlgorithmTests(unittest.TestCase):
    def test_master_theorem_cases(self):
        self.assertEqual(calculate_master_theorem(2, 2, 1)["result"], "Θ(n log n)")
        self.assertEqual(calculate_master_theorem(1, 2, 0)["result"], "Θ(log n)")
        self.assertEqual(calculate_master_theorem(8, 2, 2)["result"], "Θ(n^3)")
        self.assertEqual(calculate_master_theorem(2, 2, 2)["case"], 3)

    def test_complexity_budget(self):
        self.assertEqual(calculate_complexity_budget(100_000)["slowest_that_fits"], "O(n log n)")
        self.assertEqual(calculate_complexity_budget(20)["slowest_that_fits"], "O(2^n)")

    def test_hash_table_probes(self):
        res = calculate_hash_table(750, 1000, "linear-probing")
        self.assertEqual(res["expected_probes_hit"], 2.5)
        self.assertEqual(res["expected_probes_miss"], 8.5)
        self.assertTrue(res["should_resize"])


class CliTests(unittest.TestCase):
    def test_registry_and_cli(self):
        self.assertGreaterEqual(len(CALCULATOR_REGISTRY), 18)
        out = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "lesson_builder.py"), "--calc", "page_replacement",
             "--calc-args", json.dumps({"reference_string": SILBERSCHATZ_REFS, "frames": 3, "algorithm": "lru"})],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(out.stdout)["page_faults"], 12)

    def test_cli_reports_bad_args(self):
        res = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "lesson_builder.py"), "--calc", "subnet", "--calc-args", '{"cidr": "nope"}'],
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("error", json.loads(res.stderr))


if __name__ == "__main__":
    unittest.main(verbosity=2)
