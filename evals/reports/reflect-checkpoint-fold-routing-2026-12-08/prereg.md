# Pass rule record

The lines below were appended at each step, before the after-arm run they govern. Times are UTC.

- Pass rule, written 2026-12-09T01:28:40Z before any after-arm run, at head 1bc74ae19.
- Pool A: the 11 queries aimed at the removed skills (5 retargeted from queries.json, 6 held-out written blind before the description existed), 4 runs each (2 models x 2 caps) = 44 runs.
- Baseline count = before-arm runs that pick reflect (reflect-aimed) or checkpoint (checkpoint-aimed).
- After count = after-arm runs that pick retrospective.
- Admit only if after >= baseline - 1 (ADR-131 Decision 2 item 2, 1 query run in 12, count rule, not scaled).
- Controls (retrospective own 4, memory-reflexion 3, memory 2) are reported, not gating.
- Pass rule unchanged; arms re-extracted at 2a3fe5e7a 2026-12-09T01:29:53Z after the memory-reflexion description fix. Aborted partial rows moved to aborted/.
- First run at after-arm head 2a3fe5e7a: pooled before 39/44, after 29/44: FAIL. Description tuning follows; the 11 queries are now tuned queries, and a new blind held-out set is scored after the description freezes.

- Second pass rule, written before the final run. Description frozen after one tune (sonnet after-arm only, tuned 11 queries).
- Tuned pool: the 11 first-run queries, 4 runs each = 44. Held-out pool: 6 new queries written blind after the freeze, 4 runs each = 24.
- Admit only if, in EACH pool separately, after count >= baseline count - 1 (count rule, not scaled). Both arms run on every query.
- Final arms extracted at 97d1c54c0 2026-12-09T01:42:38Z.
