import tempfile
import unittest
from pathlib import Path

from demo import Journal, SimBroker, Snapshot, reconcile, scenario


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.j = Journal()
        self.addCleanup(self.j.close)
        self.j.add("A", "DEMO_A", 1, "SESSION", 10)
        self.j.add("B", "DEMO_B", 2, "SESSION", 5)
        self.b = SimBroker()

    def approve(self):
        self.j.decide("SESSION", "A", True)
        return self.j.prepare("A", "SESSION", session_ready=True, risk_allowed=True, broker_clean=True)

    def test_ranked_queue_and_stale_callback(self):
        self.assertEqual(self.j.next_candidate("SESSION")["candidate"], "A")
        with self.assertRaises(ValueError):
            self.j.decide("SESSION", "B", True)
        self.j.decide("SESSION", "A", True)
        with self.assertRaises(ValueError):
            self.j.decide("SESSION", "A", False)
        self.assertEqual(self.j.next_candidate("SESSION")["candidate"], "B")

    def test_expired_and_rejected_cannot_prepare(self):
        self.j.decide("SESSION", "A", False)
        self.assertEqual(self.j.expire("SESSION"), 1)
        for candidate in ("A", "B"):
            with self.assertRaises(ValueError):
                self.j.prepare(candidate, "SESSION", session_ready=True, risk_allowed=True, broker_clean=True)

    def test_session_risk_and_recovery_gate(self):
        self.j.decide("SESSION", "A", True)
        for gates in [(False, True, True), (True, False, True), (True, True, False)]:
            with self.assertRaises(ValueError):
                self.j.prepare("A", "SESSION", session_ready=gates[0], risk_allowed=gates[1], broker_clean=gates[2])
        with self.assertRaises(ValueError):
            self.j.prepare("A", "WRONG", session_ready=True, risk_allowed=True, broker_clean=True)
        self.assertEqual(self.j.intents(), [])

    def test_stable_intent_and_duplicate_submit(self):
        key = self.approve()
        self.assertEqual(key, self.j.prepare("A", "SESSION", session_ready=True, risk_allowed=True, broker_clean=True))
        self.b.submit(key, "DEMO_A", 10)
        self.b.submit(key, "DEMO_A", 10)
        self.assertEqual(len(self.b.orders), 1)
        with self.assertRaises(ValueError):
            self.b.submit(key, "DEMO_A", 11)

    def test_missing_broker_order_not_automatically_retried(self):
        self.approve()
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "REVIEW")

    def test_working_order_waits(self):
        key = self.approve()
        self.b.submit(key, "DEMO_A", 10)
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "WAIT")

    def test_actual_fill_needs_protection_then_reconciles(self):
        key = self.approve()
        self.b.submit(key, "DEMO_A", 10)
        self.b.fill(key, 10)
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "PROTECT")
        self.b.protect("DEMO_A", 10)
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "RECONCILED")

    def test_partial_fill_protects_actual_exposure(self):
        key = self.approve()
        self.b.submit(key, "DEMO_A", 10)
        self.b.fill(key, 4)
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "PROTECT")
        with self.assertRaises(ValueError):
            self.b.protect("DEMO_A", 10)
        self.b.protect("DEMO_A", 4)
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "WAIT")

    def test_unknown_broker_order_blocks(self):
        self.approve()
        self.b.submit("unknown", "UNKNOWN", 2)
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "BLOCK")

    def test_unknown_position_blocks(self):
        self.approve()
        self.b.positions["UNKNOWN"] = 1
        self.assertEqual(reconcile(self.j, self.b.snapshot())[0].action, "BLOCK")

    def test_mismatched_position_or_stop_blocks(self):
        key = self.approve()
        for snap in (
            Snapshot({"DEMO_A": 9}, {key: ("DEMO_A", "FILLED", 10)}, {}),
            Snapshot({"DEMO_A": 10}, {key: ("DEMO_A", "FILLED", 10)}, {"DEMO_A": 4}),
            Snapshot({}, {key: ("DEMO_A", "FILLED", 0)}, {}),
        ):
            self.assertEqual(reconcile(self.j, snap)[0].action, "BLOCK")

    def test_file_backed_restart_and_scenario(self):
        with tempfile.TemporaryDirectory() as d:
            db = str(Path(d) / "journal.db")
            events = scenario(db)
            self.assertEqual([e["stage"] for e in events],
                             ["approval", "preopen", "submission", "restart_audit", "after_protection", "unknown_exposure"])
            self.assertEqual(events[-1]["findings"][0]["action"], "BLOCK")
            reopened = Journal(db)
            try:
                self.assertEqual(len(reopened.intents()), 1)
            finally:
                reopened.close()


if __name__ == "__main__":
    unittest.main()
