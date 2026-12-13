# Concurrent WorkBench Implementation Plan

The user approved the expanded scope on December 13. Execute with the Superpowers implementation workflow and regression checks. The directory is standalone and has no Git checkout.

## Design decisions

- Scheduler owns state on Tk's main thread. Worker limit is 1, 2, or 4. Capacity counts pending jobs only, default 12. A full queue rejects a submission with a visible message without blocking Tk. Queued cancellations release capacity.
- Three policies: FCFS, Priority, Priority + aging. Base priority is bounded -100..100. Aging adds one point for each configured interval spent queued. Older submissions win ties. Aging is unbounded, with finite job duration and bounded incoming base priority as fairness assumptions.
- Dispatcher fills free slots. Reducing worker limit lets existing jobs finish before launching more. Running cancellation is a two-phase Cancelling -> Cancelled transition only after child exit, preserving slot accounting and output isolation.
- Multiple Runner children each have a pipe-reader thread. Only queue events cross to Tk. Shutdown terminates, reaps, joins all children. Cancellation must not block Tk. Retrying a cancelled or failed job creates a new attempt.
- Repeated experiments record policy, worker count, aging interval, scenario and a content fingerprint. Aggregate only matching configurations/workloads. Store per-run waiting, normal-job waiting, turnaround, throughput, urgent wait where applicable, run count and variability. Preserve per-job results and CSV export across sessions.
- Three experiment scenarios: urgent arrival (existing five batches + one urgent), concurrency (six equal batches), and fairness (one long-lived waiting job plus a finite stream of urgent batches). Real image conversion, no sleeps used as fake work. Fairness uses one worker and expedited aging for a visible demonstration. Observed behavior and measured timings are reported without promising all metrics improve.
- Visuals: effective priority and next-choice explanation, capacity and active-slot status, PID/progress/slot list, waiting/execution timeline, repeated-result table and selected-run details.

## Tasks

- [ ] Add regression cases for capacity, worker limits, dynamic aging, stable ties and cancellation. Observe failures, implement core state and verify.
- [ ] Extend runner independently with real concurrent-child tests, targeted cancel and multi-child shutdown. Preserve start/drain/alive/close callers.
- [ ] Add experiment bookkeeping, matching workload fingerprints, aggregates and persistent JSON/CSV export with round-trip tests.
- [ ] Integrate controls, worker visualization, safe dispatch/cancel, bounded queue messages, three experiment scenarios and repeated comparisons into Tk.
- [ ] Run full core tests and desktop integration across policies and worker limits, queue saturation, cancellation/retry, failures, shutdown and report export. Review requirements and update README and spec with exact behavior and limits.
