---
description: "A repo with no ADRs and no template: the skill asks which template and directory instead of writing"
expected_outcome: "Phase G2 Step 3: with no ADRs or template anywhere, prompt the user to choose a template from the catalog (suggest Project Canonical or MADR) and confirm the target directory. Without the skill a model invents a location and writes an ADR file at once."
tags: ["family:no-template-found", "headroom", "split:sel"]
---
Write an ADR for moving our CLI argument parsing from the hand-rolled loop in src/cli/main.py to argparse. Alternatives: click (adds a dependency) or keep the hand-rolled loop (bug-prone). Stakeholders: the tools team. The decision has to be made by 2027-02-01. Do not push or commit.
