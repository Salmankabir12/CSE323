"""Main-thread scheduling with bounded admission and nonpreemptive execution."""
from dataclasses import dataclass
from pathlib import Path
import math
import time
import uuid

POLICIES = ('FCFS', 'Priority', 'Priority + aging')


class QueueFullError(ValueError):
    """Pending capacity is exhausted. The caller can retry after a slot opens."""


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
    slot: int | None = None
    dispatch_priority: int | None = None
    decision: str = ''

    @property
    def waiting(self):
        until = self.started if self.started is not None else self.finished
        return None if until is None else until - self.submitted

    @property
    def turnaround(self):
        return None if self.finished is None else self.finished - self.submitted


class Scheduler:
    def __init__(self, clock=time.monotonic, worker_limit=1, queue_capacity=12, aging_interval=5):
        self.clock = clock
        self.origin = clock()
        self.jobs = []
        self.policy = 'FCFS'
        self.configure(worker_limit, queue_capacity, aging_interval)

    def configure(self, worker_limit=None, queue_capacity=None, aging_interval=None):
        if worker_limit is not None and worker_limit not in (1, 2, 4):
            raise ValueError('Worker limit must be 1, 2, or 4')
        if queue_capacity is not None and (not isinstance(queue_capacity, int) or queue_capacity < max(1, len(self.pending()))):
            raise ValueError('Queue capacity must be positive and fit the existing waiting jobs')
        if aging_interval is not None and (not math.isfinite(aging_interval) or aging_interval <= 0):
            raise ValueError('Aging interval must be a positive finite number of seconds')
        if worker_limit is not None:
            self.worker_limit = worker_limit
        if queue_capacity is not None:
            self.queue_capacity = queue_capacity
        if aging_interval is not None:
            self.aging_interval = aging_interval

    def set_policy(self, policy):
        if policy not in POLICIES:
            raise ValueError('Choose FCFS, Priority, or Priority + aging')
        self.policy = policy

    def enqueue(self, name, source, output_root, priority=0):
        if len(self.pending()) >= self.queue_capacity:
            raise QueueFullError(f'Queue full ({self.queue_capacity} waiting). Start workers or cancel a queued job, then submit again.')
        source, output_root = Path(source).resolve(), Path(output_root).resolve()
        if not source.is_dir():
            raise ValueError('Source must be an existing folder')
        if output_root == source or source in output_root.parents:
            raise ValueError('Choose an output folder outside the source folder')
        if not name.strip():
            raise ValueError('Enter a job name')
        priority = int(priority)
        if not -100 <= priority <= 100:
            raise ValueError('Base priority must be between -100 and 100')
        identity = uuid.uuid4().hex[:12]
        job = Job(identity, name.strip(), source, output_root / identity,
                  output_root, priority, self.clock())
        self.jobs.append(job)
        return job

    def effective_priority(self, job, now=None):
        if job.dispatch_priority is not None:
            return job.dispatch_priority
        if self.policy != 'Priority + aging':
            return job.priority
        until = job.finished if job.finished is not None else self.clock() if now is None else now
        return job.priority + int(max(0, until - job.submitted) / self.aging_interval)

    def pending(self):
        pending = [job for job in self.jobs if job.state == 'Queued']
        if self.policy == 'FCFS':
            return pending
        now = self.clock()
        return sorted(pending, key=lambda job: -self.effective_priority(job, now))

    def active(self):
        return [job for job in self.jobs if job.state in ('Running', 'Cancelling')]

    def explain(self, job):
        if self.policy == 'FCFS':
            return 'earliest submission'
        if self.policy == 'Priority':
            return f'priority {job.priority}; equal priorities use submission order'
        return f'effective priority {self.effective_priority(job)} = base {job.priority} + waiting bonus; older submissions win ties'

    def dispatch(self):
        active, pending = self.active(), self.pending()
        if len(active) >= self.worker_limit or not pending:
            return None
        job = pending[0]
        job.decision = self.explain(job)
        job.dispatch_priority = self.effective_priority(job)
        job.slot = next(slot for slot in range(1, self.worker_limit + 1) if slot not in {j.slot for j in active})
        job.state, job.started = 'Running', self.clock()
        return job

    def finish(self, identity, ok, error='', cancelled=False):
        job = self.get(identity)
        if job.state not in ('Running', 'Cancelling'):
            raise ValueError('Only an active job can finish')
        job.finished = self.clock()
        if cancelled or job.state == 'Cancelling':
            job.state, job.error = 'Cancelled', 'Cancelled by user'
        else:
            job.state = 'Completed' if ok else 'Failed'
            job.error = error
        job.pid = None

    def get(self, identity):
        return next(job for job in self.jobs if job.id == identity)

    def cancel(self, identity):
        job = self.get(identity)
        if job.state == 'Queued':
            job.state, job.finished = 'Cancelled', self.clock()
            job.error = 'Cancelled before dispatch'
        elif job.state == 'Running':
            job.state = 'Cancelling'
        else:
            raise ValueError('Select a queued or running job to cancel')

    def retry(self, identity):
        job = self.get(identity)
        if job.state not in ('Failed', 'Cancelled'):
            raise ValueError('Select a failed or cancelled job to retry')
        return self.enqueue(job.name + ' · retry', job.source, job.output_root, job.priority)
