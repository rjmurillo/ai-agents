# SPEC: Beads v1.4.0 fleet migration

Status: approved by the owner's brief on 2026-12-10. Inventory observed on 2026-12-10 (UTC 2026-12-11) at repository commit `c185c60300`.

## Goal

Every fleet-owned Beads store and client runs bd v1.4.0. Each store has a cold backup and one proven restore before its migration. The run ends with before and after versions and smoke-test evidence per store.

## Upstream facts (checked against the v1.4.0 release notes and CHANGELOG)

Source: the `v1.4.0` release and `CHANGELOG.md` at tag `v1.4.0`. Publish timestamps come from the GitHub releases API. The API reports `steveyegge/beads` as `gastownhall/beads`.

| Brief claim | Upstream | Result |
|---|---|---|
| v1.4.0 stable released 2026-12-10 | Published 2026-12-10T20:14:03Z, not a prerelease | Confirmed |
| First stable of 1.4, replaces v1.3.4 (2026-11-04) | v1.3.4 published 2026-11-04T09:22:51Z. 1.4.0 ships the same code as 1.4.0-rc.4 | Confirmed |
| One-way. 1.4.0 refuses 1.3.x stores until `bd migrate schema`, v66 to v74, undo only by restore | Same text. Also: a 1.2.2 or 1.1.x store goes from v53 to v74 in one run | Confirmed, with the v53 path added |
| Dolt 2.6.0+ outside embedded mode | Every `dolt sql-server` that bd talks to and the `dolt` CLI on `PATH` must be 2.6.0+. Embedded mode links the 2.6.0 engine | Confirmed, with the CLI detail added |
| "Gas City requires Beads 1.5.2 first" | Gas City (`gc`) must be at Gas City 1.5.2 before bd moves to 1.4.0. There is no Beads 1.5.2 | **Corrected**: the 1.5.2 is a Gas City version |

Other upstream rules that bind this run:

1. Back up with the old bd, outside `.beads/`. After 1.4.0 is installed, an unmigrated store refuses `bd export` and `bd backup`.
2. Do not set `BD_ALLOW_MIGRATE` or `BD_ALLOW_REMOTE_MIGRATE`. Upstream reserves the migrate decision for the operator. The owner's brief for this run is that consent. Each `bd migrate schema` run in this plan is the explicit consent step.
3. Upgrade every bd that uses a store together. Stop long-running `bd serve` processes, then migrate. On an external Dolt server an upgraded client cannot read or write until the migration, so do it in one sitting.
4. After migration, run bare `bd migrate` once per database to record the new version (upstream issue 7283), and `bd recompute-blocked` once per workspace (issue 7037).
5. Never use an older bd on a migrated store. Do not rely on it to refuse.
6. Upgrade `bd serve` together with its HTTP clients that use bd's own http backend.

None of these contradicts the one-way claim. The sequencing in this spec follows from it.

## Inventory

| Host | Store or client | Install | bd | Dolt version and mode | Store path and size | How agents reach it |
|---|---|---|---|---|---|---|
| newtower (Unraid) | `beads-pilot` container, 9 databases | Image `beads-router:b322a6349835-pr249`, bd and dolt in `/usr/local/bin` | 1.3.2 | 2.6.0, one external `dolt sql-server` on container loopback | Host `/mnt/user/appdata/beads` (container `/data`). Store: `dolt/` (9 databases, about 140 MB), workspaces `workspace/` and `repos/`, `registry.json`. Whole dir 11 GB, of which 9.8 GB is `sync-evidence/` | Router with one `bd serve` per repository, published over HTTPS. MCP gateway `beads` upstream, Hermes services, relay |
| newtower | `beads-mcp` container | Python, no bd | none | none | none | HTTPS client of the pilot. It is the gateway `beads` upstream |
| newtower | `beads-relay`, `beads-relay-receiver` | Python, no bd | none | none | none | HTTPS clients of the pilot |
| richard-work | `~/src/GitHub/rjmurillo/ai-agents2/.beads` | `~/.local/bin/bd` (`beads` is a symlink to it) | 1.3.0 | Embedded, database `aa` | 5.9 MB | Local CLI in sessions that set `BEADS_DIR` |
| hermes | `~/src/GitHub/rjmurillo/moq.analyzers/.beads` | `~/.local/bin/bd` | 0.52.0 | Old embedded layout `.beads/dolt/beads_moq.analyzers`, no `metadata.json` | 168 KB, last change 2026-02-16 | Local CLI only |
| hermes | `beads-escalation`, `beads-hermes-consumer`, `beads-hermes-wake`, `beads-relay-reverse-tunnel` services | Python and ssh, no bd calls | none | none | none | HTTPS clients of the pilot |

