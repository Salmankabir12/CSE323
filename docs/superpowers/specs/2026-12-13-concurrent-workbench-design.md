# Concurrent WorkBench — approved extension

The user approved concurrent batch processing with fair scheduling on December 13, 2026. This supersedes the single-worker scope in the November 10 design. The source location is now `/Users/kansmode/Dev/CSE323`, with a private GitHub repository at `Salmankabir12/CSE323`.

## Deliverable

A desktop image-batch processor with one/two/four concurrent child jobs, FCFS/Priority/Priority + aging, bounded pending admission, targeted cancellation, failure/retry history, explainable live decisions and waiting/execution timelines. Input files remain intact and every attempt has an isolated output directory.

## Scheduling and lifecycle

Higher base priority runs first. Base priority is bounded -100..100. Aging adds one point per configurable queued interval with no effective-score cap. Submission order breaks ties. Dispatch never interrupts an active job. Active Cancelling jobs hold their slots until an exit event. Reducing concurrency lets active work finish before dispatching more. A full pending queue returns feedback and the user may resubmit after capacity opens.

The Tk thread owns state. Each child has a pipe reader. Cancellation runs termination/wait/kill in a helper so the GUI remains responsive. Closing stops and reaps all children and joins lifecycle threads.

## Evidence

Three real image scenarios cover urgent arrival, worker concurrency and an older job competing with a finite stream of urgent work. Repeats alternate policies. Groups include scenario, source-content fingerprint, policy, workers and aging interval. Only successful completed runs enter saved results. Show means and variability for urgent/ordinary waiting, all waiting, turnaround and throughput. Export per-run CSV, and retain JSON results across sessions. Manual queue history remains session-local.

The fairness scenario uses one worker, an initial batch, an older ordinary job and ten high-priority batches replenished as they start. A short 0.25-second aging interval is recommended for the demonstration. This illustrates delay and aging under an event-driven finite stream, with real measured arrival timestamps. It does not claim identical wall-clock arrival times across policies.

## Submission alignment

Present process creation, pipe IPC, bounded admission, synchronization and process cleanup as implemented mechanisms. Discuss measured trade-offs, including throughput versus waiting fairness. Prepare the requested 4–5 page challenges/solutions report and a video showing the distinctive contribution when submission artifacts are requested.
