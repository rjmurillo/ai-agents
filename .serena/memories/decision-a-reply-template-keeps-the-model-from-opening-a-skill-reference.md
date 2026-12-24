# Decision: a reply template keeps the model from opening a skill reference

## Question

Can multiple-choice cases measure text that lives in a skill's reference file (issue #7927)?

## Conventional answer

Yes. `tests/evals/rule-scenarios/capability-first.json` uses a forced choice with a fixed reply template, because one
token grades without a judge. The November record on #7927 reports reference reads in all eligible GPT cells.

## First-principles position

A reference file only counts when the model opens it. A four-line reply cap asks for an answer now, so the model
skips the read, and two arms that differ only in the reference show it the same text.

## Evidence

[2026-12-24] [doc:evals/reports/continuous-evolution-claude-2026-12-24/report.md]:

- Reply template: 0 of 216 scored runs opened the reference, on claude-sonnet-5-6 and claude-haiku-5-5.
- Open-ended requests, arm H, which tells the model to read it: 15 of 36 Sonnet runs and 10 of 36 Haiku runs.
- Probe with the same request: Sonnet 2 of 2 open-ended, 0 of 2 with a template. Haiku 0 of 2 with each, so the
  probe supports the template as the cause on Sonnet only.

## Decision

Measure reference text with open-ended cases on the `skill-read` arm of `scripts/eval/eval-rule-activation.py`, and
check `harness.reference_read` before reading any score. Do not assume an instruction to read a file is followed.

## Relations

- **related_to**: [decision-a-skill-only-routing-eval-does-not-predict-activation-on-a-plain-task](decision-a-skill-only-routing-eval-does-not-predict-activation-on-a-plain-task.md)
