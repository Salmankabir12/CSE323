# AppWatch for macOS

**Application Monitor and Recovery Manager** — CSE323 Operating Systems project.

AppWatch launches an application, shows its real PID, CPU usage and resident memory, and lets you suspend, resume and stop it. When automatic recovery is enabled, a crash starts a fresh process after a visible delay. A restart budget prevents a repeatedly failing program from restarting forever.

## Run on your Mac

The project requires Python 3.11 or later with Tk, plus psutil. The Python installer from python.org includes Tk on macOS. This checkout's `.venv` is set up with Python 3.13.

Open **run.command**, or run:

```sh
cd /Users/kansmode/Dev/CSE323
.venv/bin/python main.py
```

For a fresh checkout, open **setup.command** with a Tk-enabled `python3` on your PATH, or use:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

## What you can show

### 1. Launch and monitor

Click **Launch demo**. A separate window opens with a visible counter and its PID. AppWatch shows that same PID, actual CPU usage, RSS memory and a heartbeat. Each graph displays up to 60 seconds of process samples. CPU at 100% means roughly one logical core.

### 2. Generate actual CPU work

Click **Start CPU load** in AppWatch or the demo window. An arithmetic worker thread runs inside the demo process and the CPU graph rises. Click **Stop CPU load** to stop that workload. Metrics are measured with psutil.

### 3. Suspend and resume

Click **Suspend**. The entire demo process pauses, so the visible counter and its heartbeat freeze. The heartbeat age increases while it is suspended. Click **Resume** to continue. Recovery responds to process exit, rather than a suspended or slow heartbeat.

### 4. Crash and recover

Enable **Automatic recovery**. Set a restart limit and initial delay, then click **Apply policy**. Click **Crash demo**, or use the demo window's **Crash in 2 seconds** button. The demo exits with code 42. AppWatch records the exit, shows a recovery countdown, and starts a new instance with a new PID and counter. Restart delays double after each attempt up to 30 seconds. A manual launch begins a fresh recovery budget.

### 5. Show the restart limit

Stop the current application, enable **Crash-loop demo**, and launch again. Every fresh demo instance exits after two seconds. AppWatch retries according to the policy, then displays **Limit reached** and stops automatic launches. The initial launch is separate from the configured number of recovery attempts.

### 6. Show the evidence

Open **Event history** to show launches, commands, exits, recovery decisions and the limit event. Select an event for full details. Export it as CSV. Lifecycle history is saved locally in `data/events.jsonl`. Resource charts are session-local. Local data and the Python environment are excluded from Git.

## Behavior that matters

- A deliberate **Stop application** suppresses recovery, including a queued recovery countdown.
- Closing the demo window normally produces exit code 0 and stays closed.
- Disabling automatic recovery cancels a pending recovery.
- Stop resumes a suspended child before sending termination. The supervisor escalates to kill after two seconds if the child does not exit.
- Recovery starts a fresh process. Application memory and the demo counter start again.
- **Launch Python script** supervises a selected `.py` file using the same Python interpreter and inherits AppWatch's working directory. Only run a script you intend to execute. Script resource use, exit status, suspend/resume and recovery are supported. Demo load/crash buttons apply to the bundled demo.
- AppWatch owns and controls its directly launched process. Scripts that launch additional processes are outside the demonstrated supervision scope. Use single-process scripts for this project demo.
- The recovery budget applies per manual launch. Updating a policy does not silently reset used attempts. Launch manually again after a limit is reached.

## A 4–5 minute recording

1. **0:00–0:30** Introduce the problem of programs crashing and explain AppWatch's purpose.
2. **0:30–1:15** Launch the demo and identify its PID, counter, CPU and memory.
3. **1:15–2:00** Generate CPU load, then suspend and resume. Show the counter freezing and continuing.
4. **2:00–3:00** Enable recovery, trigger a crash, and show the new PID and reset counter.
5. **3:00–4:00** Run crash-loop mode with a small restart budget and show Limit reached.
6. **4:00–4:45** Show the event history and explain process creation, signals, pipes, threads and safe cleanup.

## Operating Systems mechanisms

- **Process creation and lifecycle** use `subprocess.Popen`, PID tracking, exit status and process reaping.
- **Signals** implement suspend, resume, terminate and kill through psutil and subprocess APIs on macOS.
- **IPC pipes** carry JSON commands to the demo and heartbeats/events back to the supervisor.
- **Threads and synchronization** separate lifecycle ownership, pipe reading and Tk updates. Bounded queues deliver messages, and a lock protects published snapshots/history.
- **Resource observation** samples actual per-process CPU and resident memory.
- **Recovery policy** provides exponential backoff and a bounded restart budget.

These Python APIs use macOS operating-system services. The project does not replace the macOS kernel scheduler.

## Verification

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/gui_smoke.py
```

The first command tests policy decisions and real headless subprocess behavior. The second needs a Mac desktop session and opens the real demo. It verifies launch, actual CPU load, suspend/resume, recovery with a new PID, restart limits, crash-loop mode, chart layout, history/CSV and cleanup of a suspended process.

## Source map

- `main.py` starts the Mac desktop app.
- `appwatch/ui.py` implements the dashboard, charts, controls and history.
- `appwatch/supervisor.py` owns process lifecycle on a background controller thread.
- `appwatch/demo.py` implements the visible demo and its headless test mode.
- `appwatch/policy.py` validates recovery settings and accounts for attempts.
- `appwatch/history.py` saves semantic events and exports CSV.

## Project status

This repository contains AppWatch. Its report will document the current AppWatch implementation and observed verification results. Source and project changes are published at [Salmankabir12/CSE323](https://github.com/Salmankabir12/CSE323).
