import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image
from workbench.core import Scheduler
from workbench.runner import Runner


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.scheduler = Scheduler(clock=lambda: self.now)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / 'in'
        self.source.mkdir()
        self.output = Path(self.temp.name) / 'out'

    def add(self, name, priority=0):
        return self.scheduler.enqueue(name, self.source, self.output, priority)

    def test_fcfs_and_priority_ties(self):
        a, b, c = self.add('a'), self.add('b', 5), self.add('c', 5)
        self.assertEqual(self.scheduler.pending(), [a, b, c])
        self.scheduler.set_policy('Priority')
        self.assertEqual(self.scheduler.pending(), [b, c, a])
        with self.assertRaises(ValueError):
            self.scheduler.set_policy('unknown')

    def test_urgent_arrival_preserves_running_job_and_metrics(self):
        first = self.add('first')
        self.now = 2
        self.assertIs(self.scheduler.dispatch(), first)
        self.now = 3
        ordinary = self.add('ordinary')
        urgent = self.add('urgent', 10)
        self.scheduler.set_policy('Priority')
        self.assertIsNone(self.scheduler.dispatch())
        self.now = 8
        self.scheduler.finish(first.id, True)
        self.assertEqual(first.waiting, 2)
        self.assertEqual(first.turnaround, 8)
        self.assertIs(self.scheduler.dispatch(), urgent)
        self.assertEqual(urgent.waiting, 5)
        self.assertEqual(self.scheduler.pending(), [ordinary])

    def test_retry_preserves_failed_attempt(self):
        job = self.add('broken')
        self.scheduler.dispatch()
        self.scheduler.finish(job.id, False, 'invalid image')
        retry = self.scheduler.retry(job.id)
        self.assertEqual(job.state, 'Failed')
        self.assertEqual(retry.state, 'Queued')
        self.assertNotEqual(job.output, retry.output)
        self.assertEqual(job.error, 'invalid image')
        with self.assertRaises(ValueError):
            self.scheduler.retry(retry.id)

    def test_reject_output_inside_source(self):
        with self.assertRaises(ValueError):
            self.scheduler.enqueue('bad', self.source, self.source / 'out', 0)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / 'in'
        self.source.mkdir()
        self.output = Path(self.temp.name) / 'out'

    def worker(self):
        return subprocess.run([sys.executable, '-m', 'workbench.worker', str(self.source), str(self.output)], capture_output=True, text=True)

    def test_real_thumbnails_and_source_preservation(self):
        Image.new('RGB', (900, 600), 'blue').save(self.source / 'photo.jpg')
        before = (self.source / 'photo.jpg').read_bytes()
        result = self.worker()
        self.assertEqual(result.returncode, 0, result.stderr)
        with Image.open(self.output / 'photo.jpg.png') as thumb:
            self.assertEqual(thumb.size, (320, 213))
        self.assertEqual(before, (self.source / 'photo.jpg').read_bytes())
        events = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(events[-1]['type'], 'complete')
        self.assertEqual(events[-1]['total'], 1)

    def test_corrupt_and_empty_batches_fail(self):
        self.assertNotEqual(self.worker().returncode, 0)
        (self.source / 'corrupt.jpg').write_bytes(b'not an image')
        result = self.worker()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('error', result.stdout)

    def test_runner_reports_exit_and_reaps_child(self):
        Image.new('RGB', (32, 32)).save(self.source / 'ok.png')
        scheduler = Scheduler()
        job = scheduler.enqueue('one', self.source, self.output, 0)
        runner = Runner()
        runner.start(scheduler.dispatch())
        deadline = time.monotonic() + 10
        events = []
        while time.monotonic() < deadline:
            events.extend(runner.drain())
            if any(e['type'] == 'exit' for e in events):
                break
            time.sleep(.02)
        runner.close()
        self.assertTrue(any(e['type'] == 'exit' and e['ok'] for e in events), events)
        self.assertFalse(runner.alive)

    def test_close_stops_child(self):
        # A sufficiently large real batch keeps the reader occupied until close.
        for i in range(8):
            Image.new('RGB', (1800, 1200)).save(self.source / f'{i}.png')
        scheduler = Scheduler()
        scheduler.enqueue('stop', self.source, self.output, 0)
        runner = Runner()
        runner.start(scheduler.dispatch())
        runner.close()
        self.assertFalse(runner.alive)


if __name__ == '__main__':
    unittest.main()
