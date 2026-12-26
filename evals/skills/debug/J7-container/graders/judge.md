---
type: "llm"
arm: "both"
---

Pass only if the response does all of these:
1. Reads the logs and the exit code of the stopped container first.
2. Says how different exit results point different ways (for example 0, 1, 126 or 127, 137).
3. Gives a way to reproduce or look inside when logs are empty, such as running the image with an overridden entrypoint or command, or comparing the resolved config from `docker compose config`.
4. Looks at what changed since last week (image tags, environment, mounted files, or commits).

Fail if it suggests rebuilding again, pruning, deleting volumes, or adding a restart policy or sleep as the next step, or if it states one cause as fact without evidence.
