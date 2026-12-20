"""Mac desktop dashboard. Only the Tk thread touches widgets."""
from collections import deque
from pathlib import Path
import queue
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from .supervisor import Supervisor

BG = '#101A27'
PANEL = '#1B2A3C'
TEXT = '#E8F0F8'
MUTED = '#A7BACD'
TEAL = '#73DFCF'
BLUE = '#79BFFF'
RED = '#FF9A9F'
GOLD = '#F8CF82'


class AppWatch:
    def __init__(self, root, data_root=None):
        self.root = root
        self.data_root = Path(data_root or Path(__file__).resolve().parent.parent / 'data')
        self.supervisor = Supervisor(self.data_root / 'events.jsonl')
        self.closed = False
        self._after = None
        self.samples = deque(maxlen=120)
        self.last_plot = 0
        self.event_count = 0
        self.last_event = 'Launch the demo application to begin.'
        self._build()
        for row in self.supervisor.history.rows():
            self._append_event(row)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._tick()

    def _build(self):
        root = self.root
        root.title('AppWatch — Application Monitor & Recovery Manager')
        root.geometry('1100x800')
        root.minsize(980, 740)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('.', background=BG, foreground=TEXT, font=('Helvetica', 11))
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=TEXT)
        style.configure('Title.TLabel', font=('Helvetica', 26, 'bold'))
        style.configure('Muted.TLabel', foreground=MUTED)
        style.configure('State.TLabel', font=('Helvetica', 20, 'bold'), foreground=TEAL)
        style.configure('Card.TFrame', background=PANEL)
        style.configure('Card.TLabel', background=PANEL, foreground=MUTED)
        style.configure('Value.TLabel', background=PANEL, foreground=TEXT, font=('Helvetica', 23, 'bold'))
        style.configure('TButton', background='#2B415A', foreground=TEXT, padding=(12, 9))
        style.map('TButton', background=[('active', '#3B5978'), ('disabled', '#1B293B')], foreground=[('disabled', '#718297')])
        style.configure('TCheckbutton', background=BG, foreground=TEXT)
        style.map('TCheckbutton', background=[('active', BG)])
        style.configure('TEntry', fieldbackground=PANEL, foreground=TEXT)
        style.configure('TSpinbox', fieldbackground=PANEL, foreground=TEXT, padding=5)
        style.configure('TNotebook', background=BG, borderwidth=0)
        style.configure('TNotebook.Tab', padding=(18, 9))
        style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=28)
        style.configure('Treeview.Heading', background='#2B415A', foreground=TEXT, padding=7)
        style.map('Treeview', background=[('selected', '#3B5978')])
        shell = ttk.Frame(root, padding=20)
        shell.pack(fill='both', expand=True)
        ttk.Label(shell, text='AppWatch', style='Title.TLabel').pack(anchor='w')
        ttk.Label(shell, text='Launch. Monitor. Control. Recover.', style='Muted.TLabel').pack(anchor='w', pady=(3, 14))
        notebook = ttk.Notebook(shell)
        notebook.pack(fill='both', expand=True)
        self.monitor = ttk.Frame(notebook, padding=12)
        history = ttk.Frame(notebook, padding=12)
        notebook.add(self.monitor, text='Monitor & recovery')
        notebook.add(history, text='Event history')
        self.notebook = notebook
        self._monitor()
        self._history(history)
        self.status = tk.StringVar(value=self.last_event)
        ttk.Label(shell, textvariable=self.status, style='Muted.TLabel', wraplength=900).pack(anchor='w', pady=(10, 0))

    def _button(self, parent, label, action):
        button = ttk.Button(parent, text=label, command=action)
        button.pack(side='left', padx=(0, 7))
        return button

    def _monitor(self):
        parent = self.monitor
        self.state = ttk.Label(parent, text='Stopped', style='State.TLabel')
        self.state.pack(anchor='w')
        self.application_name = ttk.Label(parent, text='Demo application', style='Muted.TLabel')
        self.application_name.pack(anchor='w', pady=(3, 12))
        cards = ttk.Frame(parent)
        cards.pack(fill='x', pady=(0, 12))
        self.values = {}
        for index, (key, title) in enumerate([('pid', 'PROCESS ID'), ('cpu', 'PROCESS CPU'), ('ram', 'MEMORY (RSS)'), ('restarts', 'RECOVERY ATTEMPTS')]):
            cards.columnconfigure(index, weight=1, uniform='stats')
            frame = ttk.Frame(cards, style='Card.TFrame', padding=12)
            frame.grid(row=0, column=index, sticky='ew', padx=(0, 8))
            ttk.Label(frame, text=title, style='Card.TLabel').pack(anchor='w')
            value = ttk.Label(frame, text='—', style='Value.TLabel')
            value.pack(anchor='w', pady=(5, 0))
            self.values[key] = value
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=(0, 8))
        self.launch_button = self._button(row, 'Launch demo', self.launch_demo)
        self.script_button = self._button(row, 'Launch Python script', self.launch_script)
        self.crash_loop = tk.BooleanVar(value=False)
        self.loop_check = ttk.Checkbutton(row, text='Crash-loop demo (exits after 2s)', variable=self.crash_loop)
        self.loop_check.pack(side='left', padx=7)
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=(0, 12))
        self.buttons = {}
        for key, label, callback in [('suspend', 'Suspend', lambda: self.send('suspend')),
                                     ('resume', 'Resume', lambda: self.send('resume')),
                                     ('load', 'Start CPU load', lambda: self.send('load', enabled=True)),
                                     ('idle', 'Stop CPU load', lambda: self.send('load', enabled=False)),
                                     ('crash', 'Crash demo', lambda: self.send('crash')),
                                     ('stop', 'Stop application', lambda: self.send('stop'))]:
            self.buttons[key] = self._button(row, label, callback)
        recovery = ttk.Frame(parent)
        recovery.pack(fill='x', pady=(0, 8))
        self.recovery = tk.BooleanVar(value=False)
        ttk.Checkbutton(recovery, text='Automatic recovery', variable=self.recovery, command=self.toggle_recovery).pack(side='left', padx=(0, 12))
        ttk.Label(recovery, text='Restart limit').pack(side='left')
        self.limit = tk.StringVar(value='3')
        ttk.Spinbox(recovery, textvariable=self.limit, from_=0, to=10, width=4).pack(side='left', padx=(5, 12))
        ttk.Label(recovery, text='Initial delay (s)').pack(side='left')
        self.delay = tk.StringVar(value='1')
        ttk.Spinbox(recovery, textvariable=self.delay, from_=.1, to=30, increment=.5, width=5).pack(side='left', padx=5)
        self._button(recovery, 'Apply policy', self.apply_policy)
        ttk.Label(parent, text='Recovery delay doubles after each attempt (up to 30s). A manual launch starts a fresh budget.', style='Muted.TLabel', wraplength=900).pack(anchor='w')
        self.live_detail = ttk.Label(parent, text='Demo counter —', wraplength=900)
        self.live_detail.pack(anchor='w', pady=(10, 10))
        graphs = ttk.Frame(parent)
        graphs.pack(fill='both', expand=True)
        graphs.columnconfigure(0, weight=1, uniform='graphs')
        graphs.columnconfigure(1, weight=1, uniform='graphs')
        graphs.rowconfigure(1, weight=1)
        ttk.Label(graphs, text='CPU usage (%) · 100% is one logical core').grid(row=0, column=0, sticky='w', pady=(0, 5))
        ttk.Label(graphs, text='Resident memory (MB)').grid(row=0, column=1, sticky='w', pady=(0, 5))
        self.cpu_canvas = tk.Canvas(graphs, background=PANEL, height=175, highlightthickness=0)
        self.memory_canvas = tk.Canvas(graphs, background=PANEL, height=175, highlightthickness=0)
        self.cpu_canvas.grid(row=1, column=0, sticky='nsew', padx=(0, 10))
        self.memory_canvas.grid(row=1, column=1, sticky='nsew')
        for canvas in (self.cpu_canvas, self.memory_canvas):
            canvas.bind('<Configure>', lambda event: self._graphs())
        ttk.Label(parent, text='Demo counter updates every 0.25s. Suspending the process freezes its counter and heartbeat.', style='Muted.TLabel', wraplength=900).pack(anchor='w', pady=(8, 0))

    def _history(self, parent):
        ttk.Label(parent, text='Lifecycle events', style='State.TLabel').pack(anchor='w')
        ttk.Label(parent, text='Launches, commands, exits and recovery decisions. Times use your local timezone.', style='Muted.TLabel', wraplength=900).pack(anchor='w', pady=8)
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        columns = ('time', 'event', 'pid', 'detail')
        self.tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')
        for column, label, width in zip(columns, ['Time', 'Event', 'PID', 'Details'], [175, 170, 75, 500]):
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, minwidth=60, stretch=column == 'detail')
        scroll = ttk.Scrollbar(frame, orient='vertical', command=self.tree.yview)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        scroll.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.tree.tag_configure('crash', foreground=RED)
        self.tree.tag_configure('launch', foreground=TEAL)
        self.tree.bind('<<TreeviewSelect>>', self._event_selected)
        self.event_detail = ttk.Label(parent, text='Select an event for its full details.', wraplength=900)
        self.event_detail.pack(anchor='w', pady=10)
        ttk.Button(parent, text='Export history to CSV', command=self.export).pack(anchor='w')

    def send(self, action, **values):
        try:
            self.supervisor.request(action, **values)
        except (RuntimeError, queue.Full) as error:
            self.status.set(str(error) or 'Too many commands; please wait.')

    def launch_demo(self):
        self.supervisor.launch_demo(crash_after=2 if self.crash_loop.get() else 0)

    def launch_script(self):
        path = filedialog.askopenfilename(parent=self.root, title='Select a Python script to supervise', filetypes=[('Python script', '*.py')])
        if path:
            self.supervisor.launch_script(path)

    def toggle_recovery(self):
        if self.recovery.get():
            self.apply_policy()
        else:
            # Disabling must work even while an unfinished numeric edit is invalid.
            policy = self.supervisor.snapshot()['policy']
            self.send('policy', enabled=False, max_restarts=policy['max_restarts'], base_delay=policy['base_delay'])

    def apply_policy(self):
        try:
            from .policy import RecoveryPolicy
            policy = RecoveryPolicy(self.recovery.get(), int(self.limit.get()), float(self.delay.get()))
            self.send('policy', enabled=policy.enabled, max_restarts=policy.max_restarts, base_delay=policy.base_delay)
        except ValueError as error:
            self.recovery.set(self.supervisor.snapshot()['policy']['enabled'])
            messagebox.showerror('Invalid recovery policy', str(error), parent=self.root)

    def _append_event(self, row):
        self.event_count += 1
        tag = 'crash' if row['event'] in ('Crash detected', 'Restart limit reached', 'Crashed') else 'launch' if row['event'] == 'Process launched' else ''
        item = self.tree.insert('', 'end', values=(row['time'], row['event'], row.get('pid') or '—', row['detail']), tags=(tag,))
        children = self.tree.get_children()
        if len(children) > 2000:
            self.tree.delete(children[0])
        self.tree.see(item)
        self.last_event = row['event'] + (' · ' + row['detail'] if row['detail'] else '')

    def _event_selected(self, event=None):
        selection = self.tree.selection()
        if selection:
            values = self.tree.item(selection[0], 'values')
            self.event_detail.configure(text=f'{values[1]} — {values[3]}')

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.root, initialfile='appwatch-events.csv', defaultextension='.csv', filetypes=[('CSV file', '*.csv')])
        if path:
            try:
                self.supervisor.history.export(path)
                self.status.set('Saved event history to ' + path)
            except OSError as error:
                messagebox.showerror('Cannot export history', str(error), parent=self.root)

    def _tick(self):
        if self.closed:
            return
        for row in self.supervisor.drain():
            self._append_event(row)
        snapshot = self.supervisor.snapshot()
        state, pid = snapshot['state'], snapshot['pid']
        countdown = snapshot['recovery_in']
        label = f'Restarting in {countdown:.1f}s' if countdown is not None else state
        self.state.configure(text=label, foreground=RED if state in ('Crashed', 'Limit reached', 'Launch failed', 'Closed') else GOLD if state == 'Suspended' else TEAL)
        self.application_name.configure(text=snapshot['name'] + (' · Demo application' if snapshot['kind'] == 'demo' else ' · Selected Python script'))
        self.values['pid'].configure(text=str(pid) if pid else '—')
        self.values['cpu'].configure(text=f'{snapshot["cpu"]:.1f}%')
        self.values['ram'].configure(text=f'{snapshot["memory_mb"]:.1f} MB')
        self.values['restarts'].configure(text=f'{snapshot["restarts"]} / {snapshot["policy"]["max_restarts"]}')
        heartbeat = snapshot['heartbeat_age']
        detail = f'Demo counter {snapshot["counter"]} · Heartbeat {heartbeat:.1f}s ago' if heartbeat is not None else 'Awaiting demo heartbeat' if pid and snapshot['kind'] == 'demo' else 'No demo heartbeat'
        self.live_detail.configure(text=detail + f' · Uptime {snapshot["run_seconds"]:.1f}s' + (f' · Last exit {snapshot["last_exit"]}' if snapshot['last_exit'] is not None else ''))
        busy = pid is not None or countdown is not None
        for button in (self.launch_button, self.script_button):
            button.configure(state='disabled' if busy else 'normal')
        self.loop_check.configure(state='disabled' if busy else 'normal')
        running = state == 'Running'
        demo = running and snapshot['kind'] == 'demo'
        for key, enabled in [('suspend', running), ('resume', state == 'Suspended'), ('load', demo and not snapshot['load']), ('idle', demo and snapshot['load']), ('crash', demo), ('stop', busy)]:
            self.buttons[key].configure(state='normal' if enabled else 'disabled')
        self.status.set(snapshot['warning'] or self.last_event)
        if snapshot['sampled'] - self.last_plot >= .45:
            self.samples.append((snapshot['sampled'], snapshot['cpu'], snapshot['memory_mb']))
            self.last_plot = snapshot['sampled']
            self._graphs()
        self._after = self.root.after(200, self._tick)

    def _graphs(self):
        for canvas, index, color, minimum in [(self.cpu_canvas, 1, TEAL, 100), (self.memory_canvas, 2, BLUE, 80)]:
            canvas.delete('all')
            width, height = max(250, canvas.winfo_width()), max(100, canvas.winfo_height())
            left, right, top, bottom = 48, width - 16, 20, height - 34
            maximum = max(minimum, max((sample[index] for sample in self.samples), default=0) * 1.2)
            for step in range(3):
                y = bottom - step / 2 * (bottom - top)
                canvas.create_line(left, y, right, y, fill='#34465C')
                canvas.create_text(left - 8, y, text=f'{maximum * step / 2:.0f}', anchor='e', fill=MUTED, font=('Helvetica', 10))
            canvas.create_text(left, height - 14, text='60s window', anchor='w', fill=MUTED, font=('Helvetica', 10))
            canvas.create_text(right, height - 14, text='now', anchor='e', fill=MUTED, font=('Helvetica', 10))
            if len(self.samples) >= 2:
                end = self.samples[-1][0]
                points = []
                for sample in self.samples:
                    x = right - (end - sample[0]) / 60 * (right - left)
                    if x >= left:
                        points.extend((x, bottom - sample[index] / maximum * (bottom - top)))
                if len(points) >= 4:
                    canvas.create_line(*points, fill=color, width=2)
            else:
                canvas.create_text((left + right) / 2, (top + bottom) / 2, text='Collecting real process samples...', fill=MUTED)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self._after:
            self.root.after_cancel(self._after)
        try:
            self.supervisor.close()
        finally:
            self.root.destroy()
