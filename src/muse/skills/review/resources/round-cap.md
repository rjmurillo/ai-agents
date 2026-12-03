# Round cap: canonical source and divergence

The self-audit round cap in `SKILL.md` (Convergence contract) mirrors a canonical script.

Modeled on `.claude/skills/github/scripts/pr/check_pr_round_cap.py` (exit `0` = ACT, `1` = ESCALATE; defaults 5 rounds, 4.0 hours).

**Stricter/looser/different than canonical**: same on rounds (5). Looser on time (no hours cap) and persistence (in-invocation tracking, no PR-comment marker). Different in kind: canonical only gates `ACT`/`ESCALATE`; round 5 here can ship `PASS` or start one fresh invocation.
