import unittest
from types import SimpleNamespace
from unittest.mock import patch
from appwatch.ui import AppWatch


class Variable:
    def __init__(self, value):
        self.value = value
    def get(self):
        return self.value
    def set(self, value):
        self.value = value


class PolicyControllerTests(unittest.TestCase):
    def make_app(self):
        app = AppWatch.__new__(AppWatch)
        app.recovery = Variable(False)
        app.limit = Variable('')
        app.delay = Variable('invalid')
        app.supervisor = SimpleNamespace(snapshot=lambda: {'policy': {'enabled': True, 'max_restarts': 3, 'base_delay': 1}})
        app.requests = []
        app.send = lambda action, **kwargs: app.requests.append((action, kwargs))
        app.root = None
        return app

    def test_disable_uses_applied_policy_even_with_invalid_draft_fields(self):
        app = self.make_app()
        app.toggle_recovery()
        self.assertEqual(app.requests, [('policy', {'enabled': False, 'max_restarts': 3, 'base_delay': 1})])

    def test_invalid_apply_restores_checkbox_to_applied_state(self):
        app = self.make_app()
        with patch('appwatch.ui.messagebox.showerror'):
            app.apply_policy()
        self.assertTrue(app.recovery.get())
        self.assertFalse(app.requests)
