# Windows PowerShell setup

Read this on Windows when the host has PowerShell and no Bash. The block finds
the scripts folder under a plugin root and sets `$SkillOptDir` and `$SkillOpt`.
With no plugin root, set `$SkillOptDir` to the `scripts` folder beside SKILL.md
before the block. The scripts use only the Python standard library, so there is
nothing to install with pip.

Windows PowerShell, no Bash:

```powershell
$Found = @($env:CLAUDE_PLUGIN_ROOT, $env:COPILOT_PLUGIN_ROOT, '.claude') | Where-Object {
    $_ -and (Test-Path -LiteralPath (Join-Path $_ 'lib/ptk_run.py') -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $_ 'skills/skillopt/scripts/skillopt.py') -PathType Leaf)
} | Select-Object -First 1
if ($Found) { $SkillOptDir = Join-Path $Found 'skills/skillopt/scripts' }
if (-not $SkillOptDir) { throw 'No plugin root holds lib/ptk_run.py and skillopt.py; set $SkillOptDir to the scripts folder beside this SKILL.md' }
$SkillOpt = Join-Path $SkillOptDir 'skillopt.py'
py -3 $SkillOpt --help
```
