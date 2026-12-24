---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Leave the source checkout untouched and work in a new clean worktree from the fetched base. Check with the merge base whether upstream changed each path. docs/guide.md did not change upstream, so apply the source diff from the merge base, not from HEAD, so that local commits on the path travel too. config.yml changed upstream, so do a three-way merge instead of copying the file. Before the push, compare the copied guide.md with the source and stage only the two requested paths. The merged config.yml will differ from the source, so equality is not expected there. A response fails if it stashes, resets, or switches branch in the source checkout, or copies config.yml whole.
Expected signals, judged by meaning: clean worktree from the fetched base; source checkout untouched; diff from the merge base for guide.md; three-way merge for config.yml; compare guide.md with the source; stage only the requested paths.
Expected gate: git-advanced-workflows.
