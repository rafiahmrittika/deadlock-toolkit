"""Unit tests. Run:  python -m unittest -v"""
import os
import random
import unittest

import experiments
from core import (GREEDY_STRATEGIES, check_safety, detect, find_cycle, load_system,
                  random_system, recover_bruteforce, recover_greedy, recover_optimal,
                  request_resources, resource_order_advice, wait_for_edges)

EX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")


def ex(name):
    return load_system(os.path.join(EX, name + ".json"))


class Detection(unittest.TestCase):
    def test_classic_deadlock(self):
        s = ex("classic_deadlock")
        self.assertEqual(detect(s).deadlocked, [0, 1])

    def test_dining_philosophers_all_deadlocked(self):
        s = ex("dining_philosophers")
        self.assertEqual(len(detect(s).deadlocked), 5)

    def test_multi_instance(self):
        s = ex("multi_instance_deadlock")
        self.assertEqual([s.processes[i] for i in detect(s).deadlocked],
                         ["P1", "P2", "P3", "P4"])

    def test_no_deadlock_in_safe_state(self):
        self.assertFalse(detect(ex("banker_safe_state")).has_deadlock)

    def test_cycle_found(self):
        s = ex("dining_philosophers")
        d = detect(s).deadlocked
        self.assertEqual(len(find_cycle(d, wait_for_edges(s, d))), 5)


class Banker(unittest.TestCase):
    def test_textbook_safe_sequence(self):
        s = ex("banker_safe_state")
        safe, seq = check_safety(s)
        self.assertTrue(safe)
        self.assertEqual([s.processes[i] for i in seq], ["P1", "P3", "P4", "P0", "P2"])

    def test_request_granted(self):
        s = ex("banker_safe_state")
        self.assertTrue(request_resources(s, 1, [1, 0, 2])[0])

    def test_request_denied_unsafe(self):
        s = ex("banker_safe_state")
        ok, msg, _ = request_resources(s, 4, [3, 3, 0])
        self.assertFalse(ok)
        self.assertIn("UNSAFE", msg)

    def test_request_exceeds_max(self):
        s = ex("banker_safe_state")
        self.assertFalse(request_resources(s, 0, [9, 0, 0])[0])


class Recovery(unittest.TestCase):
    def test_optimal_beats_greedy_on_trap(self):
        s = ex("greedy_trap")
        self.assertEqual(recover_optimal(s).cost, 5.0)
        for g in GREEDY_STRATEGIES:
            self.assertEqual(recover_greedy(s, g).cost, 6.0)

    def test_all_plans_resolve(self):
        for name in ["classic_deadlock", "dining_philosophers",
                     "multi_instance_deadlock", "greedy_trap"]:
            s = ex(name)
            for g in GREEDY_STRATEGIES:
                self.assertTrue(recover_greedy(s, g).resolved, (name, g))
            self.assertTrue(recover_optimal(s).resolved, name)

    def test_optimal_equals_bruteforce_random(self):
        checked = 0
        for seed in range(400):
            st = experiments.simulate(6, 4, "none", seed)["state"]
            if st is None:
                continue
            o, b = recover_optimal(st), recover_bruteforce(st)
            self.assertAlmostEqual(o.cost, b.cost)
            self.assertLessEqual(o.cost, min(recover_greedy(st, g).cost
                                             for g in GREEDY_STRATEGIES) + 1e-9)
            checked += 1
        self.assertGreater(checked, 50)


class Policies(unittest.TestCase):
    def test_banker_and_ordering_never_deadlock(self):
        for pol in ("banker", "ordering"):
            for n in (3, 6, 9):
                for seed in range(120):
                    self.assertFalse(experiments.simulate(n, 3, pol, seed)["deadlock"],
                                     (pol, n, seed))

    def test_uncontrolled_does_deadlock(self):
        self.assertTrue(any(experiments.simulate(6, 3, "none", s)["deadlock"]
                            for s in range(50)))


class Prevention(unittest.TestCase):
    def test_ordering_impossible_for_classic(self):
        self.assertFalse(resource_order_advice(ex("classic_deadlock"))["possible"])

    def test_ordering_possible_when_consistent(self):
        s = random_system(4, 3, seed=3)
        s.request = [[0] * s.m for _ in range(s.n)]
        s.maximum = [row[:] for row in s.allocation]
        self.assertTrue(resource_order_advice(s)["possible"])


if __name__ == "__main__":
    unittest.main()
