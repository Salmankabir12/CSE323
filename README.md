# WorkBench OS

**Concurrent batch processing with fair scheduling** — a CSE323 desktop project.

WorkBench converts real photo batches into thumbnails using child processes. It makes queue policy, bounded admission, process communication, concurrency and lifecycle handling visible through live worker status and waiting/execution timelines.

## Start

Python 3.11+ with Tk and Pillow is required. On macOS or Windows, the python.org installer includes Tk. On Linux, install the distribution's Python Tk package.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

On Windows use `.venv\Scripts\python` in place of `.venv/bin/python`. On this Mac the local `.venv` uses Python 3.13 with Tk. Double-click `run.command` after setup. Source lives in `/Users/kansmode/Dev/CSE323`.

## Queue and controls

1. Choose a source folder, an output folder outside the source, a name, and base priority from -100 to 100. Higher numbers run first under priority policies.
2. Set **Workers** to 1, 2, or 4, enter **Waiting capacity**, and choose an **Aging interval** in seconds. Click **Apply limits**.
3. Add batches and click **Start queue**. A full waiting queue rejects further submissions with feedback. Submit again after a place opens. Waiting capacity counts queued jobs only, so running jobs release waiting capacity.
4. **Pause dispatch** lets active jobs finish while pending jobs wait. Reducing the worker limit also lets active jobs finish before launching more.
5. Select a queued/running job and click **Cancel selected**. Running cancellation first enters Cancelling and keeps its worker slot reserved until the child exits. Other children continue. **Retry selected** creates a new attempt for a failed or cancelled job and preserves the original row.

Supported source files directly inside the selected folder are JPEG, PNG, WEBP, BMP and TIFF. Each attempt owns a unique output directory. PNG thumbnails fit within 320 × 320 pixels with orientation corrected. Originals stay intact. A failed or cancelled attempt may retain successfully converted thumbnails in its own output directory.

## Policies

- **FCFS** chooses the earliest queued submission.
- **Priority** chooses the highest base priority, breaking ties by submission order.
- **Priority + aging** adds one priority point for every aging interval spent waiting. Effective priority is unbounded while base priorities are bounded. The score freezes at dispatch. With finite job durations and bounded incoming priorities, aging gives older work a chance to outrank newer urgent jobs.

Policies act at dispatch boundaries and do not preempt a running job. Changing policy reorders waiting work. WorkBench schedules whole jobs at application level. The operating system schedules each child on the CPU. Worker count bounds simultaneous child jobs, rather than enforcing CPU or RAM quotas.

## Visualization

- The queue shows base/effective priority, worker number, PID, progress, state and measured timings.
- The next-job line explains the dispatch rule. Select a job for its captured dispatch decision and output/error details.
- Worker status shows active slots and waiting-capacity usage.
- Drag the divider between the queue and timeline to resize their panels. The scrollable timeline uses dotted lines for waiting and bars for execution. Rows have job and worker labels. States are also shown as text in the table.

## Experiments and results

Set the worker limit and aging interval on the queue tab. Open **Experiments & results**, choose a scenario and repeats (1–10), then run the selected policy or compare all three. When comparing all policies, their runs alternate across repeats. Scheduling settings and manual submissions are locked for the experiment.

- **Urgent arrival** queues five normal 32-image batches. A one-image urgent batch is admitted on the next UI poll after the first worker starts. With one worker it starts sixth under FCFS and next under Priority.
- **Concurrency** queues six identical 32-image batches. Run with one, two and four workers to compare throughput and turnaround. Higher concurrency may or may not improve performance on a given machine.
- **Fairness stream** uses one worker, an initial batch and an older normal batch. Ten urgent batches are replenished one at a time as the previous urgent batch starts. Set aging to **0.25 seconds** for a visible short experiment, then compare Priority and Priority + aging. This finite, completion-driven stream demonstrates prolonged waiting and the effect of aging. It does not establish infinite starvation, and arrival wall-clock times vary between policies.

Sample JPEGs are generated locally once in `data/demo/`, and results go into distinct attempt directories under `data/output/`. No synthetic wait is used as processing work. Startup, image conversion and filesystem time are included in measured elapsed time.

Results persist in `data/experiments.json`. Only fully successful experiment runs are recorded. Groups match on scenario, source-content fingerprint, policy, worker count and aging interval where relevant. They show run count, mean and population standard deviation for urgent-job wait, ordinary-job wait, all-job wait, turnaround and jobs per second. In the fairness stream, the initial batch is included among ordinary jobs. Select a group for the latest run's per-job waiting times and dispatch order. **Export per-run CSV** exports summary measurements, including configuration and workload fingerprint.

Results depend on machine load, caching and workload size. Compare equivalent workloads and discuss the effect on ordinary jobs as well as urgent jobs. The experiment generator and thumbnail transform are fixed for the included scenarios. Queue/job history lasts for the current app session. Experiment summaries and completed image outputs survive restarts.

**Stop experiment** cancels its queued/running jobs and excludes the incomplete run. If sample generation is already in progress, it finishes that local preparation before allowing another experiment. Closing WorkBench stops and reaps all active children. A malformed saved history is reported and preserved for inspection, and new experiments remain disabled until that file is repaired or moved aside.

## Verification

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/gui_smoke.py
```

Core checks cover bounded capacity, stable policy decisions, aging, worker limits, cancellation accounting, real image conversion, subprocess races and shutdown, and result persistence/export. The GUI regression needs a desktop session. It runs all three scenarios, checks actual concurrency at every supported worker count, verifies retries and cancellation, exports/reloads history, and closes with four real children active. Add `--preview` to keep the final verified window open.

## Source map

- `workbench/core.py` owns scheduling and lifecycle state on the UI thread.
- `workbench/runner.py` owns concurrent child processes, cancellation and reaping.
- `workbench/worker.py` converts images and publishes JSON progress over a pipe.
- `workbench/experiments.py` groups, persists and exports measured results.
- `workbench/demo.py` creates reusable sample photos.
- `workbench/ui.py` connects controls, dispatch, visualizations and experiment orchestration.

Reader threads communicate through a thread-safe queue and never update Tk. Cancellation helpers keep termination waits off the UI thread. Shutdown joins those helpers and readers. Python process/filesystem APIs invoke the platform's OS services. Direct C/POSIX calls are outside the current implementation.
