"""Measured experiment records, grouped only by matching workload/configuration."""
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone

METRICS = ('urgent_wait', 'ordinary_wait', 'waiting', 'turnaround', 'throughput')
CSV_FIELDS = ('timestamp', 'scenario', 'policy', 'workers', 'aging_interval', 'fingerprint', *METRICS)


def fingerprint(folders):
    digest = hashlib.sha256()
    for index, folder in enumerate(folders):
        for path in sorted(Path(folder).iterdir()):
            if path.is_file():
                digest.update(f'{index}/{path.name}\0'.encode())
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def history_lock(path):
    """Serialize writers across app instances; the OS releases a crashed lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            if stream.seek(0, 2) == 0:
                stream.write(b'0')
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class History:
    def __init__(self, path):
        self.path = Path(path)
        self.records = []
        if self.path.exists():
            try:
                records = json.loads(self.path.read_text())
                if not isinstance(records, list):
                    raise ValueError('Expected a list of runs')
                for record in records:
                    if not isinstance(record, dict) or any(key not in record for key in CSV_FIELDS):
                        raise ValueError('Invalid experiment record')
                    if record['workers'] not in (1, 2, 4) or record['policy'] not in ('FCFS', 'Priority', 'Priority + aging'):
                        raise ValueError('Invalid run configuration')
                    for key in METRICS:
                        if record[key] is not None and (not isinstance(record[key], (int, float)) or not math.isfinite(record[key]) or record[key] < 0):
                            raise ValueError('Invalid measured result')
                self.records = records
            except (ValueError, TypeError) as error:
                raise ValueError(f'Cannot read experiment history at {self.path}: {error}') from error

    def add(self, jobs, policy, workers, aging_interval, scenario, digest):
        if not jobs or any(job.state != 'Completed' for job in jobs):
            raise ValueError('Only fully successful experiments can be recorded')
        urgent = [job.waiting for job in jobs if job.priority > 0]
        ordinary = [job.waiting for job in jobs if job.priority <= 0]
        elapsed = max(job.finished for job in jobs) - min(job.submitted for job in jobs)
        record = dict(timestamp=datetime.now(timezone.utc).isoformat(), scenario=scenario,
                      policy=policy, workers=workers, aging_interval=aging_interval,
                      fingerprint=digest, urgent_wait=statistics.mean(urgent) if urgent else None,
                      ordinary_wait=statistics.mean(ordinary) if ordinary else None,
                      waiting=statistics.mean(job.waiting for job in jobs),
                      turnaround=statistics.mean(job.turnaround for job in jobs),
                      throughput=len(jobs) / max(elapsed, .000001),
                      jobs=[{'name': j.name, 'priority': j.priority, 'wait': j.waiting,
                             'turnaround': j.turnaround, 'slot': j.slot,
                             'start': j.started - min(k.submitted for k in jobs),
                             'end': j.finished - min(k.submitted for k in jobs)} for j in jobs])
        with history_lock(self.path):
            # Reload under the writer lock so another instance's runs survive.
            records = [*History(self.path).records, record]
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', dir=self.path.parent, prefix='experiment-', suffix='.tmp', delete=False) as stream:
                    temporary = Path(stream.name)
                    json.dump(records, stream, indent=2, allow_nan=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                temporary.replace(self.path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            self.records = records
        return record

    def groups(self):
        groups = {}
        for record in self.records:
            interval = record['aging_interval'] if record['policy'] == 'Priority + aging' else 0
            key = (record['scenario'], record['fingerprint'], record['policy'], record['workers'], interval)
            groups.setdefault(key, []).append(record)
        result = []
        for (scenario, digest, policy, workers, interval), records in groups.items():
            row = dict(scenario=scenario, fingerprint=digest, policy=policy, workers=workers,
                       aging_interval=interval, runs=len(records))
            for metric in METRICS:
                values = [record[metric] for record in records if record[metric] is not None]
                row[metric] = statistics.mean(values) if values else None
                row[metric + '_sd'] = statistics.pstdev(values) if values else None
            result.append(row)
        return result

    def export(self, path):
        with Path(path).open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(self.records)
