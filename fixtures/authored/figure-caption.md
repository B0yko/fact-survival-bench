# Queue latency after the move to replicas

We moved the queue from a single primary to three replicas in October. The chart below compares the two weeks before and after the move.

## Before and after

![Line chart of request latency before and after the move to replicas](/img/latency-oct.png)

Median latency 212 ms before, 148 ms after; p99 latency 1,940 ms before, 610 ms after. Error rate 0.42% before, 0.07% after.

## About these numbers

All figures on this page were measured by our own team on production hardware, with the methods described in the linked notes, and they are updated whenever a release changes them.

If a number here disagrees with a number in a release note, the release note is older: this page is regenerated from the same data on every release, and the archive keeps every earlier version.

Questions about a figure go to the issue tracker, where each answer links the measurement it comes from, so anyone can check it against the raw data without asking us first.
