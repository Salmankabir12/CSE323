"""Own one child and send immutable progress messages to the UI thread."""
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading


class Runner:
    def __init__(self):
        self.events = queue.Queue()
        self.process = None
        self.thread = None

    @property
    def alive(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, job):
        if self.alive:
            raise RuntimeError('A worker is already running')
        self.process = subprocess.Popen(
            [sys.executable, '-u', '-m', 'workbench.worker', str(job.source), str(job.output)],
            cwd=Path(__file__).resolve().parent.parent,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        job.pid = self.process.pid
        self.thread = threading.Thread(target=self._read, args=(job.id, self.process), daemon=True)
        self.thread.start()

    def _read(self, identity, process):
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
                    self.events.put({**event, 'job': identity})
        except Exception as failure:
            error = str(failure)
        code = process.wait()
        ok = code == 0 and completed
        self.events.put({'type': 'exit', 'job': identity, 'ok': ok,
                         'error': '' if ok else error or f'Worker exited with code {code}'})

    def drain(self):
        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.thread is not None:
            self.thread.join(timeout=3)
