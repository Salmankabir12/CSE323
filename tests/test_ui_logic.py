"""Controller regressions that do not need an open desktop window."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from workbench.core import Scheduler
from workbench.ui import App


class CancellationControllerTests(unittest.TestCase):
    def test_completed_job_and_rejected_cancel_do_not_abort_experiment(self):
        with tempfile.TemporaryDirectory() as directory:
            app = App.__new__(App)
            app.scheduler = Scheduler()
            app.runner = SimpleNamespace(cancel=lambda identity: False)
            root = Path(directory)
            job = app.scheduler.enqueue('batch', root, root.parent / 'out')
            app.scheduler.dispatch()
            app.demo_active = {'jobs': [job], 'aborted': False}
            app.experiment_queue = ['Priority']
            app._cancel_job(job)
            self.assertFalse(app.demo_active['aborted'])
            self.assertEqual(app.experiment_queue, ['Priority'])
            app.scheduler.finish(job.id, True)
            app._cancel_job(job)
            self.assertFalse(app.demo_active['aborted'])
            self.assertEqual(app.experiment_queue, ['Priority'])
