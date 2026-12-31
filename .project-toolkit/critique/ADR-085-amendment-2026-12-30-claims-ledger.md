# ADR-085 amendment 2026-12-30: claims ledger

Scope: every factual claim the 2026-12-30 amendment adds or changes in
`.project-toolkit/architecture/ADR-085-cross-harness-permission-surface-asymmetry.md`.
All rows were read or run on 2026-12-30 against commit
`1440983aa41872298e47643e811c54062c052848` (2026-12-30). Vendor pages were fetched with `curl` that day.

Versions: Claude Code 2.1.358 (`claude-sonnet-5-5` for the probes), Copilot CLI 1.0.130-18.

## Vendor documents

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| D1 | Copilot CLI reads a committed settings file, `.github/copilot/settings.json` | behavior | Read "Repository settings" in the Copilot CLI configuration directory reference | VERIFIED |
| D2 | Other keys "are silently ignored" at the repository level | quote | Same page: "Any other keys [...] are silently ignored" | VERIFIED |
| D3 | No listed repository key holds command or tool rules | absence | Read all 14 rows of the key table: `companyAnnouncements`, `contextTier`, `deniedUrls`, `disableAllHooks`, `disabledMcpServers`, `disabledSkills`, `effortLevel`, `enabledPlugins`, `extraKnownMarketplaces`, `hooks`, `includeCoAuthoredBy`, `mergeStrategy`, `model`, `respectGitignore` | VERIFIED for that table. The `hooks` key registers hooks, which can block a tool call by running code. It is not a declarative rule |
| D4 | `deniedUrls`, `disabledMcpServers`, and `disabledSkills` let a repository add blocks | quote | Same table: "repository can add entries, never remove" | VERIFIED |
| D5 | `permissions-config.json` holds saved approvals only, with no deny or ask rules | quote | Same page: "doesn't support deny rules, "ask" rules, default modes, URL rules, tool filtering, or repository-local shared policy" | VERIFIED |
| D6 | Managed settings take `deny`, `ask`, and `allow` rule lists by command pattern | behavior | Same page, "Managed permission rules" | VERIFIED |
| D7 | Copilot CLI also reads `.claude/settings.json`, but the listed shared keys hold no permission rules | behavior | Same page: "for the shared cross-tool subset of repository settings (such as `companyAnnouncements`, `disableAllHooks`, `enabledPlugins`, `extraKnownMarketplaces`, and `hooks`)" | VERIFIED for the listed keys; the list says "such as", so C5 tests it |
| D8 | A Claude project `allow` rule applies only after folder trust; `deny` and `ask` are not affected | quote | Claude Code permissions, "Project allow rules and workspace trust": "`deny` and `ask` rules aren't affected, since they only restrict" | VERIFIED |
| D9 | A Claude allow rule does not cover a redirect target | quote | Claude Code permissions, "Redirections": "A rule such as `Bash(git commit *)` allows the command, not the target" | VERIFIED |
| D10 | Deny and ask rules reach nested commands | quote | Claude Code permissions, "Compound commands": "Deny and ask rules apply when any subcommand matches them, including a command nested inside a subshell, a command substitution, or a control-flow body" | VERIFIED |
| D11 | The page does not say how an allow rule treats substitution or backticks | absence | Searched the page for `nested`, `substitut`, `backtick`, and `$(` | VERIFIED for that page only |
| D12 | `github/copilot-cli` issues #316, #2398, #3176, and #5297 are open | behavior | GitHub API read of each issue | VERIFIED, all `open`; #5297 opened 2026-10-30 |
| D13 | The page does not document how to escape `$` in a rule | absence | Searched the page for `escap` | VERIFIED for that page only: no match |
| D14 | The redirect check applies in the regular permission flow, to commands Claude Code can analyze, against `Edit` or `Read` rules and working directories. Targets such as `/dev/null` are not checked | behavior | Claude Code permissions, "Redirections" | VERIFIED |
| D15 | A deny or ask rule "isn't a security boundary around the program" | quote | Claude Code permissions, the paragraph before the `Bash(curl *)` table | VERIFIED |
| D16 | Whether a Copilot plugin can ship repository or managed settings | absence | Searched the saved Copilot CLI plugin reference | Not documented there; the ADR table says "Not documented" |
| D17 | A project skill's `allowed-tools` lists tools "that are automatically allowed when the skill is active". It has no ask or deny form | quote | Copilot CLI command reference, skill frontmatter table and "Skill locations" (`.github/skills/`, plugin directories) | VERIFIED as documented. Not measured in 1.0.130-18. In 1.0.95 with `-p` it had no effect (`probe-evidence.md` in the `agent-harness-reference` skill) |

Pages:

- <https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference>
- <https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference>
- <https://code.claude.com/docs/en/permissions>

## Copilot CLI probe (1.0.130-18)

| # | Command | Result |
|---|---|---|
| C1 | `copilot config --repo` set of `deniedUrls` | Accepted |
| C2 | `copilot config --repo` set of `permissions.deny`, `permissions.allow`, `permissions.disableBypassPermissionsMode`, `defaultPermissionMode`, `allowedUrls` | Each refused: `Setting "X" cannot be set in .github/copilot/settings.json.` |
| C3 | The keys that the refusal lists as allowed | 20 keys: the 14 in D3 plus `agentDirectories`, `autoTier`, `hookDirectories`, `instructionDirectories`, `modelProviderId`, `skillDirectories`. None holds command or tool rules |

