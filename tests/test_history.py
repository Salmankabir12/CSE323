import csv
from pathlib import Path
import tempfile
import unittest
from appwatch.history import EventHistory


class HistoryTests(unittest.TestCase):
    def test_reload_and_csv_preserve_lifecycle_events(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'events.jsonl'
            history = EventHistory(path)
            history.record('Process launched', 'Demo', 1234)
            history.record('Crash detected', 'Exit 42', 1234)
            restored = EventHistory(path)
            self.assertEqual(len(restored.rows()), 2)
            exported = Path(folder) / 'events.csv'
            restored.export(exported)
            with exported.open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(rows[-1]['event'], 'Crash detected')

    def test_bad_json_is_skipped_without_overwriting_original(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'events.jsonl'
            path.write_text('malformed\n')
            history = EventHistory(path)
            self.assertTrue(history.warning)
            self.assertEqual(path.read_text(), 'malformed\n')

    def test_bad_encoding_does_not_prevent_startup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'events.jsonl'
            path.write_bytes(b'\xff\xfeinvalid')
            history = EventHistory(path)
            self.assertTrue(history.warning)
