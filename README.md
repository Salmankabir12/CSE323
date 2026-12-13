# WorkBench OS

A CSE323 desktop job manager that turns photo batches into thumbnails using real child processes. It compares first come, first served (FCFS) and nonpreemptive priority scheduling through a live queue, measured timings, and a Gantt timeline.

## Run

Python 3.11 or later with Tk is required. Use a Python installer from python.org on macOS or Windows. On Linux install your distribution's Python Tk package.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

On Windows use `.venv\Scripts\python` instead of `.venv/bin/python`. Once the environment is installed, macOS users can double-click `run.command`.

This checkout already has a local environment created with Python 3.13. The Homebrew Python on this machine lacks Tk, so use `.venv/bin/python` to start it.

## Try the experiment

1. Open Scheduling experiment and click Run FCFS experiment. First use generates 32 real patterned JPEGs and a separate one-image urgent batch under `data/demo/`.
2. Open Queue & live timeline to watch real worker PIDs, image counts, waiting lines and execution bars. The urgent job is submitted on the next UI poll after the first worker launches. Its actual arrival is recorded.
3. After completion, run the Priority experiment. The same source images are processed. Under FCFS the urgent job starts sixth. Under Priority it starts second. The first worker always finishes before another starts.
4. Compare execution orders, urgent wait, average wait and average turnaround in Scheduling experiment. All times are measured, and performance varies with machine load, caching, and worker startup overhead. Timeline axes are scaled to each run and labeled in seconds.

Demo source data is reused. Each job attempt has its own output folder under `data/output/`. Results remain on disk. Queue history and comparison results last for the current session.

## Process your own photos

Choose a source folder, an output root outside that source, a name, and an integer priority. Higher values run first under Priority. Click Add batch, then Start queue. Only supported images directly inside that folder are included (JPEG, PNG, WEBP, BMP, TIFF). Outputs are PNG thumbnails bounded by 320 × 320 pixels with orientation corrected. Originals remain intact.

Pause dispatch lets the current job finish while pending jobs wait. Changing policy reorders pending jobs immediately. Select a job to see its output path or error. A failed job can be retried as a new attempt. Fix a corrupt source file before retrying. A failed batch may have some completed thumbnails in its own output folder. The app retains its error and original history row.

Closing the app terminates and reaps its active child. The next session begins with an empty queue. The application schedules whole jobs at the application level. The operating system schedules CPU time for each child process.

## Visuals

- Pending queue names the next job and explains the scheduling decision.
- Timeline uses dotted waiting lines, execution bars, elapsed seconds, and job names. Gold bars identify positive-priority jobs, green bars identify completed ordinary jobs, and red bars identify failures. State is also shown as text in the job table.
- Comparison places measured FCFS and Priority results and execution order side by side.

## Checks

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/gui_smoke.py
```

The second check opens a real Tk window, runs both experiments, verifies image outputs, triggers and retries a corrupt-image failure, and closes the app. It needs a desktop session. Add `--preview` to keep the verified window open for inspection.

## Source map

- `workbench/core.py` owns jobs, stable scheduling and monotonic timing.
- `workbench/worker.py` converts images and emits JSON progress.
- `workbench/runner.py` launches one child and reaps it from a reader thread.
- `workbench/demo.py` prepares reusable local sample photos.
- `workbench/ui.py` owns Tk, dispatch, visualizations and comparisons.

The main thread owns scheduling state. The reader thread communicates through a thread-safe queue and never updates Tk widgets. The included version uses one worker. Parallel workers and priority aging are future extensions.
