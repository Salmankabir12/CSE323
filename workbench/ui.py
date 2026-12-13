"""Desktop interface. All scheduling state and Tk updates stay on this thread."""
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import Scheduler
from .demo import prepare_demo
from .runner import Runner

BG = '#101824'
PANEL = '#192535'
TEXT = '#e3edf8'
MUTED = '#a1b3c8'
BLUE = '#64b5f6'
GOLD = '#ffca70'
GREEN = '#6fd6af'
RED = '#ff8e94'


class App:
    def __init__(self, root, data_root=None):
        self.root = root
        self.data_root = Path(data_root or Path(__file__).resolve().parent.parent / 'data')
        self.scheduler = Scheduler()
        self.runner = Runner()
        self.running = False
        self.demo_events = queue.Queue()
        self.demo_loading = False
        self.demo_active = None
        self.comparisons = {}
        self.closed = False
        self.after_id = None
        self.status = tk.StringVar(value='Queue a photo batch or run the built-in experiment.')
        self._build()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._tick()

    def _build(self):
        root = self.root
        root.title('WorkBench OS — CSE323')
        root.geometry('1180x820')
        root.minsize(900, 680)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('.', background=BG, foreground=TEXT, font=('Helvetica', 11))
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=TEXT)
        style.configure('Title.TLabel', font=('Helvetica', 24, 'bold'))
        style.configure('Muted.TLabel', foreground=MUTED)
        style.configure('TButton', background=PANEL, foreground=TEXT, padding=(12, 8))
        style.map('TButton', background=[('active', '#304761')])
        style.configure('TEntry', fieldbackground=PANEL, foreground=TEXT, padding=5)
        style.configure('TCombobox', fieldbackground=PANEL, foreground=TEXT)
        style.map('TCombobox', fieldbackground=[('readonly', PANEL)], foreground=[('readonly', TEXT)])
        style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=30)
        style.configure('Treeview.Heading', background='#24364c', foreground=TEXT, padding=7)
        style.map('Treeview', background=[('selected', '#345677')])
        style.configure('TNotebook', background=BG, borderwidth=0)
        style.configure('TNotebook.Tab', padding=(16, 9))
        shell = ttk.Frame(root, padding=18)
        shell.pack(fill='both', expand=True)
        ttk.Label(shell, text='WorkBench OS', style='Title.TLabel').pack(anchor='w')
        ttk.Label(shell, text='REAL JOBS  /  VISIBLE SCHEDULING  /  MEASURED RESULTS', style='Muted.TLabel').pack(anchor='w', pady=(3, 14))
        notebook = ttk.Notebook(shell)
        notebook.pack(fill='both', expand=True)
        workspace = ttk.Frame(notebook, padding=12)
        compare = ttk.Frame(notebook, padding=12)
        notebook.add(workspace, text='Queue & live timeline')
        notebook.add(compare, text='Scheduling experiment')
        self._build_queue(workspace)
        self._build_compare(compare)
        ttk.Label(shell, textvariable=self.status, wraplength=1040, style='Muted.TLabel').pack(fill='x', pady=(10, 0))

    def _build_queue(self, parent):
        form = ttk.Frame(parent)
        form.pack(fill='x')
        self.name = tk.StringVar(value='Photo batch')
        self.source = tk.StringVar()
        self.output = tk.StringVar(value=str(self.data_root / 'output'))
        self.priority = tk.StringVar(value='0')
        for row, (label, variable) in enumerate((('Job name', self.name), ('Source folder', self.source), ('Output folder', self.output))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky='w', padx=(0, 10), pady=3)
            ttk.Entry(form, textvariable=variable).grid(row=row, column=1, sticky='ew', pady=3)
            if row:
                ttk.Button(form, text='Browse', command=lambda v=variable: self._browse(v)).grid(row=row, column=2, padx=(8, 0))
        form.columnconfigure(1, weight=1)
        controls = ttk.Frame(parent)
        controls.pack(fill='x', pady=10)
        ttk.Label(controls, text='Priority (higher first)').pack(side='left')
        ttk.Spinbox(controls, from_=-100, to=100, width=5, textvariable=self.priority).pack(side='left', padx=7)
        ttk.Button(controls, text='Add batch', command=self._add).pack(side='left', padx=(0, 15))
        controls = ttk.Frame(parent)
        controls.pack(fill='x', pady=(0, 10))
        ttk.Label(controls, text='Dispatch policy').pack(side='left', padx=(0, 8))
        self.policy = tk.StringVar(value='FCFS')
        self.policy_picker = ttk.Combobox(controls, textvariable=self.policy, values=['FCFS', 'Priority'], state='readonly', width=10)
        self.policy_picker.pack(side='left', padx=5)
        self.policy_picker.bind('<<ComboboxSelected>>', self._policy_changed)
        ttk.Button(controls, text='Start queue', command=self._start).pack(side='left', padx=4)
        ttk.Button(controls, text='Pause dispatch', command=self._pause).pack(side='left', padx=4)
        ttk.Button(controls, text='Retry selected', command=self._retry).pack(side='left', padx=4)
        self.next_label = ttk.Label(parent, text='Queue is empty', style='Muted.TLabel')
        self.next_label.pack(anchor='w', pady=(0, 6))
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        columns = ('job', 'priority', 'state', 'pid', 'progress', 'wait', 'turnaround')
        self.tree = ttk.Treeview(frame, columns=columns, show='headings', height=6, selectmode='browse')
        for column, label, width in zip(columns, ['Job', 'Priority', 'State', 'PID', 'Images', 'Wait (s)', 'Turnaround (s)'], [250, 70, 110, 80, 90, 90, 120]):
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, minwidth=50, stretch=column == 'job')
        scroll = ttk.Scrollbar(frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=self.tree.xview)
        self.tree.configure(xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        scroll.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.tree.bind('<<TreeviewSelect>>', self._selection)
        self.details = ttk.Label(parent, text='Select a job to view its output location or error.', style='Muted.TLabel', wraplength=1000)
        self.details.pack(anchor='w', pady=6)
        ttk.Label(parent, text='Live timeline · dots show waiting, bars show execution · seconds since session start').pack(anchor='w', pady=(6, 3))
        timeline_frame = ttk.Frame(parent)
        timeline_frame.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(timeline_frame, bg=PANEL, highlightthickness=0, height=175)
        timeline_scroll = ttk.Scrollbar(timeline_frame, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=timeline_scroll.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        timeline_scroll.pack(side='right', fill='y')
        self.canvas.bind('<Configure>', lambda event: self._timeline())

    def _build_compare(self, parent):
        ttk.Label(parent, text='The urgent-job experiment', style='Title.TLabel').pack(anchor='w', pady=(0, 10))
        ttk.Label(parent, text='Five normal batches share one worker. An urgent one-image batch arrives after the first starts.\nRun both policies on the same generated photos and compare the measured results.', wraplength=950).pack(anchor='w')
        row = ttk.Frame(parent)
        row.pack(anchor='w', pady=14)
        self.demo_buttons = []
        for policy in ('FCFS', 'Priority'):
            button = ttk.Button(row, text=f'Run {policy} experiment', command=lambda p=policy: self._demo(p))
            button.pack(side='left', padx=(0, 10))
            self.demo_buttons.append(button)
        self.experiment_status = ttk.Label(parent, text='Each normal batch resizes 32 real images. Results vary with machine load.', style='Muted.TLabel', wraplength=1000)
        self.experiment_status.pack(anchor='w', pady=(0, 12))
        self.compare_frame = ttk.Frame(parent)
        self.compare_frame.pack(fill='both', expand=True)
        self._comparison()

    def _browse(self, variable):
        path = filedialog.askdirectory(parent=self.root)
        if path:
            variable.set(path)

    def _add(self):
        if self.demo_active or self.demo_loading:
            messagebox.showinfo('Experiment running', 'Add personal batches after the experiment finishes.')
            return
        try:
            if not self.source.get().strip() or not self.output.get().strip():
                raise ValueError('Choose source and output folders')
            self.scheduler.enqueue(self.name.get(), self.source.get(), self.output.get(), int(self.priority.get()))
            self.status.set('Batch queued. Higher priority numbers go first under Priority scheduling.')
        except (ValueError, OSError) as error:
            messagebox.showerror('Cannot queue job', str(error))

    def _policy_changed(self, event=None):
        self.scheduler.set_policy(self.policy.get())
        self.status.set('Pending jobs reordered. The current job finishes before the next dispatch.')

    def _start(self):
        self.running = True

    def _pause(self):
        if self.demo_active:
            self.status.set('The experiment runs to completion to keep its results comparable.')
            return
        self.running = False
        self.status.set('Dispatch paused. A running job will finish.')

    def _retry(self):
        if self.demo_active or self.demo_loading:
            return
        selection = self.tree.selection()
        if not selection:
            return
        try:
            self.scheduler.retry(selection[0])
        except ValueError as error:
            messagebox.showinfo('Retry', str(error))

    def _selection(self, event=None):
        selection = self.tree.selection()
        job = next((j for j in self.scheduler.jobs if selection and j.id == selection[0]), None)
        if job:
            self.details.configure(text=f'{job.name} · {job.error or "Output: " + str(job.output)}')

    def _demo(self, policy):
        if self.runner.alive or self.scheduler.pending() or self.demo_loading or self.demo_active:
            messagebox.showinfo('Queue busy', 'Finish the current queue before starting an experiment.')
            return
        self.demo_loading = True
        self._demo_controls(False)
        self.experiment_status.configure(text='Preparing sample images in ' + str(self.data_root / 'demo'))
        def prepare():
            try:
                paths = prepare_demo(self.data_root / 'demo')
                self.demo_events.put(('ready', policy, paths))
            except Exception as error:
                self.demo_events.put(('error', str(error)))
        threading.Thread(target=prepare, daemon=True).start()

    def _demo_controls(self, enabled):
        for button in self.demo_buttons:
            button.configure(state='normal' if enabled else 'disabled')
        self.policy_picker.configure(state='readonly' if enabled else 'disabled')

    def _begin_demo(self, policy, paths):
        self.demo_loading = False
        self.policy.set(policy)
        self.scheduler.set_policy(policy)
        normal, urgent = paths
        jobs = [self.scheduler.enqueue(f'Photo batch {i+1}', normal, self.data_root / 'output', 0) for i in range(5)]
        self.demo_active = {'policy': policy, 'jobs': jobs, 'urgent_source': urgent, 'urgent': None}
        self.running = True
        self.experiment_status.configure(text=f'{policy} experiment running. Watch Queue & live timeline for progress.')

    def _tick(self):
        if self.closed:
            return
        try:
            while True:
                event = self.demo_events.get_nowait()
                if event[0] == 'ready':
                    self._begin_demo(event[1], event[2])
                else:
                    self.demo_loading = False
                    self._demo_controls(True)
                    self.experiment_status.configure(text='Sample preparation failed: ' + event[1])
        except queue.Empty:
            pass
        for event in self.runner.drain():
            job = next(j for j in self.scheduler.jobs if j.id == event['job'])
            if event['type'] == 'progress':
                job.done, job.total = event['done'], event['total']
            elif event['type'] == 'exit':
                self.scheduler.finish(job.id, event['ok'], event['error'])
                self.status.set(f'{job.name} · {job.state}' + (f' · {job.error}' if job.error else ''))
        # Add the urgent job after launch confirms that the first child exists.
        if self.demo_active and self.demo_active['urgent'] is None and self.demo_active['jobs'][0].started is not None:
            demo = self.demo_active
            urgent = self.scheduler.enqueue('URGENT thumbnail', demo['urgent_source'], self.data_root / 'output', 10)
            demo['urgent'] = urgent
            demo['jobs'].append(urgent)
        if self.demo_active and all(j.finished is not None for j in self.demo_active['jobs']):
            demo = self.demo_active
            if all(j.state == 'Completed' for j in demo['jobs']):
                self.comparisons[demo['policy']] = list(demo['jobs'])
                self.experiment_status.configure(text=f'{demo["policy"]} complete. Run the other policy to compare.')
            else:
                self.experiment_status.configure(text='Experiment had a failed job. Inspect its error and rerun the experiment.')
            self.demo_active = None
            self._demo_controls(True)
            self._comparison()
        if self.running and not self.runner.alive:
            job = self.scheduler.dispatch()
            if job:
                try:
                    self.runner.start(job)
                except OSError as error:
                    self.scheduler.finish(job.id, False, str(error))
        self._refresh()
        self.after_id = self.root.after(100, self._tick)

    def _refresh(self):
        for job in self.scheduler.jobs:
            values = (job.name, job.priority, job.state, job.pid or '—', f'{job.done}/{job.total}' if job.total else '—', self._seconds(job.waiting), self._seconds(job.turnaround))
            if self.tree.exists(job.id):
                self.tree.item(job.id, values=values)
            else:
                self.tree.insert('', 'end', iid=job.id, values=values)
        pending = self.scheduler.pending()
        if pending:
            reason = 'earliest submission' if self.scheduler.policy == 'FCFS' else f'highest priority ({pending[0].priority}); ties use arrival order'
            self.next_label.configure(text=f'Next → {pending[0].name} · {reason}')
        else:
            self.next_label.configure(text='No pending jobs')
        self._timeline()

    @staticmethod
    def _seconds(value):
        return '—' if value is None else f'{value:.2f}'

    def _timeline(self):
        self._draw_timeline(self.canvas, self.scheduler.jobs, self.scheduler.origin, live=True)

    def _draw_timeline(self, canvas, jobs, origin, live=False):
        canvas.delete('all')
        width = max(canvas.winfo_width(), 400)
        left, right, top, step = 190, width - 30, 32, 28
        now = time.monotonic()
        end = max([origin + 1] + [j.finished if j.finished is not None else now for j in jobs])
        duration = max(1, end - origin)
        def x(value):
            return left + (value - origin) / duration * (right - left)
        for index in range(5):
            value = duration * index / 4
            tick = x(origin + value)
            canvas.create_line(tick, 23, tick, top + max(1, len(jobs)) * step, fill='#304157')
            canvas.create_text(tick, 12, text=f'{value:.1f}s', fill=MUTED, font=('Helvetica', 10))
        if not jobs:
            canvas.create_text(left, 52, text='Queue jobs to see their waiting and execution time.', fill=MUTED, anchor='w')
        for index, job in enumerate(jobs):
            y = top + index * step
            color = RED if job.state == 'Failed' else GOLD if job.priority > 0 else GREEN if job.state == 'Completed' else BLUE
            canvas.create_text(8, y + 8, text=job.name[:25], anchor='w', fill=TEXT, font=('Helvetica', 10))
            waiting_end = job.started if job.started is not None else now
            canvas.create_line(x(job.submitted), y + 8, x(waiting_end), y + 8, fill=MUTED, dash=(3, 3), width=2)
            if job.started is not None:
                canvas.create_rectangle(x(job.started), y, max(x(job.started) + 2, x(job.finished or now)), y + 16, fill=color, outline='')
        canvas.configure(scrollregion=(0, 0, width, top + max(1, len(jobs)) * step + 10))

    def _comparison(self):
        for child in self.compare_frame.winfo_children():
            child.destroy()
        for column, policy in enumerate(('FCFS', 'Priority')):
            self.compare_frame.columnconfigure(column, weight=1, uniform='comparison')
            frame = ttk.Frame(self.compare_frame, padding=(0, 0, 12, 0))
            frame.grid(row=0, column=column, sticky='nsew')
            ttk.Label(frame, text=policy, font=('Helvetica', 17, 'bold')).pack(anchor='w')
            jobs = self.comparisons.get(policy)
            if not jobs:
                ttk.Label(frame, text='Run this experiment to collect results.', wraplength=350, style='Muted.TLabel').pack(anchor='w', pady=12)
                continue
            urgent = next(j for j in jobs if j.priority == 10)
            stats = f'Urgent wait     {urgent.waiting:.2f} s\nAverage wait  {sum(j.waiting for j in jobs)/len(jobs):.2f} s\nAvg turnaround {sum(j.turnaround for j in jobs)/len(jobs):.2f} s'
            ttk.Label(frame, text=stats, font=('Helvetica', 12), justify='left').pack(anchor='w', pady=10)
            ordered = sorted(jobs, key=lambda j: j.started)
            ttk.Label(frame, text='Execution order\n' + '\n'.join(f'{i+1}. {j.name}' for i, j in enumerate(ordered)), justify='left').pack(anchor='w', pady=(0, 12))
            canvas = tk.Canvas(frame, bg=PANEL, highlightthickness=0, height=220)
            canvas.pack(fill='x')
            origin = min(j.submitted for j in jobs)
            canvas.bind('<Configure>', lambda event, c=canvas, js=jobs, o=origin: self._draw_timeline(c, js, o))
        self.compare_frame.rowconfigure(0, weight=1)

    def close(self):
        self.closed = True
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.runner.close()
        for job in self.scheduler.jobs:
            if job.state in ('Running', 'Queued'):
                job.state = 'Cancelled'
                job.finished = time.monotonic()
        self.root.destroy()
