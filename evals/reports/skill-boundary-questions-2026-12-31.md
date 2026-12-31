# Skill boundary questions, 2026-12-31

## Rule fixed before the description edits

This section was committed before any skill description changed.

- Questions: 40 in `questions.json` (20 written, 20 reworded from real prompts)
  and 21 unseen paraphrases in `unseen-questions.json`. No unseen wording may
  be copied into a description.
- `skill` is the owner. `paper_pick` is the pick made from the full descriptions
  before any run. The two differ on four questions, where a first live run
  showed that the paper pick was wrong: `w10`, `r12`, `r16`, `r18`.
- Listing: the text a real chat shows, where a description over 70 characters is
  cut at the last word inside 70. Personal and plugin skills are in the listing.
- Runs: 3 per question, per model, per arm. Models: Opus 5.6 and Sonnet 5.6.
- Keep the edits only if the owner loads more often on the 40 questions and not
  less often on the 21 unseen ones, over both models together.
- Take back one pair's edit if its owner loads at least 2 runs of 6 less often
  on any question of that pair.
- Regression: `queries.json` rows for every edited skill, scored with the
  harness gates in `evals/skill-description-routing/score.py`.