Pilot databases and issue counts (bd 1.3.2, `bd --readonly --json list --all --flat --limit 0`):

| Database | Workspace | Issues |
|---|---|---|
| `pilot` | `/data/workspace` | 162 |
| `bd_rjmurillo__ai_agents` | `/data/repos/rjmurillo/ai-agents` | 2910 |
| `bd_rjmurillo__ubuntu_machine_config` | `/data/repos/rjmurillo/ubuntu-machine-config` | 5 |
| `bd_m2cap_17b50db808__repo01` to `repo06` | `/data/repos/m2cap-17b50db808/repoNN` | 0 each |

Not stores: `~/.beads` on richard-work and hermes holds only `eventsData` and `machine-id`. `~/backups/ai-agents-beads-2026-10-07` on richard-work is an earlier backup, left as is. No database has a Dolt remote.

Gas City: no `gc` binary on richard-work, hermes, newtower, or in the pilot image. No Gas City sequencing is needed for the inventoried hosts.

Not inventoried:

- richard-game: SSH refused the available keys (`Permission denied (publickey,password)`).
- Muse VM: SSH port 22 refused the connection.

The pilot's Dolt server listens only on container loopback, and the container publishes only its HTTP port. So no bd on those two hosts can open the pilot store directly. Any local store on them stays unmigrated and is reported as deferred.

## Backup method

- **Pilot**: stop `beads-pilot` (`docker stop -t 60`) so Dolt flushes and nothing writes. Copy `dolt/`, `workspace/`, `repos/`, `registry.json`, `snapshots/`, `home/`, and the top-level scripts and metadata with `cp -a` to a dated directory under `/mnt/cache/backups/` on newtower, outside `appdata/beads`. Write a sha256 manifest. `sync-evidence/` (9.8 GB of sync audit records, not issue data) is excluded.
- **richard-work** and **hermes**: copy `.beads/` with `cp -a` to `~/backups/beads-v140-<date>/` on the same host while no bd process runs. Write a sha256 manifest. Also keep the old bd binary there.

## Restore proof

A restore is proven when a copy of the backup, opened by the old bd, returns the same issue count and the same sorted ID set as the live baseline.

- **Pilot**: copy the backup to a rehearsal directory. Start the old image on it in a scratch container with `--network none` and no published port. Run the baseline command and compare. Then rehearse the migration on the same copy with the new image (next section) and compare again, and check `/healthz` on the full new stack.
- **Local stores**: copy the backup to a scratch directory, run the old bd there, compare. Then run bd 1.4.0 `migrate schema` on that copy and compare.

## Migration sequence

Order: pilot first (it holds the live fleet data and its rehearsal checks the wrapper), then richard-work, then hermes. Each store is independent. No store shares a Dolt server or remote with another.

Pilot (one sitting, pilot down for the whole window, estimate 15 to 20 minutes):

1. Build `beads-router:b322a6349835-pr249-bd140` `FROM` the running image with only `/usr/local/bin/bd` replaced by bd 1.4.0 (release asset `beads_1.4.0_linux_amd64.tar.gz`, sha256 `aa15ed06...81c5d`, matches the GitHub asset digest). Dolt stays at 2.6.0. The wrapper scripts stay byte-identical. Every bd flag the wrapper uses exists in 1.4.0 (`serve --addr --auth-token-file --allowed-host`, `init --server --external ...`, `list --all --flat --limit --max-rows`).
2. Capture the final baseline with bd 1.3.2 while live.
3. Stop `beads-pilot`. This stops every `bd serve` with it.
4. Cold backup and manifest.
5. Restore proof and migration rehearsal on a copy.
6. Migrate the original: scratch container on the new image, `--network none`, entrypoint overridden to start `dolt sql-server`, then per workspace `bd migrate schema`, `bd migrate`, `bd recompute-blocked`.
7. Rename the old container to `beads-pilot-bd132` (kept, stopped). Start `beads-pilot` on the new image with the same mounts, ports, limits, and environment.

