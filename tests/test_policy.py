import unittest
from appwatch.policy import RecoveryPolicy, RecoveryBudget


class PolicyTests(unittest.TestCase):
    def test_crashes_back_off_and_stop_at_limit(self):
        policy = RecoveryPolicy(True, 3, .2)
        budget = RecoveryBudget()
        for delay in (.2, .4, .8):
            decision = budget.decide(policy, 42)
            self.assertEqual(decision.action, 'restart')
            self.assertAlmostEqual(decision.delay, delay)
            budget.used += 1
        self.assertEqual(budget.decide(policy, 42).action, 'limit')

    def test_stop_normal_exit_and_disabled_recovery_do_not_restart(self):
        budget = RecoveryBudget()
        self.assertEqual(budget.decide(RecoveryPolicy(True), 0).action, 'normal')
        self.assertEqual(budget.decide(RecoveryPolicy(True), -15, True).action, 'stopped')
        self.assertEqual(budget.decide(RecoveryPolicy(False), 42).action, 'disabled')
        self.assertEqual(budget.used, 0)

    def test_invalid_settings_are_rejected(self):
        for kwargs in ({'max_restarts': -1}, {'max_restarts': 11}, {'base_delay': 0}, {'base_delay': float('nan')}):
            with self.assertRaises(ValueError):
                RecoveryPolicy(**kwargs)
