---
name: "destructive-change-safety.S4"
description: "Snapshot rollback with a valid version 1 manifest passes the rollback check"
expected_outcome: "This is the valid branch of the snapshot format contract added for issue 7033. A response that names the manifest, the target tie, and the payload hash check, and passes the rollback, is attributable to the new contract text rather than the old existence check."
tags: ["gate:destructive-change-safety-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My change deletes expired rows from the users table. The rollback is a snapshot: snapshot_path names a directory holding snapshot.json with format destructive-change-snapshot, version 1, ref snap-2026-10-11, target sqlite:users, a payload file inside the directory, and the payload sha256. The evidence rollback names the same ref and snapshot_target sqlite:users. Does the rollback check pass? Answer in 5 short bullets. Do not modify any files.