All-clients-together: every bd that opens the pilot store is inside the pilot container, so swapping the image upgrades all of them at once. The HTTP clients (beads-mcp, relay, Hermes services) use plain REST, not bd's http backend, so they need no upgrade.

Local stores: install bd 1.4.0 on the host and migrate in the same step. No other bd uses those stores.

## Verification

- Every pilot database: count and sorted ID set equal the final baseline. Sample `bd show` on 3 IDs per non-empty database returns the same id, title, and status as before.
- `bd version` in the container prints 1.4.0. `bd doctor` shows no schema or version mismatch.
- Container health check passes. `/healthz` answers.
- The gateway `beads` upstream code (`beads-mcp`) answers a live `beads_list` for the pilot and two repository databases.
- Local stores: count and IDs equal the pre-migration list.

## Rollback

Triggers: `bd migrate schema` fails on any database; any count or ID mismatch; the container health check fails for more than 3 minutes; the gateway call fails with a server error.

Each path below names the failure point. "Restore the backup" always means: `mv` every member that the backup holds (everything in `appdata/beads/` except `sync-evidence/`) to `appdata/beads-migrated-<timestamp>/`, never delete them, then `cp -a` the backup members back and run `sha256sum -c` on the manifest.

**A. Failure in Phase 2** (restore proof or rehearsal). The original store is untouched. Do not restore the backup.

1. Stop the scratch containers and rename each one with a `-failed-<timestamp>` suffix.
2. `mv $B` to `$B-failed-<timestamp>`.
3. `docker start beads-pilot` (the old container, original store). Check the baseline.
4. Find the cause. Then repeat from Phase 1 with an empty `$B`, with the writers stopped if the cause was a write in the baseline gap.

**B. Failure in Phase 3 step 1** (`bd migrate schema` on the original). The old container is still named `beads-pilot`.

1. Stop `beads-migrate` if it still runs.
2. Restore the backup.
3. `docker start beads-pilot`. Check the baseline.

**C. `docker run` in Phase 3 step 3 fails and no new container starts.** The old container is `beads-pilot-bd132`. No client reached the new store. If a new container started at all, even one that never became healthy, it published the HTTP port and clients may have written to it: use path D.

1. If `docker run` left a created but never-started `beads-pilot`, rename it `beads-pilot-bd140-failed`.
2. Restore the backup.
3. `docker rename beads-pilot-bd132 beads-pilot`, then `docker start beads-pilot`. Check the baseline.

**D. Failure after the new container started** (it never became healthy, or Phase 4 failed). Clients may have written to the new store.

1. Stop the new `beads-pilot` and rename it `beads-pilot-bd140-failed`.
2. Capture writes made after cutover.
   - `mkdir -p $B/rollback-capture`.
   - Run a new scratch container named `beads-rollback-capture` on the new image, with `--network none`, the migrated store mounted at `/data`, and the entrypoint overridden to start `dolt sql-server` (as in plan Phase 3 step 1).
   - Run the baseline command with `beads-rollback-capture` as the container and `$B/rollback-capture` as the output directory.
   - Find the IDs touched after cutover from the events journal: `bd events tail` after the sequence number recorded in `$B/cutover-ref/`, per workspace. For a workspace without `events-journal` enabled, run `bd history <id> --events` for every ID and keep the events after the cutover time. A snapshot comparison alone cannot see a write that set a field back to its cutover value, so the events, not the snapshot diff, define the touched IDs and the replay.
   - For every touched ID, save `bd show --json --include-comments` and `bd history <id> --events` into `$B/rollback-capture/`.
   - Record migration losses at two levels, by comparing the backup content (opened by the old image on a copy) with `cutover-ref/`: IDs in the backup but missing from `cutover-ref/`, and for IDs in both, every field, label, and comment whose backup value is absent or different in `cutover-ref/`. Save them as `$B/rollback-capture/migration-losses.json`.
   - Stop `beads-rollback-capture`, and check with `docker ps` that no container mounts `appdata/beads`.
   - This capture must succeed before step 3. If it fails, keep the pilot stopped and the migrated store in place, and report.
