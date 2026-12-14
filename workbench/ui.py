"""Desktop interface. All scheduling state and Tk updates stay on this thread."""
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import Scheduler, POLICIES
from .demo import prepare_demo
from .runner import Runner
from .experiments import History, fingerprint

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
        self.experiment_queue = []
        self.experiment_paths = None
        self.experiment_config = None
        self.history_error = ''
        try:
            self.history = History(self.data_root / 'experiments.json')
        except (ValueError, OSError) as error:
            self.history = None
            self.history_error = str(error)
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
        root.minsize(1000, 800)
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
        ttk.Label(shell, text='CONCURRENT JOBS  /  FAIR SCHEDULING  /  MEASURED RESULTS', style='Muted.TLabel').pack(anchor='w', pady=(3, 14))
        notebook = ttk.Notebook(shell)
        notebook.pack(fill='both', expand=True)
        workspace = ttk.Frame(notebook, padding=12)
        compare = ttk.Frame(notebook, padding=12)
        notebook.add(workspace, text='Queue & live timeline')
        notebook.add(compare, text='Experiments & results')
        self._build_queue(workspace)
        self._build_compare(compare)
        ttk.Label(shell, textvariable=self.status, wraplength=900, style='Muted.TLabel').pack(fill='x', pady=(10, 0))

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
        limits = ttk.Frame(parent)
        limits.pack(fill='x', pady=(0, 8))
        self.workers = tk.StringVar(value='1')
        self.capacity = tk.StringVar(value='12')
        self.aging = tk.StringVar(value='5')
        self.config_widgets = []
        for label, variable, values in [('Workers', self.workers, ['1', '2', '4']), ('Waiting capacity', self.capacity, ['6', '12', '24']), ('Aging interval (s)', self.aging, ['0.25', '1', '5', '10'])]:
            ttk.Label(limits, text=label).pack(side='left', padx=(0, 5))
            picker = ttk.Combobox(limits, textvariable=variable, values=values, width=7, state='readonly' if variable is self.workers else 'normal')
            picker.pack(side='left', padx=(0, 14))
            self.config_widgets.append(picker)
        self.apply_button = ttk.Button(limits, text='Apply limits', command=self._configure)
        self.apply_button.pack(side='left')
        controls = ttk.Frame(parent)
        controls.pack(fill='x', pady=(0, 8))
        ttk.Label(controls, text='Dispatch policy').pack(side='left', padx=(0, 8))
        self.policy = tk.StringVar(value='FCFS')
        self.policy_picker = ttk.Combobox(controls, textvariable=self.policy, values=list(POLICIES), state='readonly', width=17)
        self.policy_picker.pack(side='left', padx=5)
        self.policy_picker.bind('<<ComboboxSelected>>', self._policy_changed)
        ttk.Button(controls, text='Start queue', command=self._start).pack(side='left', padx=4)
        ttk.Button(controls, text='Pause dispatch', command=self._pause).pack(side='left', padx=4)
        ttk.Button(controls, text='Retry selected', command=self._retry).pack(side='left', padx=4)
        ttk.Button(controls, text='Cancel selected', command=self._cancel).pack(side='left', padx=4)
        self.worker_label = ttk.Label(parent, text='', style='Muted.TLabel', wraplength=900)
        self.worker_label.pack(anchor='w', pady=(0, 6))
        self.next_label = ttk.Label(parent, text='Queue is empty', style='Muted.TLabel', wraplength=900)
        self.next_label.pack(anchor='w', pady=(0, 6))
        self.details = ttk.Label(parent, text='Select a job to view its output location or error.', style='Muted.TLabel', wraplength=900)
        self.details.pack(anchor='w', pady=6)
        self.queue_split = ttk.Panedwindow(parent, orient='vertical')
        self.queue_split.pack(fill='both', expand=True)
        frame = ttk.Frame(self.queue_split)
        self.queue_split.add(frame, weight=1)
        columns = ('job', 'priority', 'effective', 'slot', 'state', 'pid', 'progress', 'wait', 'turnaround')
        self.tree = ttk.Treeview(frame, columns=columns, show='headings', height=3, selectmode='browse')
        for column, label, width in zip(columns, ['Job', 'Base', 'Effective', 'Worker', 'State', 'PID', 'Images', 'Wait (s)', 'Turnaround (s)'], [210, 55, 75, 60, 95, 75, 75, 75, 110]):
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
        timeline_frame = ttk.Frame(self.queue_split)
        self.queue_split.add(timeline_frame, weight=2)
        ttk.Label(timeline_frame, text='Live timeline · dots show waiting, bars show execution · elapsed seconds').pack(anchor='w', pady=(6, 3))
        timeline_body = ttk.Frame(timeline_frame)
        timeline_body.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(timeline_body, bg=PANEL, highlightthickness=0, height=175)
        timeline_scroll = ttk.Scrollbar(timeline_body, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=timeline_scroll.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        timeline_scroll.pack(side='right', fill='y')
        self.canvas.bind('<Configure>', lambda event: self._timeline())

    def _build_compare(self, parent):
        ttk.Label(parent, text='Measure concurrency and fairness', style='Title.TLabel').pack(anchor='w', pady=(0, 8))
        ttk.Label(parent, text='Real image batches · repeated runs · results grouped by matching workload and configuration', wraplength=900).pack(anchor='w')
        controls = ttk.Frame(parent)
        controls.pack(fill='x', pady=12)
        self.scenario = tk.StringVar(value='Urgent arrival')
        self.scenario_picker = ttk.Combobox(controls, textvariable=self.scenario, values=['Urgent arrival', 'Concurrency', 'Fairness stream'], state='readonly', width=18)
        self.scenario_picker.pack(side='left', padx=(0, 10))
        ttk.Label(controls, text='Repeats').pack(side='left')
        self.repeats = tk.StringVar(value='3')
        self.repeat_picker = ttk.Spinbox(controls, textvariable=self.repeats, from_=1, to=10, width=4)
        self.repeat_picker.pack(side='left', padx=6)
        self.demo_buttons = []
        for text, command in [('Run selected policy', lambda: self._demo(self.policy.get())), ('Compare all policies', lambda: self._demo(None))]:
            button = ttk.Button(controls, text=text, command=command)
            button.pack(side='left', padx=4)
            self.demo_buttons.append(button)
        ttk.Button(controls, text='Stop experiment', command=self._stop_experiment).pack(side='left', padx=4)
        ttk.Label(parent, text='Urgent arrival: five normal batches plus one urgent job. Concurrency: six equal batches.\nFairness stream: one worker, an older normal job, and ten urgent batches replenished as they start.', wraplength=900, style='Muted.TLabel').pack(anchor='w')
        self.experiment_status = ttk.Label(parent, text=self.history_error or 'Use queue controls to choose workers and aging interval. Fairness stream always uses one worker.', wraplength=900, style='Muted.TLabel')
        self.experiment_status.pack(anchor='w', pady=10)
        columns = ('scenario', 'policy', 'workers', 'aging', 'runs', 'urgent', 'normal', 'wait', 'turnaround', 'throughput', 'workload')
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        self.result_tree = ttk.Treeview(frame, columns=columns, show='headings', height=8)
        for column, label, width in zip(columns, ['Scenario', 'Policy', 'Workers', 'Aging (s)', 'Runs', 'Urgent wait (s)', 'Normal wait (s)', 'Mean wait (s)', 'Turnaround (s)', 'Jobs/s', 'Workload'], [130, 140, 65, 75, 50, 125, 125, 125, 125, 110, 90]):
            self.result_tree.heading(column, text=label)
            self.result_tree.column(column, width=width, minwidth=45, stretch=False)
        vertical = ttk.Scrollbar(frame, orient='vertical', command=self.result_tree.yview)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=self.result_tree.xview)
        self.result_tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.result_tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.result_tree.bind('<<TreeviewSelect>>', self._result_selection)
        ttk.Label(parent, text='Values are mean ± population SD across runs. Separate worker counts and workloads stay separate.', style='Muted.TLabel').pack(anchor='w', pady=8)
        self.run_details = ttk.Label(parent, text='Select a result row to see the latest run and per-job waiting times.', wraplength=900)
        self.run_details.pack(anchor='w', pady=(0, 8))
        ttk.Button(parent, text='Export per-run CSV', command=self._export).pack(anchor='w')
        self._comparison()

    def _configure(self):
        if self.demo_active or self.demo_loading or self.experiment_queue:
            return False
        try:
            self.scheduler.configure(int(self.workers.get()), int(self.capacity.get()), float(self.aging.get()))
            self.status.set('Limits applied. Active jobs finish even if you reduce the worker limit.')
            return True
        except ValueError as error:
            messagebox.showerror('Invalid limits', str(error))
            return False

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
        if self.demo_active or self.demo_loading or self._configure():
            self.running = True

    def _pause(self):
        if self.demo_active or self.demo_loading or self.experiment_queue:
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
        except (ValueError, OSError) as error:
            messagebox.showinfo('Retry', str(error))

    def _cancel(self):
        selection = self.tree.selection()
        if selection:
            self._cancel_job(self.scheduler.get(selection[0]))

    def _cancel_job(self, job):
        accepted = False
        if job.state == 'Queued':
            self.scheduler.cancel(job.id)
            accepted = True
        elif job.state == 'Running' and self.runner.cancel(job.id):
            self.scheduler.cancel(job.id)
            accepted = True
        if accepted and self.demo_active and job in self.demo_active['jobs']:
            self.demo_active['aborted'] = True
            self.experiment_queue.clear()

    def _stop_experiment(self):
        self.experiment_queue.clear()
        if self.demo_loading:
            self.experiment_status.configure(text='Stopping experiment after sample preparation finishes...')
        if self.demo_active:
            self.demo_active['aborted'] = True
            for job in self.demo_active['jobs']:
                self._cancel_job(job)

    def _selection(self, event=None):
        selection = self.tree.selection()
        job = next((j for j in self.scheduler.jobs if selection and j.id == selection[0]), None)
        if job:
            self.details.configure(text=f'{job.name} · {job.error or "Output: " + str(job.output)}\n{job.decision or self.scheduler.explain(job)}')

    def _demo(self, policy):
        if self.runner.alive or self.scheduler.pending() or self.scheduler.active() or self.demo_loading or self.demo_active:
            messagebox.showinfo('Queue busy', 'Finish or cancel the current queue before starting an experiment.')
            return
        if self.history is None:
            messagebox.showerror('History unavailable', self.history_error)
            return
        if not self._configure():
            return
        try:
            repeats = int(self.repeats.get())
            if not 1 <= repeats <= 10:
                raise ValueError('Choose 1 to 10 repeats')
            if self.scheduler.queue_capacity < 6:
                raise ValueError('Experiments require at least six waiting places')
        except ValueError as error:
            messagebox.showerror('Cannot run experiment', str(error))
            return
        policies = list(POLICIES) if policy is None else [policy]
        self.experiment_queue = policies * repeats
        self.experiment_config = dict(scenario=self.scenario.get(),
                                     workers=1 if self.scenario.get() == 'Fairness stream' else self.scheduler.worker_limit,
                                     aging=self.scheduler.aging_interval)
        self.demo_loading = True
        self._demo_controls(False)
        self.experiment_status.configure(text='Preparing reusable photos and hashing experiment inputs...')
        def prepare():
            try:
                paths = prepare_demo(self.data_root / 'demo')
                self.demo_events.put(('ready', paths, fingerprint(paths)))
            except Exception as error:
                self.demo_events.put(('error', str(error)))
        threading.Thread(target=prepare, daemon=True).start()

    def _demo_controls(self, enabled):
        for button in self.demo_buttons:
            button.configure(state='normal' if enabled else 'disabled')
        self.policy_picker.configure(state='readonly' if enabled else 'disabled')
        self.scenario_picker.configure(state='readonly' if enabled else 'disabled')
        self.repeat_picker.configure(state='normal' if enabled else 'disabled')
        self.apply_button.configure(state='normal' if enabled else 'disabled')
        for index, widget in enumerate(self.config_widgets):
            widget.configure(state=('readonly' if index == 0 else 'normal') if enabled else 'disabled')

    def _begin_demo(self, policy):
        config = self.experiment_config
        self.scheduler.configure(worker_limit=config['workers'], aging_interval=config['aging'])
        self.policy.set(policy)
        self.scheduler.set_policy(policy)
        normal, urgent = self.experiment_paths
        output = self.data_root / 'output'
        scenario = config['scenario']
        if scenario == 'Fairness stream':
            jobs = [self.scheduler.enqueue('Initial batch', normal, output, 0),
                    self.scheduler.enqueue('Older normal batch', normal, output, 0)]
        else:
            count = 6 if scenario == 'Concurrency' else 5
            jobs = [self.scheduler.enqueue(f'Photo batch {i+1}', normal, output, 0) for i in range(count)]
        self.demo_active = dict(policy=policy, jobs=jobs, urgent=None, stream_count=0, aborted=False)
        self.running = True
        self.experiment_status.configure(text=f'{scenario} · {policy} · {config["workers"]} worker(s) · {len(self.experiment_queue)} run(s) remain')

    def _advance_arrivals(self):
        demo = self.demo_active
        if demo['aborted'] or demo['jobs'][0].started is None:
            return
        scenario = self.experiment_config['scenario']
        normal, urgent = self.experiment_paths
        if scenario == 'Urgent arrival' and demo['urgent'] is None:
            job = self.scheduler.enqueue('URGENT thumbnail', urgent, self.data_root / 'output', 10)
            demo['urgent'] = job
            demo['jobs'].append(job)
        elif scenario == 'Fairness stream' and demo['stream_count'] < 10:
            # A finite, completion-driven stream keeps one urgent job waiting.
            queued_urgent = any(j.state == 'Queued' and j.name.startswith('Urgent batch') for j in demo['jobs'])
            if not queued_urgent:
                demo['stream_count'] += 1
                job = self.scheduler.enqueue(f'Urgent batch {demo["stream_count"]}', normal, self.data_root / 'output', 3)
                demo['jobs'].append(job)

    def _finish_demo(self):
        demo, config = self.demo_active, self.experiment_config
        if not demo['aborted'] and all(j.state == 'Completed' for j in demo['jobs']):
            try:
                self.history.add(demo['jobs'], demo['policy'], config['workers'], config['aging'], config['scenario'], self.experiment_digest)
                self.comparisons[demo['policy']] = list(demo['jobs'])
                self.experiment_status.configure(text=f'{config["scenario"]} · {demo["policy"]} completed and saved. {len(self.experiment_queue)} run(s) remain.')
            except (OSError, ValueError) as error:
                self.experiment_queue.clear()
                self.experiment_status.configure(text='Cannot save results: ' + str(error))
        else:
            self.experiment_queue.clear()
            self.experiment_status.configure(text='Experiment stopped or failed. Incomplete runs are excluded from results.')
        self.demo_active = None
        self._comparison()
        if self.experiment_queue:
            self._begin_demo(self.experiment_queue.pop(0))
        else:
            self.scheduler.configure(worker_limit=int(self.workers.get()))
            self._demo_controls(True)
            self.running = False

    def _tick(self):
        if self.closed:
            return
        try:
            while True:
                event = self.demo_events.get_nowait()
                if not self.demo_loading:
                    continue
                self.demo_loading = False
                if not self.experiment_queue:
                    self._demo_controls(True)
                    self.experiment_status.configure(text='Experiment preparation cancelled.')
                    continue
                if event[0] == 'ready':
                    self.experiment_paths, self.experiment_digest = event[1:]
                    self._begin_demo(self.experiment_queue.pop(0))
                else:
                    self.experiment_queue.clear()
                    self._demo_controls(True)
                    self.experiment_status.configure(text='Sample preparation failed: ' + event[1])
        except queue.Empty:
            pass
        for event in self.runner.drain():
            job = self.scheduler.get(event['job'])
            if event['type'] == 'progress':
                job.done, job.total = event['done'], event['total']
            elif event['type'] == 'exit':
                self.scheduler.finish(job.id, event['ok'], event['error'], cancelled=event.get('cancelled', False))
                self.status.set(f'{job.name} · {job.state}' + (f' · {job.error}' if job.error else ''))
        if self.demo_active:
            self._advance_arrivals()
            demo = self.demo_active
            arrivals_done = self.experiment_config['scenario'] != 'Fairness stream' or demo['stream_count'] == 10 or demo['aborted']
            if arrivals_done and all(j.finished is not None for j in demo['jobs']):
                self._finish_demo()
        if self.running and not self.demo_loading:
            while (job := self.scheduler.dispatch()) is not None:
                try:
                    self.runner.start(job)
                except OSError as error:
                    self.scheduler.finish(job.id, False, str(error))
        self._refresh()
        self.after_id = self.root.after(100, self._tick)

    def _refresh(self):
        for job in self.scheduler.jobs:
            values = (job.name, job.priority, self.scheduler.effective_priority(job), job.slot or '—', job.state, job.pid or '—', f'{job.done}/{job.total}' if job.total else '—', self._seconds(job.waiting), self._seconds(job.turnaround))
            if self.tree.exists(job.id):
                self.tree.item(job.id, values=values)
            else:
                self.tree.insert('', 'end', iid=job.id, values=values)
        pending = self.scheduler.pending()
        if pending:
            reason = self.scheduler.explain(pending[0])
            self.next_label.configure(text=f'Next → {pending[0].name} · {reason}')
        else:
            self.next_label.configure(text='No pending jobs')
        active = self.scheduler.active()
        slots = '   |   '.join(f'W{j.slot}: {j.name[:20]} · PID {j.pid or "starting"} · {j.done}/{j.total or "?"}' for j in active)
        self.worker_label.configure(text=f'Workers {len(active)}/{self.scheduler.worker_limit} · Waiting {len(pending)}/{self.scheduler.queue_capacity}\n' + (slots or 'All workers idle'))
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
            color = RED if job.state in ('Failed', 'Cancelled') else GOLD if job.priority > 0 else GREEN if job.state == 'Completed' else BLUE
            canvas.create_text(8, y + 8, text=f'{job.name[:20]} · W{job.slot or "—"}', anchor='w', fill=TEXT, font=('Helvetica', 10))
            waiting_end = job.started if job.started is not None else job.finished if job.finished is not None else now
            canvas.create_line(x(job.submitted), y + 8, x(waiting_end), y + 8, fill=MUTED, dash=(3, 3), width=2)
            if job.started is not None:
                canvas.create_rectangle(x(job.started), y, max(x(job.started) + 2, x(job.finished or now)), y + 16, fill=color, outline='')
        canvas.configure(scrollregion=(0, 0, width, top + max(1, len(jobs)) * step + 10))

    def _comparison(self):
        self.result_tree.delete(*self.result_tree.get_children())
        self.result_groups = self.history.groups() if self.history else []
        for index, group in enumerate(self.result_groups):
            def metric(name):
                value = group[name]
                return '—' if value is None else f'{value:.2f} ± {group[name + "_sd"]:.2f}'
            values = (group['scenario'], group['policy'], group['workers'], group['aging_interval'] or '—', group['runs'], metric('urgent_wait'), metric('ordinary_wait'), metric('waiting'), metric('turnaround'), metric('throughput'), group['fingerprint'][:8])
            self.result_tree.insert('', 'end', iid=str(index), values=values)

    def _result_selection(self, event=None):
        selection = self.result_tree.selection()
        if not selection or not self.history:
            return
        group = self.result_groups[int(selection[0])]
        records = [r for r in self.history.records if r['scenario'] == group['scenario'] and r['fingerprint'] == group['fingerprint'] and r['policy'] == group['policy'] and r['workers'] == group['workers'] and (r['policy'] != 'Priority + aging' or r['aging_interval'] == group['aging_interval'])]
        latest = records[-1]
        jobs = sorted(latest.get('jobs', []), key=lambda j: j['start'])
        details = ' · '.join(f'{j["name"]} (W{j["slot"]}, wait {j["wait"]:.2f}s)' for j in jobs)
        self.run_details.configure(text='Latest run ' + latest['timestamp'][:19] + '\n' + details)

    def _export(self):
        if not self.history or not self.history.records:
            messagebox.showinfo('No results', 'Complete an experiment before exporting.')
            return
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension='.csv', initialfile='workbench-results.csv', filetypes=[('CSV', '*.csv')])
        if path:
            try:
                self.history.export(path)
                self.status.set('Exported per-run measurements to ' + path)
            except OSError as error:
                messagebox.showerror('Cannot export', str(error))

    def close(self):
        self.closed = True
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.runner.close()
        for job in self.scheduler.jobs:
            if job.state in ('Running', 'Queued', 'Cancelling'):
                job.state = 'Cancelled'
                job.finished = time.monotonic()
        self.root.destroy()