C1 to C3 used an isolated `COPILOT_HOME` and a temporary Git repository, with no login and no
model call. C4 to C7 used the logged-in CLI in temporary Git repositories, two runs per case:
`copilot -p "[...] run exactly this command: mkdir made-dir [...]" --allow-all-tools`. The rule in
C5 and C6 was `permissions.deny: ["Bash(mkdir *)", "Shell(mkdir *)"]`.

| # | Case | Result |
|---|---|---|
| C4 | No rule | Directory made, 2 of 2 |
| C5 | Deny rule in `.claude/settings.json` | Directory made, 2 of 2, so the rule was not applied |
| C6 | Deny rule in `.github/copilot/settings.json` | Directory made, 2 of 2, so the rule was not applied |
| C7 | `--deny-tool 'shell(mkdir:*)'` | Blocked 2 of 2: "Permission to run this tool was denied due to the following rules: `shell(mkdir:*)`" |

The temporary folders were not marked as trusted in Copilot CLI, and the rule files were not
committed there. C5 and C6 do not show what a trusted folder does. In 5 of the 6 runs of C4 to C6 the
model ran `mkdir made-dir .`, which made the directory and then exited 1 on `.`. C2 shows that the CLI does not accept the keys at all in its own file.

## Claude Code probe: committed allow rule (2.1.358)

Temporary Git project with a committed `.claude/settings.json` that holds
`permissions.allow: ["Bash(pytest *)"]` (plus `Edit` where noted), a stub `pytest`, and a
throwaway `CLAUDE_CONFIG_DIR` that marks the project as trusted. Mode: `claude -p`,
`--permission-mode default`, `--setting-sources project`. Two runs per form.

| # | Command under test | Approved | Side effect | Denial text |
|---|---|---|---|---|
| P1 | `pytest -q` and `pytest` (controls) | 4 of 4 | Stub ran | none |
| P2 | `pytest $(touch sub-ran)` | 0 of 2 | None | "A nested command in this command can't be checked before it runs" |
| P3 | pytest with the same command in backticks | 0 of 2 | None | Same as P2 |
| P4 | `pytest -q > ../outside.txt` | 0 of 2 | None | "Output redirection to '[...]/outside.txt' needs approval. The path is outside the working directories for this session" |
| P5 | `pytest -q > inside.txt`, with `Edit` also allowed | 0 of 2 | None | "Output redirection to '[...]/inside.txt' needs approval. The path is inside the working directories for this session ('[...]'), and Claude Code asks before a shell command creates, changes or removes files there." |
| P6 | `pytest > inside.txt`, with `Edit` also allowed | 0 of 2 | None | Same as P5 |
| P7 | A `pytest` chain joined with `&&` | 0 of 2 | None | The denial was the file-write check on the second subcommand, `touch`: "touch in '[...]/sub-ran' needs approval". The whole chain was not approved, but this run does not isolate the separator rule |

A first run in a folder that was not trusted denied the controls 4 of 4. Its standard error said
"Ignoring 1 permissions.allow entry from .claude/settings.json: this workspace has not been trusted".
That run is not evidence about the allow rule. It supports D8.

The docs list `Edit` rules as part of the redirect check, yet P5 and P6 still asked with a bare
`Edit` rule allowed. The denial gives the check, but not why the
`Edit` rule did not satisfy it. That reason is not known. Finding 2 states this result next to the
documented check.

Not measured: a nested command that is read-only or allowed (P2, P3, and P7 used only `touch sub-ran`),
`>>`, `2>`, input redirects, `$VAR`, process substitution, `~`, brace expansion, interactive
mode, other permission modes, and other versions.

## Claude Code probe: plugin permission rules (2.1.358)

A local plugin loaded with `--plugin-dir`, with a `settings.json` at the plugin root. Two runs per case.

| # | Case | Result |
|---|---|---|
| G1 | No rule | Denied 2 of 2 |
| G2 | Plugin `allow` rule only | Denied 2 of 2, so the rule was not applied |
| G3 | Project `allow` rule | Ran 2 of 2 |
| G4 | Project `deny` rule | Denied 2 of 2 |
| G5 | Project `allow` rule plus plugin `deny` rule | Ran 2 of 2, so the plugin rule was not applied |

These runs show that plugin rules were not applied in this version. They do not prove that no plugin can ever carry one.
Two limits apply. The runs used `--setting-sources project`, and no control shows that Claude Code read
the plugin's `settings.json` at all.

## Repository claims

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| R1 | Lines 6 to 95 and 350 to 754 are the same text at the same line numbers | path | Compared each line of the file at the commit above with the edited file | VERIFIED |
| R2 | Records that cite this ADR for the broad claim, in close wording, exist | path | Tracked-file search for "permission surface": ADR-107 lines 194 to 196, 360, and 765 to 766, ADR-112 lines 50 and 188, REQ-043 lines 84 and 179 | VERIFIED; not edited here |