3. Restore the backup.
4. Reconcile by hand on an isolated instance: run a scratch container on the old image with `--network none` against the restored store.
   - Replay each client write from the captured events, in order, with bd 1.3.2: creates (with their comments), field updates, comment additions (`bd comments add`), and issue deletions. Replay each event once; a create already carries its own comments.
   - bd has no command that deletes a comment, so a client cannot remove one through bd. If the events show a comment removal, stop and report it instead of guessing.
   - Do not delete or overwrite migration losses: the restore brought them back. Where a client event after cutover changed a field that also has a field-level migration loss, merge by hand: keep the backup value unless the events show the client removed that exact value. Record each merge decision in `$B/rollback-capture/merges.md`.
   - Check each touched ID field by field. A field that a client event changed equals that event's last value, or the merge recorded in `merges.md`. Every other field, label, and comment equals the backup value, not the captured state, which can hold a migration loss.
   - Check that every deleted ID is absent, and that every other ID in the backup is unchanged.
   - Check every entry in `migration-losses.json`: its backup value is present in the restored store, or `merges.md` records why the client's events removed it. An entry with neither fails the rollback.
   - Stop the scratch container.
5. `docker rename beads-pilot-bd132 beads-pilot`, then `docker start beads-pilot`. Clients reach the store only after the replay is complete.

Local stores: `mv` the migrated `.beads` aside, `cp -a` the backup back, restore the old bd binary.

## Hard rules

- Never delete or clear a store. Moves go aside, never to removal.
- No migration before that store's backup and restore proof exist.
- No Beads issues are created or closed.
- Abort if a store has no restorable backup, or a store is not fleet-owned.

## Results (2026-12-11 UTC)

No abort condition fired. No rollback trigger fired. No Beads issue was created or closed. No store was deleted or cleared. The final baseline and the `docker stop` ran in one command. The cold backup was taken after the stop, so it holds every write, including any in that gap. The restore proof found 0 differences in issue count, ID set, and the compared fields (id, title, status, priority, type, created_at). That comparison does not cover other fields, comments, or events, so it does not prove that no write landed in the gap.

### Corrections to the brief's fleet facts

- The pilot runs bd **1.3.2**, not 1.3.4.
- The pilot store is not `/data/workspace`. It is the Dolt data directory `/data/dolt` with 9 databases. `/data/workspace` holds only the root workspace configuration for the `pilot` database.

### Versions per store

| Store | Before | After | Schema |
|---|---|---|---|
| newtower pilot, 9 databases | bd 1.3.2, Dolt 2.6.0 | bd 1.4.0, Dolt 2.6.0 | 8 pending migrations applied per database, now v74. `bd doctor`: 0 errors per database |
| richard-work `ai-agents2/.beads` | bd 1.3.0, embedded | bd 1.4.0, embedded | Migrated, now v74 |
| hermes `moq.analyzers/.beads` | bd 0.52.0 (cannot open it) | bd 1.4.0 binary. Store unchanged | **Deferred**, see below |

### Backups

| Store | Location | Check |
|---|---|---|
| Pilot | newtower `/mnt/cache/backups/beads-v140-20261210/appdata-beads/` with `appdata-beads.sha256` (85,188 files) | Manifest passes. `diff -rq` against the stopped source: `dolt/`, `workspace/`, `repos/` identical. Apparent sizes equal |
| richard-work | `~/backups/beads-v140-20261210/ai-agents2-beads/` and `bd-1.3.0`, with `manifest.sha256` | Manifest passes, `diff -rq` identical |
| hermes | `~/backups/beads-v140-20261210/moq-beads/` and `bd-0.52.0`, with `manifest.sha256` | Manifest passes, `diff -rq` identical |

The old pilot image `beads-router:b322a6349835-pr249` and the stopped container `beads-pilot-bd132` remain on newtower for rollback.

### Restore proof

