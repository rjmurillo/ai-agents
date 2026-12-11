# PLAN: Beads v1.4.0 fleet migration

Implements [spec.md](spec.md). Each phase lists its exit check. A failed exit check fires the rollback in the spec.

`B=/mnt/cache/backups/beads-v140-20261210` on newtower. `A=/mnt/user/appdata/beads`.

## Phase 0: Prepare (no downtime)

1. Download `beads_1.4.0_linux_amd64.tar.gz` from the official `gastownhall/beads` v1.4.0 release. Check its sha256 against the digest that the release lists for the asset.
2. Build the new image on newtower:

   ```text
   FROM beads-router:b322a6349835-pr249
   COPY bd /usr/local/bin/bd
   ```

   Tag `beads-router:b322a6349835-pr249-bd140`.

Exit check: `docker run --rm --entrypoint bd <new> version` prints 1.4.0. `dolt version` prints 2.6.0. `/opt/beads/*.py` sha256 equals the old image.

## Phase 1: Pilot baseline and cold backup

1. Final baseline, live, with bd 1.3.2: `mkdir -p $B/baseline-final`. For each of the 9 workspace paths `<ws>`, set `<name>` to `<ws>` with each `/` changed to `_` (for example `_data_workspace`), then run `docker exec -w <ws> beads-pilot bd --readonly --json list --all --flat --limit 0 > $B/baseline-final/list<name>.json`. Also save `bd show --json` for 3 IDs per non-empty database.
2. `docker stop -t 60 beads-pilot`, in the same shell command as step 1, so the gap is seconds. REST clients can still write in that gap. The backup in step 3 is taken after the stop, so it holds such a write. The restore proof in Phase 2 detects a gap write only when it changes the issue count, the ID set, or a compared field (id, title, status, priority, type, created_at). It does not detect changes to other fields, comments, or events. To exclude every gap write, stop the writers before step 1. On a mismatch, follow rollback path A in the spec: set aside the scratch containers and `$B`, restart the old pilot on the untouched store, stop the writers (`beads-mcp`, `beads-relay`, and the hermes services), and repeat from Phase 1 with an empty `$B`.
3. `cp -a` from `$A` to `$B/appdata-beads/`: `dolt workspace repos registry.json snapshots home` and the top-level files. Exclude `sync-evidence/`.
4. `find . -type f -exec sha256sum {} +` into `$B/appdata-beads.sha256`.

Exit check: `sha256sum -c` passes on the backup.

## Phase 2: Restore proof and rehearsal (pilot still down)

1. `cp -a $B/appdata-beads $B/rehearsal`.
2. Old image on the copy: `docker run -d --name beads-rehearsal --network none -v $B/rehearsal:/data -v <secrets>:/run/secrets:ro --user 1000:1000 beads-router:b322a6349835-pr249`. Run the baseline command into `$B/restore-proof/`. Compare with `baseline-final`.
3. Stop it. Migrate the copy with the new image, entrypoint overridden: start `dolt sql-server --host=127.0.0.1 --port=3307 --data-dir=/data/dolt`, then for each workspace `bd migrate schema`, `bd migrate`, `bd recompute-blocked`.
4. Start the full new stack on the copy (`--network none`). Check `/healthz` from inside the container. Run the baseline command into `$B/rehearsal-post/`. Compare.

Exit check: restore-proof equals baseline-final; rehearsal-post equals baseline-final; `/healthz` returns 200.

## Phase 3: Pilot migration

1. Same as Phase 2 step 3, on `$A`, container `beads-migrate`.
   `beads-migrate` is one-shot. Its script also saves the cutover reference, before it stops its Dolt server: the baseline command (`bd list` and `bd show --json --include-comments` for every ID) and the last events-journal sequence number (`bd events export`, last record) per workspace, against the migrated store, written to `$B/cutover-ref/` (created with `mkdir -p` before the container starts) through an extra bind mount. The script exits non-zero if any workspace's list or show fails. Rollback path D in the spec measures client writes against this reference.
   Exit check: `docker ps -a --filter name=^beads-migrate$` shows `beads-migrate` exited with code 0, and `$B/cutover-ref/` holds one list file per workspace. Only then go to step 2, so no two containers run Dolt on `$A` at the same time.
2. `docker rename beads-pilot beads-pilot-bd132`.
3. `docker run -d --name beads-pilot` with the new image and the same settings as the old container: bridge network, `--init`, `--restart unless-stopped`, user 1000:1000, workdir `/data`, the 5 environment values, the published HTTP port on the same host address, both bind mounts (secrets read-only), 2 GiB memory, 2 CPUs, 256 pids, 64 MiB shm, `--cap-drop ALL`, `no-new-privileges`, json-file logs with one file.

Exit check: health status `healthy`.

## Phase 4: Pilot smoke test

1. Baseline command into `$B/post/`. Compare counts and ID sets with `baseline-final`. Compare the sampled `bd show` fields.
2. `bd version` and `bd doctor` inside the container.
3. Live `beads_list` through the `beads-mcp` upstream code for the pilot and two repository databases.

## Phase 5: Local stores

For richard-work `ai-agents2/.beads`, then hermes `moq.analyzers/.beads`:

1. Pre-migration list with the old bd. Copy `.beads` and the old bd binary to `~/backups/beads-v140-20261210/`. sha256 manifest.
2. Restore proof: copy the backup into a scratch directory, list with the old bd, compare.
3. Rehearse: bd 1.4.0 `migrate schema` on the scratch copy, list, compare.
4. Install bd 1.4.0 over `~/.local/bin/bd`. Migrate the original with `bd migrate schema`, bare `bd migrate`, and `bd recompute-blocked`. List, compare.

If bd 1.4.0 cannot migrate a store whose schema the notes do not cover (hermes, bd 0.52.0), keep the store unchanged and report it as deferred.

Change made during execution: on hermes the old bd 0.52.0 could not open its own store (`built without CGO support`), and bd 1.4.0 refuses that store before it opens storage. So bd 1.4.0 replaced the old binary on hermes. The old binary is kept in the backup directory for the upstream cross-era export.

## Names used during execution

- An extra live baseline went to `$B/baseline-pre/` during inventory, before Phase 1. `baseline-final/` is the reference for every comparison.
- Scratch containers: `beads-rehearsal` (old image, restore proof, renamed `beads-rehearsal-bd132` after it stopped), `beads-rehearsal-migrate` (rehearsal migration), `beads-rehearsal-bd140` (new stack on the copy), and `beads-migrate` (original migration).

## Phase 6: Report

Append the results to spec.md: versions before and after per store, backup paths, restore proof, smoke-test evidence, deferred items.
