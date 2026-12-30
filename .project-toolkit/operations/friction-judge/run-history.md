# Run history

How the Actions collector of the [friction judge](README.md) reads the runs of a
workflow, and when it does not rate one.

## The window

The collector reads run history newest first, 100 runs a page. It stops once a
page reaches back more than one day before the window start, or after 10 pages.
A run belongs to the window by its completion time (`updated_at`), so a run that
finishes after the window end counts in the next cycle, once. The collector
finds failing workflows from `failure` and `timed_out` runs together. It does
not read a run created more than one day before the window start, for example
one that waits days for an environment approval.

## Repeated reads

GitHub can leave runs out of a list and still report success. The judge reads
the history of a workflow 3 to 6 times. It takes a read only when two reads hold
every run since the window start that any read returned. A read that reaches the
10-page cap without a gap ends this at once, because the collector does not rate
that workflow. The search for failing workflows is read once.

## Incomplete history

A missed failure lowers a failure rate, and a missed success raises it. So the
collector does not rate a workflow whose history is incomplete:

- the 10-page cap stopped the read,
- repeated reads did not agree, or
- a read run stayed open more than one day.

The source state then reads `ok (incomplete history: ...)` and names each one.
An open issue keeps its count when the reads do not agree.
