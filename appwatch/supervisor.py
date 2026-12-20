"""Own a launched process on one controller thread; Tk consumes snapshots."""
from dataclasses import asdict
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

import psutil
from .history import EventHistory
from .policy import RecoveryBudget, RecoveryPolicy


class Supervisor:
    def __init__(self, history_path):
        self.history = EventHistory(history_path)
        self._commands = queue.Queue(maxsize=100)
        self._messages = queue.Queue(maxsize=500)
        self._events = queue.Queue(maxsize=1000)
        self._lock = threading.Lock()
        self._view = {}
        self._policy = RecoveryPolicy()
        self._budget = RecoveryBudget()
        self._process = None
        self._resource = None
        self._readers = []
        self._generation = 0
        self._command = None
        self._kind = 'demo'
        self._name = 'Demo application'
        self._restart_at = None
        self._stop_deadline = None
        self._intentional = False
        self._closing = False
        self._closed = False
        self._state = 'Stopped'
        self._counter = 0
        self._load = False
        self._last_heartbeat = None
        self._started = None
        self._cpu = 0.0
        self._memory = 0.0
        self._last_exit = None
        self._thread = threading.Thread(target=self._run, daemon=True, name='AppWatch-supervisor')
        self._publish()
        self._thread.start()

    @property
    def alive(self):
        return self._thread.is_alive()

    def request(self, action, **values):
        if self._closed:
            raise RuntimeError('AppWatch supervisor is closed')
        self._commands.put_nowait({'action': action, **values})

    def launch_demo(self, headless=False, crash_after=0):
        self.request('launch', kind='demo', headless=headless, crash_after=crash_after)

    def launch_script(self, path):
        self.request('launch', kind='script', path=str(path))

    def snapshot(self):
        with self._lock:
            return dict(self._view)

    def drain(self):
        events = []
        while True:
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                return events

    def _event(self, name, detail='', pid=None):
        row = self.history.record(name, detail, pid)
        try:
            self._events.put_nowait(row)
        except queue.Full:
            pass

    def _read(self, process, generation):
        try:
            with process.stdout:
                while line := process.stdout.readline(8192):
                    try:
                        message = json.loads(line)
                        if not isinstance(message, dict):
                            raise ValueError('Not an object')
                    except ValueError:
                        message = {'type': 'output', 'message': line.strip()[:500]}
                    try:
                        self._messages.put_nowait((generation, message))
                    except queue.Full:
                        pass
        except (OSError, ValueError):
            pass

    def _start(self, recovery=False):
        if recovery:
            self._budget.used += 1
        try:
            process = subprocess.Popen(self._command, cwd=Path(__file__).resolve().parent.parent,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, bufsize=1,
                                       start_new_session=True)
            self._process = process
            self._generation += 1
            reader = threading.Thread(target=self._read, args=(process, self._generation), daemon=True)
            reader.start()
            self._readers.append(reader)
            self._resource = psutil.Process(process.pid)
            self._resource.cpu_percent(None)
            self._state = 'Running'
            self._started = time.monotonic()
            self._last_heartbeat = None
            self._counter, self._load = 0, False
            self._intentional = False
            self._event('Process launched', f'{self._name}; recovery attempt {self._budget.used}', process.pid)
        except Exception as error:
            self._cleanup_child()
            self._state = 'Launch failed'
            self._event('Launch failed', str(error))

    def _stop(self):
        self._restart_at = None
        self._intentional = True
        process = self._process
        if process is None:
            self._state = 'Stopped'
            self._event('Stopped', 'Pending recovery cancelled')
            return
        if process.poll() is None:
            try:
                if self._state == 'Suspended':
                    self._resource.resume()
                process.terminate()
            except (ProcessLookupError, psutil.NoSuchProcess):
                pass
            self._stop_deadline = time.monotonic() + 2
            self._state = 'Stopping'
            self._event('Stop requested', 'Resume if suspended, then terminate', process.pid)

    def _handle(self, command):
        action = command['action']
        if action == 'policy':
            self._policy = RecoveryPolicy(command['enabled'], command['max_restarts'], command['base_delay'])
            self._event('Policy updated', f'Recovery {"enabled" if self._policy.enabled else "disabled"}; limit {self._policy.max_restarts}; initial delay {self._policy.base_delay:g}s')
            if self._restart_at is not None:
                if not self._policy.enabled:
                    self._restart_at = None
                    self._state = 'Stopped'
                    self._event('Recovery cancelled', 'Automatic recovery disabled')
                elif self._budget.used >= self._policy.max_restarts:
                    self._restart_at = None
                    self._state = 'Limit reached'
                    self._event('Restart limit reached', 'No further automatic launches')
            return
        if action == 'shutdown':
            self._closing = True
            self._stop()
            return
        if action == 'stop':
            self._stop()
            return
        if action == 'launch':
            if self._process is not None or self._restart_at is not None:
                raise ValueError('Stop the current application or pending recovery before launching another')
            self._budget = RecoveryBudget()
            self._last_exit = None
            self._kind = command['kind']
            if self._kind == 'demo':
                self._name = 'Demo application'
                self._command = [sys.executable, '-u', '-m', 'appwatch.demo']
                if command.get('headless'):
                    self._command.append('--headless')
                if command.get('crash_after', 0) > 0:
                    self._command += ['--crash-after', str(command['crash_after'])]
            else:
                path = Path(command['path']).resolve()
                if not path.is_file() or path.suffix.lower() != '.py':
                    self._state = 'Launch failed'
                    raise ValueError('Choose an existing Python .py script')
                self._name = path.name
                self._command = [sys.executable, '-u', str(path)]
            self._start()
            return
        if self._process is None or self._process.poll() is not None:
            raise ValueError('Launch an application first')
        if action == 'suspend' and self._state == 'Running':
            self._resource.suspend()
            self._state = 'Suspended'
            self._cpu = 0
            self._event('Suspended', 'Process paused using an OS signal', self._process.pid)
        elif action == 'resume' and self._state == 'Suspended':
            self._resource.resume()
            self._state = 'Running'
            self._event('Resumed', 'Process execution continued', self._process.pid)
        elif action in ('load', 'crash'):
            if self._kind != 'demo' or self._state != 'Running':
                raise ValueError('Demo controls require a running demo application')
            self._process.stdin.write(json.dumps(command) + '\n')
            self._process.stdin.flush()
            self._event('Demo command', action + (f' {command.get("enabled")}' if action == 'load' else ''), self._process.pid)

    def _exit(self, code):
        pid = self._process.pid
        self._process.wait()
        if self._process.stdin:
            self._process.stdin.close()
        self._process = self._resource = None
        self._cpu = self._memory = 0
        self._load = False
        self._last_exit = code
        self._stop_deadline = None
        decision = self._budget.decide(self._policy, code, self._intentional or self._closing)
        if decision.action == 'restart':
            self._state = 'Restart pending'
            self._restart_at = time.monotonic() + decision.delay
            self._event('Crash detected', f'Exit {code}; restart {self._budget.used + 1}/{self._policy.max_restarts} in {decision.delay:g}s', pid)
        elif decision.action == 'limit':
            self._state = 'Limit reached'
            self._event('Restart limit reached', f'Exit {code}; {self._budget.used} recovery attempts used', pid)
        else:
            self._state = {'normal': 'Exited normally', 'stopped': 'Stopped', 'disabled': 'Crashed'}[decision.action]
            self._event(self._state, f'Exit code {code}', pid)

    def _publish(self):
        now = time.monotonic()
        snapshot = dict(state=self._state, pid=self._process.pid if self._process else None,
                        name=self._name, kind=self._kind, cpu=self._cpu, memory_mb=self._memory,
                        counter=self._counter, load=self._load, restarts=self._budget.used,
                        recovery_in=max(0, self._restart_at - now) if self._restart_at else None,
                        heartbeat_age=now - self._last_heartbeat if self._last_heartbeat else None,
                        run_seconds=now - self._started if self._process and self._started else 0,
                        last_exit=self._last_exit, policy=asdict(self._policy),
                        warning=self.history.warning, sampled=now)
        with self._lock:
            self._view = snapshot

    def _cleanup_child(self):
        process = self._process
        if process is not None:
            if process.poll() is None:
                try:
                    psutil.Process(process.pid).resume()
                except psutil.Error:
                    pass
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            process.wait()
            if process.stdin:
                process.stdin.close()
            self._process = self._resource = None

    def _run(self):
        psutil.cpu_percent(None)
        try:
            while True:
                try:
                    while True:
                        command = self._commands.get_nowait()
                        try:
                            self._handle(command)
                        except (ValueError, OSError, psutil.Error) as error:
                            self._event('Action rejected', str(error), self._process.pid if self._process else None)
                except queue.Empty:
                    pass
                try:
                    for _ in range(50):
                        generation, message = self._messages.get_nowait()
                        if generation != self._generation:
                            continue
                        if message.get('type') == 'heartbeat' and self._kind == 'demo':
                            self._counter = message.get('counter', 0)
                            self._load = bool(message.get('load'))
                            self._last_heartbeat = time.monotonic()
                        else:
                            self._event('Application output', str(message.get('message', ''))[:500], self._process.pid if self._process else None)
                except queue.Empty:
                    pass
                if self._process is not None:
                    code = self._process.poll()
                    if code is not None:
                        self._exit(code)
                    elif self._stop_deadline is not None and time.monotonic() >= self._stop_deadline:
                        try:
                            self._process.kill()
                        except ProcessLookupError:
                            pass
                    else:
                        try:
                            self._cpu = self._resource.cpu_percent(None) if self._state != 'Suspended' else 0
                            self._memory = self._resource.memory_info().rss / 1024 ** 2
                        except psutil.Error:
                            pass
                if self._closing and self._process is None:
                    break
                if self._restart_at is not None and time.monotonic() >= self._restart_at:
                    self._restart_at = None
                    self._start(recovery=True)
                self._publish()
                time.sleep(.1)
        except Exception as error:
            self._event('Supervisor error', str(error))
        finally:
            self._cleanup_child()
            for reader in self._readers:
                reader.join(timeout=2)
            self._state = 'Closed'
            self._publish()

    def close(self):
        if not self._closed:
            self.request('shutdown')
            self._closed = True
        self._thread.join(timeout=7)
        if self._thread.is_alive():
            raise RuntimeError('Supervisor did not finish shutting down')
