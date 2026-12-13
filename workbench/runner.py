"""Own concurrent children and send progress messages to the UI thread."""
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
from dataclasses import dataclass


@dataclass
class _Child:
    identity: object
    process: subprocess.Popen
    reader: threading.Thread = None
    stopper: threading.Thread = None
    cancelled: bool = False
    finished: bool = False


class Runner:
    def __init__(self):
        self.events = queue.Queue()
        self._lock = threading.RLock()
        self._active = {}
        self._children = []
        self._closed = False

    @property
    def active_ids(self):
        with self._lock:
            return set(self._active)

    @property
    def alive(self):
        return bool(self.active_ids)

    def start(self, job):
        with self._lock:
            if self._closed:
                raise RuntimeError('Runner is closed')
            if job.id in self._active:
                raise RuntimeError('This job is already running')
            process = subprocess.Popen(
                [sys.executable, '-u', '-m', 'workbench.worker', str(job.source), str(job.output)],
                cwd=Path(__file__).resolve().parent.parent,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            job.pid = process.pid
            child = _Child(job.id, process)
            child.reader = threading.Thread(target=self._read, args=(child,), daemon=True)
            self._active[job.id] = child
            try:
                child.reader.start()
            except Exception:
                self._active.pop(job.id)
                self._stop(process)
                process.stdout.close()
                raise
            self._children.append(child)

    @staticmethod
    def _stop(process):
        # Waiting happens only on a helper thread (or during explicit close).
        try:
            if process.poll() is None:
                process.terminate()
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            process.wait()

    def cancel(self, job_id):
        """Request cancellation without waiting; return whether it was accepted."""
        with self._lock:
            child = self._active.get(job_id)
            if child is None or child.finished or child.cancelled:
                return False
            # An already exited child keeps its natural result, even if its
            # reader has not yet delivered the exit event.
            if child.process.poll() is not None:
                return False
            child.cancelled = True
            child.stopper = threading.Thread(target=self._stop, args=(child.process,), daemon=True)
            try:
                child.stopper.start()
            except Exception:
                child.cancelled = False
                child.stopper = None
                raise
            return True

    def _read(self, child):
        process = child.process
        error = ''
        completed = False
        try:
            with process.stdout:
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                        if not isinstance(event, dict):
                            raise ValueError('Invalid progress message')
                    except (ValueError, TypeError):
                        error = (error + line)[-2000:]
                        continue
                    if event.get('type') == 'error':
                        error = str(event.get('message', 'Worker failed'))
                    if event.get('type') == 'complete':
                        completed = True
                    # Only the runner may publish terminal lifecycle events.
                    if event.get('type') != 'exit':
                        self.events.put({**event, 'job': child.identity})
        except Exception as failure:
            error = str(failure)
            self._stop(process)
        code = process.wait()
        with self._lock:
            cancelled = child.cancelled
            ok = code == 0 and completed and not cancelled
            child.finished = True
            self._active.pop(child.identity, None)
            self.events.put({'type': 'exit', 'job': child.identity, 'ok': ok,
                             'error': '' if ok else ('Cancelled' if cancelled else
                                      error or f'Worker exited with code {code}'),
                             'cancelled': cancelled})

    def drain(self):
        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result

    def close(self):
        """Stop and reap every child, and join all lifecycle threads."""
        with self._lock:
            self._closed = True
            children = list(self._children)
            for child in children:
                self.cancel(child.identity)
        for child in children:
            if child.stopper is not None:
                child.stopper.join()
            child.reader.join()
