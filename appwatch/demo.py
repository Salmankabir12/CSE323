"""A visible, controllable application supervised by AppWatch over JSON pipes."""
import argparse
import json
import os
import queue
import sys
import threading
import time


def emit(kind, **values):
    print(json.dumps({'type': kind, **values}), flush=True)


class Demo:
    def __init__(self, crash_after=0):
        self.counter = 0
        self.load = threading.Event()
        self.closed = threading.Event()
        self.commands = queue.Queue(maxsize=100)
        self.deadline = time.monotonic() + crash_after if crash_after > 0 else None
        threading.Thread(target=self._input, daemon=True).start()
        threading.Thread(target=self._calculate, daemon=True).start()

    def _input(self):
        for line in sys.stdin:
            try:
                command = json.loads(line)
                self.commands.put_nowait(command)
            except (ValueError, queue.Full):
                pass

    def _calculate(self):
        value = 1
        while not self.closed.is_set():
            if self.load.wait(.1):
                # Actual arithmetic work uses a core while the GUI stays live.
                for _ in range(180000):
                    value = (value * 1664525 + 1013904223) & 0xffffffff
                self.closed.wait(.003)

    def action(self, command):
        action = command.get('action')
        if action == 'load':
            enabled = bool(command.get('enabled'))
            self.load.set() if enabled else self.load.clear()
            emit('event', message='CPU load started' if enabled else 'CPU load stopped')
        elif action == 'crash':
            emit('event', message='Deliberate demo crash with exit code 42')
            os._exit(42)
        elif action == 'crash_soon':
            self.deadline = time.monotonic() + 2
            emit('event', message='Deliberate crash scheduled in two seconds')

    def step(self):
        try:
            while True:
                self.action(self.commands.get_nowait())
        except queue.Empty:
            pass
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self.action({'action': 'crash'})
        self.counter += 1
        emit('heartbeat', counter=self.counter, load=self.load.is_set())

    def window(self):
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
        root.title('AppWatch Demo Application')
        root.geometry('470x330')
        root.minsize(440, 300)
        frame = ttk.Frame(root, padding=24)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='AppWatch Demo', font=('Helvetica', 23, 'bold')).pack(anchor='w')
        ttk.Label(frame, text=f'Real process PID {os.getpid()}').pack(anchor='w', pady=(6, 16))
        counter = ttk.Label(frame, font=('Helvetica', 28))
        counter.pack(anchor='w')
        status = ttk.Label(frame)
        status.pack(anchor='w', pady=8)
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=12)
        for label, command in [('Start CPU load', {'action': 'load', 'enabled': True}), ('Stop CPU load', {'action': 'load', 'enabled': False})]:
            ttk.Button(row, text=label, command=lambda c=command: self.action(c)).pack(side='left', padx=(0, 8))
        ttk.Button(frame, text='Crash in 2 seconds', command=lambda: self.action({'action': 'crash_soon'})).pack(anchor='w')
        ttk.Label(frame, text='Recovery opens a fresh instance with a new counter.').pack(anchor='w', pady=12)
        def tick():
            self.step()
            counter.configure(text=f'Counter   {self.counter}')
            status.configure(text='CPU workload running' if self.load.is_set() else 'Idle; heartbeat active')
            root.after(250, tick)
        def close():
            self.closed.set()
            root.destroy()
        root.protocol('WM_DELETE_WINDOW', close)
        tick()
        root.mainloop()
        self.closed.set()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--crash-after', type=float, default=0)
    args = parser.parse_args()
    demo = Demo(args.crash_after)
    emit('event', message='Demo started')
    if args.headless:
        while not demo.closed.wait(.25):
            demo.step()
    else:
        demo.window()


if __name__ == '__main__':
    main()
