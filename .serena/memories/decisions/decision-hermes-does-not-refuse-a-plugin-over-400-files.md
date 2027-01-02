# decision-hermes-does-not-refuse-a-plugin-over-400-files

- **Question**: Does Hermes refuse to install a plugin that holds more than 400 files?
- **Conventional answer**: Yes. ADR-115 ("Skill size") says so, for 400 files and for 10 MB. Until 2027-01-02, the `check_pack_limits` messages in `build/scripts/hermes_pack_checks.py` and the header of `templates/platforms/hermes.yaml` also said so.
- **First-principles position**: No, not at the pinned commit. The guard reports the count as one `medium` finding. Only the overall verdict can block an install, and `medium` findings alone leave it `safe`.
- **Evidence**:
  - [2027-01-02] [ext:hermes-agent@63d0b94120 tools/plugin_guard.py:344-346]: `too_many_files` has severity `medium`.
  - [2027-01-02] [probe with that guard]: a plain plugin of 401 files scanned `safe`. The delivery pack rated `caution` with 8 high findings at 399, 400, and 402 files. Only the 402-file copy had the `too_many_files` finding.
  - [2027-01-02] [same guard, `oversized_bundle` and `oversized_file`]: the checks at 10 MB in total and 1 MiB per file are also `medium`. A plugin of twelve 1,000,000-byte `.png` files and a plugin with one 1,500,000-byte `.png` file each scanned `safe`.
  - [2027-01-02] [search]: no other file-count limit in the plugin installer or the portable plugin loader at that commit.
  - Limits: one pinned commit, and guard scans only. Nobody ran a full `hermes plugins install` of a pack above 400 files.
- **Decision**: The cap of 400 stays as a rule of this repository, which the build enforces (`HERMES_MAX_PACK_FILES`). Richard set `packMaxFiles` to 400 on 2027-01-02. The ADR-115 amendment of that date corrects the claim.

## Relations

- **related_to**: [ci-hermes-pack-max-files-budget](../ci/ci-hermes-pack-max-files-budget.md)
