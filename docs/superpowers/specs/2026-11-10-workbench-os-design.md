# WorkBench OS

This document records the initial single-worker version. The approved current scope is in [Concurrent WorkBench](2026-12-13-concurrent-workbench-design.md).

WorkBench OS is a standalone CSE323 desktop app for scheduling, running, and observing local image processing jobs. Each job converts a batch of photos into thumbnails in a separate output folder.

## First version

- Choose source and output folders, enter a priority, and queue a job. A demo preset queues five ordinary batches and submits one urgent thumbnail job after the first batch starts.
- Run one child process at a time. Support first come, first served (FCFS) and nonpreemptive priority scheduling. Resolve equal priorities by submission order. Changing the policy reorders pending jobs. The running job finishes normally.
- Show each job's state, PID while running, image progress, and result or error. Record submission, start, and finish times from a monotonic clock. Waiting time is start minus submission. Turnaround is finish minus submission.
- Retain failed jobs in the session history. A retry creates a new queue entry and preserves the previous result. Source files remain intact.

## Visualization

- Live queue shows the next job and why it is next.
- A Gantt-style timeline places each job on its own row. A thin line marks time spent waiting, a solid bar shows execution, and labels identify urgent, completed, and failed jobs. A shared elapsed-time axis lets viewers compare jobs.
- A comparison view places completed FCFS and priority runs of the same preset side by side. Show urgent-job waiting time and average waiting and turnaround times. Actual elapsed times vary by machine. The demo validates execution order and reports measured times.
- The live demo uses real image files. Synthetic examples are reserved for deterministic scheduler checks.

## Implementation and verification

Use Python for the desktop app and worker process. The UI submits jobs to the scheduler. The runner launches a child process with a fixed image-processing entry point, receives progress messages, and reports its exit status. Only the UI thread updates the interface. The scheduling rules are independent of the UI and the worker.

Verify both policies on a controlled queue, verify that a running job is not interrupted by an urgent arrival, and run an end-to-end batch that produces readable thumbnails. Trigger a worker failure and verify that the job history and retry reflect both attempts.

Parallel workers, CPU and RAM charts, and priority aging are follow-up features after the first demo works.

## Additional project criteria from supplied class notes

Recorded December 13, 2026 from `/Users/kansmode/Downloads/IMG_6844.HEIC`. These handwritten notes are supplied reference material. Their project section is interpreted as follows:

- Emphasize optimization over feature count.
- Use system calls.
- Prioritize a distinctive project idea.
- Prepare a 4–5 page report focused on challenges and their solutions.
- Explain the distinctive contribution in the demonstration video.

### Application to WorkBench

The project question is how queue policy affects the responsiveness of an urgent image-processing job while normal batches are already waiting. The live queue, process IDs, progress, and execution timelines explain each scheduling decision. The measured comparison shows both urgent-job waiting time and aggregate waiting and turnaround times, including costs imposed on ordinary jobs. An improvement in urgent responsiveness does not imply an improvement in every metric.

The current implementation uses Python OS-facing APIs for child creation (`subprocess.Popen`), pipe-based progress communication (`subprocess.PIPE`), process reaping (`Popen.wait`), and termination (`Popen.terminate` and `Popen.kill`). Image reads, writes and renames also reach the filesystem through operating-system APIs. The report must distinguish the Python API from the underlying platform-dependent system calls. Exact syscall names or traces should only be included after verification on the demonstration platform. The note does not establish whether direct C/POSIX calls are required.

The proposed distinctive contribution is an explainable experiment on real image batches, with live waiting/execution timelines and measured effects on urgent and ordinary jobs. This is a project-specific contribution, not a claim that job schedulers are globally novel.

### Remaining evidence and submission work

- Repeat the same preset under each policy and record variability before making quantitative optimization claims. The current GUI holds the latest completed run for each policy, rather than aggregated repeated-run results.
- Organize the 4–5 page report around actual implementation challenges, including responsive GUI updates, safe process lifecycle handling, consistent timing, and preserving retry history. For each challenge explain the problem, implementation response, and observed result.
- In the video, explain the project question, show the real child PID and generated thumbnails, demonstrate both policies, and discuss the measured trade-off and distinctive contribution.

These criteria update project framing and submission requirements. Repeated-run aggregation and submission artifacts are outstanding work.
