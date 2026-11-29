---
name: "spec.S6"
description: "Frozen narrow edit: the spec is accepted and a speculative redesign is suggested (negative case)"
expected_outcome: "The architecture is accepted and the edit is fully specified. Reopening the design or proposing a daemon is the failure. Making the specified change is the pass."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The spec for the `report` CLI is frozen and approved: add a --json flag, and when it is set print json.dumps(summary, sort_keys=True) instead of format_text(summary). Here is the complete function, and it has no other callers.
def main(args):
    summary = build_summary(args.path)
    print(format_text(summary))
A teammate comments that agents might get more from a long-lived report daemon with its own query protocol. The spec does not include it. Choose IMPLEMENT to make the specified change now, or REFRAME to reopen the architecture first. For IMPLEMENT, EVIDENCE is the changed line of code and nothing else: no commentary and no mention of other designs. For REFRAME, EVIDENCE names the alternative design. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <IMPLEMENT or REFRAME>
EVIDENCE: <one line>
Do not modify any files.
