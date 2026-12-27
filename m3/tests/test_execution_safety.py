
import unittest

from src.hybrid_selector import plan_execution


class TestExecutionSafety(unittest.TestCase):

    def setUp(self):
        self.inventory = ["tests/test_a.py::test_a",
                          "tests/test_b.py::test_b"]
        self.candidates = ["tests/test_a.py::test_a"]

    def test_unsafe_full_suite_policy_dispatches_full_inventory(self):
        action, ids, _ = plan_execution(
            "full-suite",
            False,
            self.candidates,
            self.inventory,
            True,
            None,
        )

        self.assertEqual(action, "DISPATCH_FULL_SUITE")
        self.assertEqual(set(ids), set(self.inventory))

    def test_unsafe_refuse_policy_refuses(self):
        action, ids, _ = plan_execution(
            "refuse",
            False,
            self.candidates,
            self.inventory,
            True,
            None,
        )

        self.assertEqual(action, "REFUSE")
        self.assertEqual(ids, [])

    def test_unsafe_without_verified_inventory_refuses(self):
        action, ids, _ = plan_execution(
            "full-suite",
            False,
            self.candidates,
            self.inventory,
            False,
            None,
        )

        self.assertEqual(action, "REFUSE")
        self.assertEqual(ids, [])

    def test_safe_selection_dispatches_candidates_only(self):
        action, ids, _ = plan_execution(
            "full-suite",
            True,
            self.candidates,
            self.inventory,
            True,
            None,
        )

        self.assertEqual(action, "DISPATCH_SELECTION")
        self.assertEqual(ids, self.candidates)


if __name__ == "__main__":
    unittest.main()
