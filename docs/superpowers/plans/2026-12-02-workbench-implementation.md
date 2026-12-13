# WorkBench OS Implementation Plan

> Execute inline using executing-plans. The user approved implementation on December 2.

**Goal:** Deliver the approved Python desktop app, including real image workers and measured scheduling visualizations.

**Architecture:** The Tk main thread owns the scheduler state. A runner thread manages one subprocess, sends JSON progress and exit events through a thread-safe queue, and never touches widgets. The child uses Pillow to produce thumbnails in a distinct directory for each attempt.

**Tech stack:** Python, Tk/ttk, subprocess, threading, queue, Pillow, unittest.

## Files and tasks

- [x] Write tests in tests/test_core.py for FCFS, stable priority order, arrival during execution, timings, failed-job retry, worker output, malformed images, and clean shutdown. Run `python -m unittest discover -s tests -v` and observe missing functionality.
- [x] Implement workbench/core.py with Job, Scheduler, enqueue, ordered pending jobs, next-job dispatch, completion, and retry. Higher numeric priority wins. Inject the clock for deterministic tests. Model queued/running/completed/failed/cancelled explicitly. Retry preserves history and uses a separate output directory.
- [x] Implement workbench/worker.py with a fixed JSON-lines progress protocol, Pillow thumbnail conversion, and nonzero exit on any invalid file. Implement workbench/runner.py to launch that entry point, drain output in a reader thread, and report process exit after reaping. Closing the app terminates and reaps its child.
- [x] Implement workbench/demo.py to generate real sample photos off the UI thread. Five equal normal batches and one urgent small batch use identical inputs under both policies. Submit urgent work after the first job starts, keeping its actual timestamp.
- [x] Implement workbench/ui.py and main.py. Add source/output browsing, priority, queue, execution controls, failure/retry, a responsive scrollable Gantt canvas, completed-run comparisons, and local demo controls. Only completed preset runs with fixed policy are eligible for comparison. Display real measured values and job output locations.
- [x] Add requirements.txt, a portable launcher, and README.md describing installation, run, demo and interpretation. Provide a clear missing-Tk message.
- [x] Run the full tests and exercise the GUI with the sample workload. Check outputs can reopen, urgent jobs move ahead only under priority, queue changes preserve running jobs, and app close leaves no child running. Report actual verification and any UI limitations.

## Review

No Git checkout exists in the supplied destination, so there is no worktree or branch to isolate. All implementation belongs in the existing standalone workbench-os directory. Use a Tk-enabled Python for launch. The bundled runtime is available for verification.

## Verification outcome

Eight core/worker regression checks passed. Desktop integration ran both real policies, confirmed urgent position six versus two, reopened outputs, and verified a corrupt-file retry. Independent code review found no material lifecycle or scheduling defect. Controls were split into two rows and the table received horizontal scrolling to address the review concern about narrow windows. Computer Use permission was unavailable, so screenshot-based visual inspection remains unverified.
