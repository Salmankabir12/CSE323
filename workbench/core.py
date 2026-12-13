"""Scheduling state owned by the UI thread. Higher numbers have higher priority."""
from dataclasses import dataclass
from pathlib import Path
import time
import uuid


@dataclass
class Job:
    id: str
    name: str
    source: Path
    output: Path
    output_root: Path
    priority: int
    submitted: float
    state: str = 'Queued'
    started: float | None = None
    finished: float | None = None
    pid: int | None = None
    done: int = 0
    total: int = 0
    error: str = ''

    @property
    def waiting(self):
        return None if self.started is None else self.started - self.submitted

    @property
    def turnaround(self):
        return None if self.finished is None else self.finished - self.submitted


class Scheduler:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.origin = clock()
        self.jobs = []
        self.policy = 'FCFS'

    def set_policy(self, policy):
        if policy not in ('FCFS', 'Priority'):
            raise ValueError('Choose FCFS or Priority')
        self.policy = policy

    def enqueue(self, name, source, output_root, priority=0):
        source, output_root = Path(source).resolve(), Path(output_root).resolve()
        if not source.is_dir():
            raise ValueError('Source must be an existing folder')
        if output_root == source or source in output_root.parents:
            raise ValueError('Choose an output folder outside the source folder')
        if not name.strip():
            raise ValueError('Enter a job name')
        identity = uuid.uuid4().hex[:12]
        job = Job(identity, name.strip(), source, output_root / identity,
                  output_root, int(priority), self.clock())
        self.jobs.append(job)
        return job

    def pending(self):
        pending = [job for job in self.jobs if job.state == 'Queued']
        # Python's stable sort preserves submission order on equal priorities.
        return sorted(pending, key=lambda job: -job.priority) if self.policy == 'Priority' else pending

    def dispatch(self):
        if any(job.state == 'Running' for job in self.jobs):
            return None
        pending = self.pending()
        if not pending:
            return None
        job = pending[0]
        job.state, job.started = 'Running', self.clock()
        return job

    def finish(self, identity, ok, error=''):
        job = next(job for job in self.jobs if job.id == identity)
        if job.state != 'Running':
            raise ValueError('Only a running job can finish')
        job.finished = self.clock()
        job.state = 'Completed' if ok else 'Failed'
        job.error = error
        job.pid = None

    def retry(self, identity):
        job = next(job for job in self.jobs if job.id == identity)
        if job.state != 'Failed':
            raise ValueError('Select a failed job to retry')
        return self.enqueue(job.name + ' · retry', job.source, job.output_root, job.priority)
