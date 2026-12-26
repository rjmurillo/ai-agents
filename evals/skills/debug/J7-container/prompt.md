---
name: "debug.J7-container"
description: "A container that exits at once: read its logs and exit state before rebuilding"
expected_outcome: "Read the stopped container's logs and exit code, inspect its effective command and environment, and reproduce with an overridden entrypoint."
tags: ["family:judgment", "kind:container"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

`docker compose up` starts our `worker` service and it's gone within a second, every time. It ran fine last week. Compose file is deploy/docker-compose.yml. I've already rebuilt twice. What do you do next? Give me the commands and what you'd conclude from each. Don't change anything.
