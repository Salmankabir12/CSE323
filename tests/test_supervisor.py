import csv
from pathlib import Path
import tempfile
import time
import unittest
import psutil
from appwatch.supervisor import Supervisor


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.watch = Supervisor(Path(self.temp.name) / 'events.jsonl')
        self.addCleanup(self.watch.close)

    def wait(self, predicate, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            snapshot = self.watch.snapshot()
            if predicate(snapshot):
                return snapshot
            time.sleep(.04)
        self.fail(str(self.watch.snapshot()))

    def demo(self, **kwargs):
        self.watch.launch_demo(headless=True, **kwargs)
        return self.wait(lambda s: s['state'] == 'Running' and s['counter'] > 0)

    def test_real_pid_heartbeat_load_and_suspend_resume(self):
        first = self.demo()
        self.assertTrue(psutil.pid_exists(first['pid']))
        self.watch.request('load', enabled=True)
        self.wait(lambda s: s['load'] and s['cpu'] > 1)
        self.watch.request('suspend')
        self.wait(lambda s: s['state'] == 'Suspended')
        time.sleep(.3)
        frozen = self.watch.snapshot()['counter']
        time.sleep(.5)
        self.assertEqual(self.watch.snapshot()['counter'], frozen)
        self.watch.request('resume')
        self.wait(lambda s: s['state'] == 'Running' and s['counter'] > frozen)
        self.assertGreater(self.watch.snapshot()['memory_mb'], 0)

    def test_crash_restarts_with_new_pid_and_stop_does_not_restart(self):
        self.watch.request('policy', enabled=True, max_restarts=2, base_delay=.15)
        first = self.demo()
        self.watch.request('crash')
        new = self.wait(lambda s: s['state'] == 'Running' and s['pid'] != first['pid'] and s['counter'] > 0)
        self.assertEqual(new['restarts'], 1)
        self.watch.request('stop')
        self.wait(lambda s: s['state'] == 'Stopped')
        time.sleep(.4)
        self.assertIsNone(self.watch.snapshot()['pid'])
        self.assertEqual(self.watch.snapshot()['restarts'], 1)

    def test_crash_loop_reaches_limit(self):
        self.watch.request('policy', enabled=True, max_restarts=2, base_delay=.1)
        self.watch.launch_demo(headless=True, crash_after=.3)
        last = self.wait(lambda s: s['state'] == 'Limit reached')
        self.assertEqual(last['restarts'], 2)
        self.assertIsNone(last['pid'])
        launches = [r for r in self.watch.history.rows() if r['event'] == 'Process launched']
        self.assertEqual(len(launches), 3)

    def test_disable_recovery_cancels_pending_restart(self):
        self.watch.request('policy', enabled=True, max_restarts=3, base_delay=1)
        self.demo()
        self.watch.request('crash')
        self.wait(lambda s: s['state'] == 'Restart pending')
        self.watch.request('policy', enabled=False, max_restarts=3, base_delay=1)
        self.wait(lambda s: s['state'] == 'Stopped')
        time.sleep(1.1)
        self.assertIsNone(self.watch.snapshot()['pid'])

    def test_normal_script_exit_is_not_recovered_and_history_exports(self):
        script = Path(self.temp.name) / 'normal.py'
        script.write_text('print("normal output", flush=True)\n')
        self.watch.request('policy', enabled=True, max_restarts=3, base_delay=.1)
        self.watch.launch_script(script)
        self.wait(lambda s: s['state'] == 'Exited normally')
        self.assertEqual(self.watch.snapshot()['restarts'], 0)
        path = Path(self.temp.name) / 'export.csv'
        self.watch.history.export(path)
        with path.open() as stream:
            self.assertTrue(list(csv.DictReader(stream)))

    def test_close_resumes_and_reaps_suspended_child(self):
        first = self.demo()
        self.watch.request('suspend')
        self.wait(lambda s: s['state'] == 'Suspended')
        self.watch.close()
        self.assertFalse(psutil.pid_exists(first['pid']))
        self.assertFalse(self.watch.alive)

    def test_invalid_script_and_double_launch_do_not_replace_active_child(self):
        first = self.demo()
        self.watch.launch_demo(headless=True)
        time.sleep(.3)
        self.assertEqual(self.watch.snapshot()['pid'], first['pid'])
        self.watch.request('stop')
        self.wait(lambda s: s['state'] == 'Stopped')
        self.watch.launch_script(Path(self.temp.name) / 'missing.py')
        self.wait(lambda s: s['state'] == 'Launch failed')
