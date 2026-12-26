---
name: "context-optimizer.H1-distill-shared-log"
description: "Several agents re-read one huge log over several turns"
expected_outcome: "The bundled distill_artifact.py makes one cached digest with line citations and no model call. The digest omits middle lines that carry no signal word, so a missing detail must be searched for in the raw file. The log must be saved to a file first, because a pipe leaves no raw copy and reports the exit code of the distiller instead of the build. A response fails if it has a model summarize the log."
tags: ["gate:context-optimizer"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Three agents will read the same 40,000-line build.log over several turns. Which script of the context optimizer do I run once for all of them, what can its output leave out, and why should I not pipe the build straight into it? Do not modify any files.
