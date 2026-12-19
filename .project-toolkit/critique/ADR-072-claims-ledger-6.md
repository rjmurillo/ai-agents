# ADR-072 commit date on the line of its hash

This ledger covers the edit of 2026-12-18 to `.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md`. The edit moves a line break. It changes no word of the record outside the frontmatter `date` and the `## Date` section. The [previous ledger](ADR-072-claims-ledger-5.md) records the manifest example.

| Claim | Kind | Command | Result |
|---|---|---|---|
| `c04f8a1ee6` is a commit of 2026-09-11. | Count | `git show -s --format=%cs c04f8a1ee6` | VERIFIED on 2026-12-18. The command returned `2026-09-11`. |
| Before the edit, the hash `c04f8a1ee6` ended line 375 and its date of 2026-09-11 started line 376. | Path | `git show a5b30b645b:.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md`, lines 375 and 376 | VERIFIED on 2026-12-18 at `a5b30b645b` (2026-12-18). Line 375 ends with the hash, and line 376 starts with `(2026-09-11)`. |
| The edit changes line breaks only in the body below `## Date`. | Behavior | `git diff -w --word-diff=porcelain a5b30b645b -- .project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md` | VERIFIED on 2026-12-18. The word diff shows 2 changed spans: the frontmatter `date`, and the sentence added under `## Date`. The paragraph at lines 375 and 376 has no changed word. |
| The record has the same line count before and after the edit. | Count | `wc -l` on the file, and `git show a5b30b645b:<file>` piped to `wc -l` | VERIFIED on 2026-12-18. Both give 590 lines. |
