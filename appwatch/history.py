"""Local lifecycle history. Resource samples are transient rather than disk logs."""
from collections import deque
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import threading


class EventHistory:
    def __init__(self, path):
        self.path = Path(path)
        self._rows = deque(maxlen=2000)
        self._lock = threading.Lock()
        self.warning = ''
        try:
            if self.path.exists():
                with self.path.open() as stream:
                    for line in stream:
                        try:
                            row = json.loads(line)
                            if isinstance(row, dict) and all(isinstance(row.get(key), str) for key in ('time', 'event', 'detail')):
                                self._rows.append(row)
                        except ValueError:
                            self.warning = 'Some malformed log entries were skipped.'
        except (OSError, UnicodeError) as error:
            self.warning = str(error)

    def record(self, event, detail='', pid=None):
        row = {'time': datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'),
               'event': event, 'pid': pid, 'detail': str(detail)}
        with self._lock:
            self._rows.append(row)
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open('a') as stream:
                    stream.write(json.dumps(row) + '\n')
            except OSError as error:
                self.warning = 'History is kept in memory. Cannot save log: ' + str(error)
        return row

    def rows(self):
        with self._lock:
            return list(self._rows)

    def export(self, path):
        with Path(path).open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=['time', 'event', 'pid', 'detail'], extrasaction='ignore')
            writer.writeheader()
            writer.writerows(self.rows())
