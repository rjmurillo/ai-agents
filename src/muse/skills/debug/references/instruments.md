# Instruments

Find the section that matches the symptom. Run the first command, then read the trap. Check that a tool exists before you plan around it. When it does not, use the fallback and say so.

Reading is safe. A restart, `prune`, `gc`, `reset`, or reload can destroy evidence: save it first.

## A test fails, or fails sometimes

- First: run that one test alone, then the whole file, then the suite in the failing order. The step where the result flips names the class: logic, shared state, or order.
- Intermittent: measure the rate with `run --count`. Then fix one source of variation at a time: random seed, hash seed (`PYTHONHASHSEED`), clock and time zone, test order, parallel workers, network.
- Trap: one green run proves nothing about a test that fails one time in four.

## It worked before

- First: prove a good version with the same reproduction. "It worked last week" is a claim until a run is green.
- Then bisect with the reproduction as the test (`git-advanced-workflows`). Use a separate worktree, so your edits stay safe.
- No good commit? Compare what is not in git: lockfile, runtime version, config, environment, data.
- Trap: the commit that exposes a bug is not always the one that holds it. Read its diff and name the mechanism.

## Logs

- Live: `tail -F FILE`, `journalctl -u UNIT -f`, `docker logs -f`, or `kubectl logs -f`. Follow with a time limit or in the background, then trigger the failure.
- Past: find the first error, not the last. Filter by request id or time window, then read what came just before it.
- Large: count first (`grep -c`), group the messages with ids and numbers removed, then read one example of each. `context-optimizer` distills a file into a digest with line citations.
- Trap: time zones and clock drift between hosts reorder events. Line them up by an event both sides log.

## CI fails and local passes

- First: read the failing job's log, not the summary. `pr` and `github` hold the GitHub scripts. For Azure DevOps, read the log with the tool this host has. `pipeline-validator` edits and pushes, so only the user starts it.
- Then list the differences: runtime version, OS, clean checkout, missing untracked file, secret, locale, parallelism, base branch that moved.
- Trap: check whether the same job is red on the base branch before you blame the change.

## Browser

- Use the browser tool this host offers: Chrome DevTools, Playwright, or a preview tool.
- First: load the page and do the failing action. Read the console errors, then the network panel: is the request sent, and what are its status, payload, and response?
- No request: the handler. Check that it is attached, that the script loaded, and that no earlier error stopped it.
- Request fails: the server, CORS, auth, or a blocked mixed-content call. Replay it with `curl`.
- Response is right and the page is wrong: state or rendering.
- Trap: a cached bundle or service worker runs old code. Compare the served file with the build you expect.

## Containers

- First: `docker ps -a`, `docker logs NAME`, and `docker inspect NAME` for `State.ExitCode`, `State.OOMKilled`, and `State.Error`.
- Exit 0: the main process finished. 1 or 2: the program failed. 126 or 127: the entrypoint is not executable or not found. 137: killed, often out of memory. 139: segmentation fault. 143: asked to stop.
- Exits at once: look inside with `docker run --rm --entrypoint sh IMAGE -c 'COMMAND'`. It has none of the service's settings, so add the environment and mounts that `docker inspect` shows, mounts read-only (`-v SRC:DST:ro`). In a terminal, add `-it`.
- It ran before: compare what changed. Image digest, compose file history, environment, mounted files, and the resolved config (`docker compose config`).
- Trap: `localhost` inside a container is the container. A mount can hide files that the image holds.

## Git state

- First, before any command that writes: `git status`, `git reflog`, `git stash list`.
- Lost commits: `git reflog`, then `git branch rescue SHA`. Lost staged work: `git fsck --lost-found` can hold the blobs. Changes never staged or committed are not in git; look at editor history.
- `git-advanced-workflows` owns the recovery steps.
- Trap: `git gc`, `git prune`, and `git stash drop` remove what you want to find.

## Hang, high CPU, or high memory

- First: what is it waiting on? Take a stack dump: `py-spy dump --pid PID`, `jstack PID`, or `gdb -batch -ex 'thread apply all bt' -p PID`. Take two, seconds apart: the same stack means blocked, a changing stack means busy.
- Waiting on the system: `strace -f -p PID`, `lsof -p PID`, `ss -tnp`.
- Growing memory: compare two heap snapshots under the same load, not one.
- Slow: profile first. The cause is where the time goes, not where the code looks slow.
- Go prints every stack on `kill -QUIT PID` and then exits, so it is a last look, not a probe.
- Trap: attaching a debugger pauses the process, changes timing, and can hide a race.

## Network and services

- Walk the path in order, and stop at the first step that fails: name (`dig`), route and port (`nc -vz HOST PORT`), TLS (`openssl s_client -connect HOST:443 -servername HOST`), then the request (`curl -v`).
- Run the check from where the failure happens. Your laptop is on a different network.
- Trap: a retry or a cache can hide the first failure. Look for the first attempt.

## Data and databases

- First: get one bad row and one good row, and compare them. Then find what wrote the bad one.
- Slow or stuck query: `EXPLAIN` it, and list the locks and open transactions.
- Read only. Use a copy or a transaction that you roll back.
- Trap: tests on tidy data miss nulls, duplicates, time zones, encodings, and old rows.

## Production only

- Diff the environments: version, config, flags, data size, traffic, permissions.
- Read the metrics around the start time. What changed then: a deploy, a flag, a certificate, a quota, a dependency?
- Prefer logs, traces, and read-only checks. Ask before an experiment that a user can feel.
- Record what a dashboard shows with `observe`. The verdict is then `ATTESTED`.