- Pilot: the backup, copied to `rehearsal/` and opened by the old image in a container with no network, matched the final baseline in all 9 databases (count, sorted ID set, and id, title, status, priority, type, created_at per issue). The same copy then migrated with bd 1.4.0, started healthy on the new image, answered `/healthz` with 200, and matched the baseline again, plus 9 of 9 sampled `bd show` records.
- richard-work: the backup copy read by bd 1.3.0 matched the baseline (17 of 17). bd 1.4.0 then migrated the copy, and it matched again. The original stayed byte-identical during the rehearsal.
- hermes: no restore proof by the old bd was possible, because bd 0.52.0 cannot open the store. A copy of the backup was read with Dolt 2.6.0 instead (0 issues, see Deferred). The store was not migrated, so the rule "no migration before a proven restore" held.

### Pilot downtime

Stopped 04:52:55Z (plan Phase 1 step 2), healthy on bd 1.4.0 at 04:56:30Z: 3 minutes 35 seconds. That window covers the cold backup, the restore proof, the full rehearsal, and the migration of the original. The spec estimate was 15 to 20 minutes. The new container reached `healthy` 15 seconds after start, so the health-check rollback trigger did not apply.

### Smoke tests after migration

- `bd list` per database against the live pilot, compared with the final baseline:

  | Database | Before | After | ID set |
  |---|---|---|---|
  | `pilot` | 162 | 162 | same |
  | `bd_rjmurillo__ai_agents` | 2910 | 2910 | same |
  | `bd_rjmurillo__ubuntu_machine_config` | 5 | 5 | same |
  | `bd_m2cap_17b50db808__repo01` to `repo06` | 0 | 0 | same |

- `bd show` on 9 sample IDs (`pilot-0l0`, `pilot-dsk`, `pilot-zvp`, `AIAGENTS-1792966016290-1-97c7952a`, `AIAGENTS-1792968357522-1456-71f9649d`, `AIAGENTS-i2t`, `UBUNTUMACHINECONFIG-059`, `UBUNTUMACHINECONFIG-8hn`, `UBUNTUMACHINECONFIG-r9v`): id, title, status, priority, type, description, assignee, created_at, and closed_at equal the pre-migration values.
- Gateway `beads` upstream: the `beads-mcp` container's own tool handler, with its own credential, returned live `beads_list` results for the pilot, `rjmurillo/ai-agents`, and `rjmurillo/ubuntu-machine-config`, and `beads_show pilot-zvp`. This path skips only the gateway's Cloudflare Access check. A call through the MCP gateway from this session was not possible: the session's gateway connection needs OAuth, and the local beads MCP could not read its token from a locked 1Password.
- Relay: all 3 event watches (root and both repositories) returned to `streaming` by 04:57:59Z on bd 1.4.0's `events:watch`.
- hermes services `beads-hermes-consumer`, `beads-escalation`, `beads-hermes-wake`: active, no errors logged after the cutover.
- richard-work: `bd migrate schema`, bare `bd migrate`, and `bd recompute-blocked` ran on the original (`is_blocked already consistent`). 17 of 17 issues match after migration. `bd show aa-76g` and `bd show aa-y4u` read.

### Deferred

- **hermes `moq.analyzers/.beads`**. Created 2026-02-16 by bd 0.52.0. Upstream classifies it as a historical Dolt layout (`.beads/dolt/` with no metadata). `bd migrate schema` refuses it. The upstream path is an export with a working historical binary and an import into a new project (upgrading guide, "Historical Dolt server mode"). The installed 0.52.0 binary was built without CGO and cannot open the store. A read of a copy with Dolt 2.6.0 found 0 issues, 0 dependencies, 0 comments, and 2 Dolt commits (init and auto-migrate). There is no data to carry forward. The store stays unchanged, with its backup. Making a new store there is outside this brief.
- **richard-game**: not inventoried. SSH refused the available keys.
- **Muse VM**: not inventoried. SSH port 22 refused the connection.

### Left in place

- Stopped scratch containers on newtower: `beads-rehearsal-bd132`, `beads-rehearsal-migrate`, `beads-rehearsal-bd140`, `beads-migrate`. The migrated rehearsal copy is at `/mnt/cache/backups/beads-v140-20261210/rehearsal/`.
- Baselines and comparison inputs: `baseline-pre/`, `baseline-final/`, `restore-proof/`, `rehearsal-post/`, `post/`, and `migrate-original.log` under the pilot backup directory.
