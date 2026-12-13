import csv
import tempfile
import unittest
from pathlib import Path
from workbench.core import Scheduler
from workbench.experiments import History, fingerprint


class HistoryTests(unittest.TestCase):
    def test_roundtrip_grouping_variability_and_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            (source / 'input.txt').write_text('same workload')
            digest = fingerprint([source])
            history = History(root / 'history.json')
            for duration in (2, 4):
                now = [0]
                scheduler = Scheduler(clock=lambda: now[0])
                scheduler.enqueue('urgent', source, root / 'out', 10)
                scheduler.dispatch()
                now[0] = duration
                scheduler.finish(scheduler.jobs[0].id, True)
                history.add(scheduler.jobs, 'FCFS', 1, 5, 'Urgent arrival', digest)
            records = History(root / 'history.json')
            self.assertEqual(len(records.records), 2)
            group = records.groups()[0]
            self.assertEqual(group['runs'], 2)
            self.assertEqual(group['turnaround'], 3)
            self.assertEqual(group['turnaround_sd'], 1)
            self.assertAlmostEqual(group['throughput'], .375)
            # Different workers must never mix with the one-worker baseline.
            records.add(scheduler.jobs, 'FCFS', 2, 5, 'Urgent arrival', digest)
            self.assertEqual(len(records.groups()), 2)
            exported = root / 'results.csv'
            records.export(exported)
            with exported.open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 3)
            (source / 'input.txt').write_text('changed workload')
            self.assertNotEqual(digest, fingerprint([source]))

    def test_two_open_histories_preserve_both_writers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = History(root / 'history.json')
            second = History(root / 'history.json')
            scheduler = Scheduler()
            scheduler.enqueue('batch', root, root.parent / 'out')
            scheduler.dispatch()
            scheduler.finish(scheduler.jobs[0].id, True)
            first.add(scheduler.jobs, 'FCFS', 1, 5, 'Concurrency', 'same')
            second.add(scheduler.jobs, 'FCFS', 1, 5, 'Concurrency', 'same')
            self.assertEqual(len(History(root / 'history.json').records), 2)

    def test_failed_runs_do_not_enter_aggregates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scheduler = Scheduler()
            scheduler.enqueue('bad', root, root.parent / 'outputs')
            scheduler.dispatch()
            scheduler.finish(scheduler.jobs[0].id, False, 'bad image')
            history = History(root / 'history.json')
            with self.assertRaises(ValueError):
                history.add(scheduler.jobs, 'Priority', 1, 5, 'Urgent arrival', 'hash')
            self.assertEqual(history.groups(), [])

    def test_corrupt_history_is_reported_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.json'
            path.write_text('corrupt')
            with self.assertRaises(ValueError):
                History(path)
            self.assertEqual(path.read_text(), 'corrupt')
