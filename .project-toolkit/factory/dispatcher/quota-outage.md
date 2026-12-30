# Quota outage state

Apply the [factory protocol's quota outage rule](../protocol.md#quota-outage-mode)
before dispatcher step 2 in live cycles and re-evaluate as final outcomes
arrive. Keep the last two cycles' launch, nudge and train grant run IDs and outcomes in
`dispatch_cycles`. Check T3 run status and activity before classifying a
failure. Require at least one of those actions in each cycle. An empty cycle
or a run with an unknown outcome supplies no outage evidence. Check the
failure type before applying the normal stall rule. Workers with a
never-started nudge keep their slots and may supply another nudge result in
the next cycle while the runner tests for an outage. A cleared `stall_nudge`
entry does not erase the failure from `dispatch_cycles`.

When the rule triggers, persist `quota_outage` with the entry time, parked
worker IDs, and canary run ID when available. Keep parked workers in
`active_workers`. Choose the first parked worker in the ledger's existing
order and record each cycle's canary request and returned run ID. Every
outage cycle checks prior canary runs for a non-null `startedAt` before
handling workers. Send at most one canary when none has started. A failed
canary leaves the workers parked. A started canary ends the outage and counts
as its worker's recovery resume. Persist a stable `t3_thread_send` request ID
before nudging each worker still parked. Reuse it if a
reply or write is lost, and record the confirmed run ID before advancing to
the next worker. Use the same rule for the per-cycle canary request. After all
recovery nudges are confirmed, run the [dispatch guard](dispatcher.md#dispatch-guard)
while `quota_outage` is still set, then clear the outage and old failure evidence
before normal dispatch. Skip ordinary stall nudges for workers resumed in
this cycle. Observe-only cycles never enter outage mode or send
canaries.

While `quota_outage` is set, keep any `pending_launch` untouched. It still
uses a worker slot and its issue is ineligible for new picks. The canary and
recovery nudges, with their configure calls, are the only T3 worker mutations in this mode. Replay the
pending launch only after the outage has cleared and worker recovery has
finished.

In the same state PATCH that records an outage entry or recovery, add its
report to `quota_reports` with a unique transition ID and evidence link.
Include the ID in the final report line. Before repeating a pending report,
check the dispatcher task thread for a completed final message with that ID. Remove
confirmed reports from the outbox. If the message history cannot be verified,
keep the report pending until a later cycle can confirm it.
