import tempfile
import unittest
from pathlib import Path
from workbench.core import Scheduler, QueueFullError


class FairSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.source = Path(self.directory.name) / 'source'
        self.source.mkdir()
        self.output = Path(self.directory.name) / 'output'
        self.now = 0
        self.scheduler = Scheduler(clock=lambda: self.now, worker_limit=2, queue_capacity=2, aging_interval=1)

    def add(self, name='batch', priority=0):
        return self.scheduler.enqueue(name, self.source, self.output, priority)

    def test_capacity_counts_waiting_only_and_cancel_releases_it(self):
        a, b = self.add(), self.add()
        with self.assertRaises(QueueFullError):
            self.add()
        self.scheduler.cancel(a.id)
        self.assertEqual(a.state, 'Cancelled')
        self.add()
        self.scheduler.dispatch()
        self.add()
        self.assertEqual(len(self.scheduler.pending()), 2)

    def test_fill_two_slots_then_reuse_a_finished_slot(self):
        first, second = self.add(), self.add()
        self.assertIs(self.scheduler.dispatch(), first)
        self.assertIs(self.scheduler.dispatch(), second)
        self.assertNotEqual(first.slot, second.slot)
        third = self.add()
        self.assertIsNone(self.scheduler.dispatch())
        self.scheduler.finish(first.id, True)
        self.assertIs(self.scheduler.dispatch(), third)
        self.assertEqual(third.slot, first.slot)

    def test_aging_overtakes_new_urgent_jobs_and_ties_are_stable(self):
        old = self.add('old', 0)
        self.now = 12
        urgent = self.add('urgent', 10)
        self.scheduler.set_policy('Priority')
        self.assertEqual(self.scheduler.pending(), [urgent, old])
        self.scheduler.set_policy('Priority + aging')
        self.assertEqual(self.scheduler.pending(), [old, urgent])
        self.assertEqual(self.scheduler.effective_priority(old), 12)
        self.assertIn('12', self.scheduler.explain(old))
        self.scheduler.dispatch()
        self.now = 30
        self.assertEqual(self.scheduler.effective_priority(old), 12)

    def test_queued_cancel_finishes_waiting_timeline_and_retry_is_separate(self):
        job = self.add()
        self.now = 3
        self.scheduler.cancel(job.id)
        self.assertEqual(job.finished, 3)
        self.assertEqual(job.waiting, 3)
        retry = self.scheduler.retry(job.id)
        self.assertNotEqual(job.output, retry.output)
        self.assertEqual(job.state, 'Cancelled')

    def test_cancelling_job_holds_slot_until_exit(self):
        self.scheduler.configure(worker_limit=1)
        job = self.add()
        self.scheduler.dispatch()
        self.scheduler.cancel(job.id)
        self.add()
        self.assertEqual(job.state, 'Cancelling')
        self.assertIsNone(self.scheduler.dispatch())
        self.scheduler.finish(job.id, False, cancelled=True)
        self.assertEqual(job.state, 'Cancelled')
        self.assertIsNotNone(self.scheduler.dispatch())

    def test_reducing_limit_does_not_interrupt_active_jobs(self):
        self.add()
        self.add()
        self.scheduler.dispatch()
        self.scheduler.dispatch()
        self.scheduler.configure(worker_limit=1)
        self.add()
        self.assertEqual(len(self.scheduler.active()), 2)
        self.assertIsNone(self.scheduler.dispatch())

    def test_configuration_and_base_priority_are_validated(self):
        for limit in (0, 3, 5):
            with self.assertRaises(ValueError):
                self.scheduler.configure(worker_limit=limit)
        with self.assertRaises(ValueError):
            self.add(priority=101)
        with self.assertRaises(ValueError):
            self.scheduler.configure(aging_interval=0)
        self.add()
        self.add()
        with self.assertRaises(ValueError):
            self.scheduler.configure(queue_capacity=1)
