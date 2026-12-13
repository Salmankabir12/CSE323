"""Real-process coverage for concurrent runner lifecycle and cancellation."""
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from workbench.runner import Runner


class ConcurrentRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.runner = Runner()
        self.addCleanup(self.runner.close)
        self.events = []

    def job(self, identity, source):
        return SimpleNamespace(id=identity, source=source,
                               output=self.root / f'out-{identity}', pid=None)

    def until(self, predicate, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.events.extend(self.runner.drain())
            if predicate():
                return
            time.sleep(.01)
        self.fail(f'Timed out; events: {self.events}')

    def exits(self):
        return [event for event in self.events if event['type'] == 'exit']

    def controlled_children(self, ignore_term=False, complete=False):
        script = self.root / 'controlled.py'
        script.write_text(
            'import json, signal\n'
            + ('signal.signal(signal.SIGTERM, signal.SIG_IGN)\n' if ignore_term else '')
            + 'print(json.dumps({"type": "ready"}), flush=True)\n'
            + ('print(json.dumps({"type": "complete"}), flush=True)\n' if complete else
               'while True: signal.pause()\n')
        )
        real_popen = subprocess.Popen
        children = []

        def launch(*args, **kwargs):
            args = ([sys.executable, '-u', str(script)], *args[1:])
            process = real_popen(*args, **kwargs)
            children.append(process)
            return process

        replacement = patch('workbench.runner.subprocess.Popen', side_effect=launch)
        replacement.start()
        self.addCleanup(replacement.stop)
        return children

    def test_real_image_batches_overlap_and_report_one_exit_each(self):
        source = self.root / 'images'
        source.mkdir()
        for index in range(16):
            Image.new('RGB', (1800, 1200), (index, 40, 80)).save(source / f'{index}.png')
        jobs = [self.job(identity, source) for identity in ('one', 'two', 'three')]
        for job in jobs:
            self.runner.start(job)
        self.assertEqual(self.runner.active_ids, {'one', 'two', 'three'})
        self.assertEqual(len({job.pid for job in jobs}), 3)
        self.until(lambda: len(self.exits()) == 3)
        self.runner.close()
        self.events.extend(self.runner.drain())
        self.assertEqual(len(self.exits()), 3)
        self.assertTrue(all(e['ok'] and not e['cancelled'] for e in self.exits()))
        self.assertFalse(self.runner.alive)
        for job in jobs:
            self.assertEqual(len(list(job.output.glob('*.png'))), 16)

    @unittest.skipUnless(hasattr(signal, 'pause'), 'Requires POSIX signals')
    def test_targeted_cancel_returns_promptly_and_leaves_other_child_running(self):
        children = self.controlled_children()
        first, second = self.job('one', self.root), self.job('two', self.root)
        self.runner.start(first)
        self.runner.start(second)
        self.until(lambda: sum(e['type'] == 'ready' for e in self.events) == 2)
        started = time.monotonic()
        self.assertTrue(self.runner.cancel(first.id))
        self.assertLess(time.monotonic() - started, .5)
        self.assertFalse(self.runner.cancel(first.id))
        self.until(lambda: len(self.exits()) == 1)
        self.assertEqual(self.exits()[0]['job'], first.id)
        self.assertTrue(self.exits()[0]['cancelled'])
        self.assertFalse(self.exits()[0]['ok'])
        self.assertEqual(self.runner.active_ids, {second.id})
        self.assertIsNone(children[1].poll())
        self.runner.close()
        self.events.extend(self.runner.drain())
        self.assertEqual(len(self.exits()), 2)
        self.assertTrue(all(child.poll() is not None for child in children))
        self.assertFalse(self.runner.alive)

    @unittest.skipUnless(hasattr(signal, 'pause'), 'Requires POSIX signals')
    def test_cancel_kills_child_ignoring_terminate_after_timeout(self):
        children = self.controlled_children(ignore_term=True)
        job = self.job('stubborn', self.root)
        self.runner.start(job)
        self.until(lambda: any(e['type'] == 'ready' for e in self.events))
        started = time.monotonic()
        self.assertTrue(self.runner.cancel(job.id))
        self.assertLess(time.monotonic() - started, .5)
        self.until(lambda: len(self.exits()) == 1)
        self.assertGreaterEqual(time.monotonic() - started, 1.8)
        self.runner.close()
        self.assertEqual(children[0].returncode, -signal.SIGKILL)
        self.assertTrue(self.exits()[0]['cancelled'])

    def test_already_exited_child_keeps_natural_success(self):
        children = self.controlled_children(complete=True)
        job = self.job('finished', self.root)
        # Hold finalization until cancellation examines a reaped child.
        with self.runner._lock:
            self.runner.start(job)
            children[0].wait(timeout=5)
            self.assertEqual(self.runner.active_ids, {job.id})
            self.assertFalse(self.runner.cancel(job.id))
        self.until(lambda: len(self.exits()) == 1)
        self.assertTrue(self.exits()[0]['ok'])
        self.assertFalse(self.exits()[0]['cancelled'])
        self.assertFalse(self.runner.cancel('missing'))

    def test_start_failure_does_not_reserve_job(self):
        job = self.job('retry', self.root)
        with patch('workbench.runner.subprocess.Popen', side_effect=OSError('cannot spawn')):
            with self.assertRaises(OSError):
                self.runner.start(job)
        self.assertEqual(self.runner.active_ids, set())
        self.controlled_children(complete=True)
        self.runner.start(job)
        self.until(lambda: len(self.exits()) == 1)
        self.assertTrue(self.exits()[0]['ok'])

    def test_reader_start_failure_reaps_spawned_child(self):
        children = self.controlled_children()
        with patch('workbench.runner.threading.Thread.start', side_effect=RuntimeError('no thread')):
            with self.assertRaises(RuntimeError):
                self.runner.start(self.job('no-reader', self.root))
        self.assertEqual(self.runner.active_ids, set())
        self.assertIsNotNone(children[0].poll())
        self.assertTrue(children[0].stdout.closed)

    @unittest.skipUnless(hasattr(signal, 'pause'), 'Requires POSIX signals')
    def test_close_joins_all_readers_and_stoppers_and_is_idempotent(self):
        children = self.controlled_children()
        for identity in range(3):
            self.runner.start(self.job(identity, self.root))
        self.until(lambda: sum(e['type'] == 'ready' for e in self.events) == 3)
        self.runner.close()
        self.runner.close()
        self.events.extend(self.runner.drain())
        self.assertEqual(len(self.exits()), 3)
        self.assertTrue(all(e['cancelled'] for e in self.exits()))
        self.assertTrue(all(child.poll() is not None for child in children))
        self.assertTrue(all(not child.reader.is_alive() and
                            (child.stopper is None or not child.stopper.is_alive())
                            for child in self.runner._children))
        with self.assertRaises(RuntimeError):
            self.runner.start(self.job('closed', self.root))


if __name__ == '__main__':
    unittest.main()
