# AppWatch for macOS

The user approved replacing the previous project completely in /Users/kansmode/Dev/CSE323 and on the existing public CSE323 GitHub repository. Keep the Git repository, replace its working contents, and use a normal replacement commit.

## Approved behavior

A macOS desktop application launches a bundled visible sample app, displays its PID and actual CPU/RSS measurements, suspends and resumes it, detects crashes, and starts a fresh instance under an explicit recovery policy. Recovery uses increasing delays and a total restart budget per manual launch. Normal exit and deliberate Stop do not trigger recovery. Turning recovery off cancels pending recovery. A crash-loop demo shows the limit reached state. Event history and CSV export explain actions and outcomes.

The sample app has a visible counter, actual arithmetic CPU work, controls for load and deliberate crash, and JSON heartbeat/control communication over pipes. A headless mode supports real subprocess regression checks. An optional selected Python script can be supervised for exit/resource use, with demo-specific controls disabled. All child control is restricted to the process AppWatch launched.

## Architecture

- appwatch/policy.py holds validated policy settings and restart-budget accounting.
- appwatch/supervisor.py owns process lifecycle on a dedicated thread, polls psutil and process exit, and sends snapshots/events to the UI. Pipe reads use a reader thread and bounded message queue. Stop resumes suspended children before terminating and escalates to kill after a timeout. Close reaps children and joins lifecycle readers.
- appwatch/demo.py implements the separate Tk demo and headless test entry point.
- appwatch/ui.py implements monitoring charts, controls, recovery policy, history and export. Tk only updates widgets on its own thread.
- appwatch/history.py persists semantic lifecycle events to JSONL and exports CSV. Log data stays local and ignored by Git.

## Implementation checks

- [x] Write and run failing tests for normal exit vs crash, intentional stop, restart delay/backoff and exhausted budget.
- [x] Implement policy and event history. Verify history serialization/export.
- [x] Implement the sample and supervisor. Verify real child launch, IPC, load, suspend/resume, crash/restart with a new PID, restart circuit breaker, disabled recovery and cleanup.
- [x] Build the Mac UI and both launchers, then verify actual GUI controls, charts, demo window and minimum-size layout.
- [x] Review, run fresh checks, ensure previous-project files are absent, commit and push the replacement. Start the AppWatch report afterward.

## Verification results

15 policy, history, UI-controller and real-process tests passed. The Mac GUI sequence verified a visible demo, real resource charts, load, suspend/resume, new-PID recovery, bounded crash-loop recovery, CSV/history reload and suspended-child cleanup. Process control is limited to the directly launched application. The report remains local under report/ while its date and Drive link are pending.
