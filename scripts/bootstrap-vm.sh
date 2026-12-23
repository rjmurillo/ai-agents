#!/usr/bin/env bash
# golden-principle: ignore script-language (sole exception, scripts/AGENTS.md)
# Bootstrap Ubuntu VM for ai-agents repository (DROID/Factory.ai)
# Usage: GITHUB_TOKEN=<pat> ./bootstrap-vm.sh [--repo-only]
#
# --repo-only sets up this checkout only, plus a uv that knows the pinned Python.
# It leaves system packages, python3, ~/.bashrc, and global Git config alone. Run
# it when a session opened above this checkout: the SessionStart hook does not
# fire there, and an old uv stops with "No interpreter found for Python <pin>".
set -euo pipefail

REPO_ONLY=false
case "$*" in
    "") ;;
    # The uv installer edits shell profiles unless told not to.
    --repo-only) REPO_ONLY=true; export UV_NO_MODIFY_PATH=1 ;;
    *) echo "usage: bootstrap-vm.sh [--repo-only]" >&2; exit 2 ;;
esac
export DEBIAN_FRONTEND=noninteractive

# Anchor to the repository root so relative paths (.python-version, uv.lock,
# pyproject.toml, lefthook.yml) resolve correctly regardless of the caller's CWD
# (CWE-22 defense: never resolve repo paths against an attacker-influenced CWD).
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Bound every outbound download: a hung mirror must fail the step, not hang
# the SessionStart hook. Retries are only safe on curls that write to a file
# (-o); a --retry on a piped transfer can re-send bytes mid-stream.
CURL_OPTS=(--connect-timeout 10 --max-time 300)
CURL_RETRY_OPTS=("${CURL_OPTS[@]}" --retry 3 --retry-delay 5)

install_uv() {
    # Download then execute (not curl|sh) so a partial transfer never
    # reaches the shell and retries are safe.
    local installer
    installer="$(mktemp)"
    curl "${CURL_RETRY_OPTS[@]}" -LsSf https://astral.sh/uv/install.sh -o "$installer"
    # Pin the target: the installer would follow XDG_BIN_HOME, off our PATH.
    UV_INSTALL_DIR="$HOME/.local/bin" sh "$installer"
    rm -f "$installer"
}

# Checkout steps that warned instead of stopping; the last line names them.
INCOMPLETE=()
warn_incomplete() {
    INCOMPLETE+=("$1")
    echo "WARNING: $2" >&2
}

report_done() {
    local IFS=,
    echo "=== Done${INCOMPLETE:+, INCOMPLETE: ${INCOMPLETE[*]} (see WARNING lines)} ==="
}

# Seconds per install. Keep three stalls short: the SessionStart hook has 900
# seconds and saves PATH for later shells only after this script returns. A
# stalled npm ignores SIGTERM, so the installs below use -k to send SIGKILL.
GATE_DEPS_TIMEOUT="${GATE_DEPS_TIMEOUT:-60}"

install_gate_deps() {
    # The locked analyzers. Without them pre_pr.py fails and the Oxlint tests
    # skip, but other work can go on, so a failure warns.
    echo "=== Gate Dependencies ==="
    if [[ -f scripts/ci/anti_slop_rules/uv.lock ]]; then
        timeout -k 5 "$GATE_DEPS_TIMEOUT" uv sync --frozen --project scripts/ci/anti_slop_rules \
            || warn_incomplete anti-slop-rules "syncing scripts/ci/anti_slop_rules failed or passed ${GATE_DEPS_TIMEOUT}s; the anti-slop gate will fail"
    fi
    local dir
    for dir in . scripts/ci/anti_slop_ts; do
        [[ -f "$dir/package-lock.json" ]] || continue
        # npm ci always rebuilds. Skip a newer install, if npm ls finds the tools.
        if [[ "$dir/node_modules/.package-lock.json" -nt "$dir/package-lock.json" ]] && npm ls --prefix "$dir" --include=dev &>/dev/null; then
            echo "$dir/node_modules is current; skipping"
            continue
        fi
        if ! command -v npm &>/dev/null; then
            warn_incomplete "npm:$dir" "npm not found; pre_pr.py gates that need $dir/node_modules will fail"
            continue
        fi
        timeout -k 5 "$GATE_DEPS_TIMEOUT" npm ci --prefix "$dir" --include=dev --ignore-scripts --no-audit --no-fund \
            || warn_incomplete "npm:$dir" "npm ci in $dir failed or passed ${GATE_DEPS_TIMEOUT}s; pre_pr.py gates that need its packages will fail"
    done
}

warn_if_uv_is_shadowed() {
    # This script puts ~/.local/bin first; the caller's shell may not.
    local caller_uv
    caller_uv="$(PATH="$CALLER_PATH"; hash -r; command -v uv || true)"
    if [[ "$caller_uv" != "$(command -v uv)" ]]; then
        warn_incomplete path "your shell resolves uv to '${caller_uv:-nothing}'. Run: export PATH=\"\$HOME/.local/bin:\$PATH\""
    fi
}

APT_LOG="$(mktemp)"
TMP_DIR=""

cleanup_tmp() {
    # `[[ -n "$TMP_DIR" ]] && rm -rf ...` would return the `[[ ]]` test's own
    # false status when TMP_DIR is unset (the common case), and this runs as
    # the EXIT trap under `set -e`, so a successful bootstrap run could
    # report a non-zero exit code purely because this cleanup found nothing
    # to do. An `if` block always returns 0 when its condition is false.
    rm -f -- "$APT_LOG"
    if [[ -n "$TMP_DIR" ]]; then
        rm -rf -- "$TMP_DIR"
    fi
}
trap cleanup_tmp EXIT

quiet_run() {
    # dpkg's own unpack/configure trace ignores apt-get's -qq flag (and
    # `dpkg -i` has no quiet flag at all), so on a base image that has
    # drifted from a package's pinned version this printed ~40 lines of
    # pure unpack-log noise straight into the SessionStart hook's output
    # on every affected remote session (Issue #5169). Redirect to a log
    # and surface it only on failure, so the success path stays quiet and
    # a real failure still fails loud.
    if ! "$@" >"$APT_LOG" 2>&1; then
        echo "$* failed; output follows:" >&2
        cat "$APT_LOG" >&2
        return 1
    fi
}

quiet_apt_get() {
    quiet_run sudo apt-get "$@" || return 1
    # apt-get can exit 0 while still emitting repository-signature or
    # fetch warnings (e.g. GPG NO_PUBKEY, "Failed to fetch") that must
    # reach the operator even on the success path; a MITM'd or compromised
    # mirror degrading a third-party repo must not go silent (security
    # review, Issue #5169). grep exits 1 on no match, which set -e would
    # otherwise treat as this function failing on the common, warning-free
    # case, so guard it with `|| true`.
    grep -E '^(W|E): ' "$APT_LOG" >&2 || true
}

if [[ "$REPO_ONLY" == false ]]; then
    echo "=== System Prerequisites ==="
    quiet_apt_get update -qq
    quiet_apt_get install -y -qq curl wget git jq unzip zstd apt-transport-https \
        ca-certificates gnupg software-properties-common build-essential \
        sqlite3 openssh-client

    echo "=== Node.js LTS ==="
    if ! command -v node &>/dev/null; then
        # Signed keyring + explicit apt repo instead of piping the NodeSource
        # setup script into root bash (semgrep curl-pipe-bash: a MITM'd response
        # would execute as root). NODE_MAJOR pins the current LTS line because
        # NodeSource publishes no rolling LTS path (node_lts.x returns 404).
        NODE_MAJOR=22
        curl "${CURL_RETRY_OPTS[@]}" -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key -o /tmp/nodesource.gpg
        sudo gpg --yes --dearmor -o /usr/share/keyrings/nodesource.gpg /tmp/nodesource.gpg
        rm -f /tmp/nodesource.gpg
        echo "deb [signed-by=/usr/share/keyrings/nodesource.gpg] https://deb.nodesource.com/node_${NODE_MAJOR}.x nodistro main" | \
            sudo tee /etc/apt/sources.list.d/nodesource.list >/dev/null
        quiet_apt_get update -qq
        quiet_apt_get install -y -qq nodejs
    fi
    node --version && npm --version

    echo "=== PowerShell Core ==="
    if ! command -v pwsh &>/dev/null; then
        source /etc/os-release
        wget -q "https://packages.microsoft.com/config/ubuntu/${VERSION_ID}/packages-microsoft-prod.deb" -O /tmp/ms.deb
        quiet_run sudo dpkg -i /tmp/ms.deb && rm /tmp/ms.deb
        quiet_apt_get update -qq && quiet_apt_get install -y -qq powershell
    fi
    pwsh --version

    echo "=== GitHub CLI ==="
    if ! command -v gh &>/dev/null; then
        curl "${CURL_OPTS[@]}" -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | \
            sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg 2>/dev/null
        echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | \
            sudo tee /etc/apt/sources.list.d/github-cli.list >/dev/null
        quiet_apt_get update -qq && quiet_apt_get install -y -qq gh
    fi
    gh --version
fi

configure_github_cli() {
    # Codex exposes secrets only while setup runs. Store the credential in
    # gh's config so later agent and maintenance phases can use GitHub too.
    # gh gives environment tokens precedence over stored credentials, so both
    # variables must be removed before `auth login` writes the supplied token.
    local github_token="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
    unset GH_TOKEN GITHUB_TOKEN

    if [[ -z "$github_token" ]]; then
        echo "WARNING: GitHub CLI is installed but unauthenticated; set GITHUB_TOKEN in the Codex environment to enable PR and issue operations." >&2
        return 0
    fi

    if ! printf '%s\n' "$github_token" | gh auth login --with-token; then
        echo "WARNING: gh auth login failed; continuing without GitHub authentication" >&2
        unset github_token
        return 0
    fi
    unset github_token

    # Scope to the account just logged in: an unscoped `gh auth status`
    # checks every stored account on every known host and fails if any one
    # of them (unrelated to this token) is stale.
    if ! gh auth status --active --hostname github.com; then
        echo "WARNING: gh auth status failed; continuing without GitHub authentication" >&2
        return 0
    fi

    if ! gh api user --jq '.login' >/dev/null; then
        echo "WARNING: 'gh auth status' succeeded but 'gh api user' could not complete (transport failure, rate limit, or missing scope); this is not necessarily an authentication problem" >&2
        return 0
    fi

    if ! gh auth setup-git; then
        echo "WARNING: GitHub CLI authentication succeeded but 'gh auth setup-git' failed, so git HTTPS operations will not use the gh credential helper; the token itself is valid" >&2
        return 0
    fi

    echo "✓ GitHub CLI authenticated and configured for git operations"
}

if [[ "$REPO_ONLY" == false ]]; then
    configure_github_cli
fi

restore_origin_remote() {
    # Codex checkouts may omit origin. Add the canonical HTTPS remote only when
    # origin is absent so git fetch, push, and GitHub CLI repository discovery
    # work in later phases. An existing origin is left alone: bootstrapping a
    # fork or an alternate checkout must not silently repoint it at upstream.
    if git remote get-url origin &>/dev/null; then
        return 0
    fi
    git remote add origin https://github.com/rjmurillo/ai-agents.git
}

restore_origin_remote

repair_clone_defaults() {
    # Fresh remote-container clones are often shallow and have no
    # origin/HEAD. A shallow clone makes push-ref-policy refuse the first
    # push ("push validation requires complete Git history"); an unset
    # origin/HEAD defeats branch-context-policy's merge exemption. Both are
    # fixed by two git commands the same container class needed in three
    # separate sessions (issue #5288), so run them here instead of waiting
    # for a blocked commit or push. Each step is a no-op on a healthy clone
    # and non-fatal on failure: an offline bootstrap must still finish.
    if ! git remote get-url origin &>/dev/null; then
        return 0
    fi
    if [[ "$(git rev-parse --is-shallow-repository 2>/dev/null)" == "true" ]]; then
        git fetch --unshallow origin \
            || warn_incomplete unshallow "'git fetch --unshallow origin' failed; push-ref-policy will refuse pushes until it succeeds"
    fi
    if ! git symbolic-ref --quiet refs/remotes/origin/HEAD &>/dev/null; then
        git remote set-head origin -a \
            || warn_incomplete origin-head "'git remote set-head origin -a' failed; branch-context-policy cannot read origin/HEAD"
    fi
    return 0
}

repair_clone_defaults

# No later step needs these. Default mode drops them in configure_github_cli.
[[ "$REPO_ONLY" == false ]] || unset GH_TOKEN GITHUB_TOKEN

echo "=== Python uv ==="
CALLER_PATH="$PATH"
export PATH="$HOME/.local/bin:$PATH"
# Single source of truth for the interpreter version is the committed
# .python-version pin. Do not hardcode interpreter versions in this script;
# bump the pin instead.
PYTHON_PIN=""
if [[ -f ".python-version" ]]; then
    PYTHON_PIN="$(tr -d '[:space:]' < .python-version)"
fi

# Container images can ship a uv too old to know the pinned interpreter
# (uv 0.8.17 predates the CPython 3.14.x downloads). Detect by capability,
# not version compare: ask uv to resolve the pin against its download list,
# and re-run the standalone installer when it cannot. Never use
# `uv self update` here: that path queries the GitHub API and gets
# rate-limited on shared container egress IPs.
if ! command -v uv &>/dev/null; then
    install_uv
elif [[ -n "$PYTHON_PIN" ]] && ! uv python list "$PYTHON_PIN" 2>/dev/null | grep -q .; then
    echo "$(uv --version) cannot resolve Python ${PYTHON_PIN}; reinstalling latest uv"
    install_uv
fi
[[ "$REPO_ONLY" == true ]] || grep -q 'local/bin' "$HOME/.bashrc" 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
uv --version

echo "=== Python ${PYTHON_PIN:-(no .python-version pin)} ==="
if [[ "$REPO_ONLY" == false && -n "$PYTHON_PIN" ]]; then
    # Prebuilt interpreter download (seconds). The previous pyenv source
    # compile took minutes and blew the SessionStart hook budget on Claude
    # web containers, so the steps after it never ran. --default links
    # python3/python into ~/.local/bin so bare python3 resolves to the
    # pinned interpreter.
    uv python install --default "$PYTHON_PIN"
fi
[[ "$REPO_ONLY" == true ]] || python3 --version

echo "=== Python Dependencies ==="
if [[ "$REPO_ONLY" == true && ! -f "uv.lock" ]]; then
    echo "bootstrap-vm.sh --repo-only needs uv.lock at the repository root" >&2
    exit 2
fi
if [[ -f "uv.lock" ]]; then
    # Sync the project venv from the lockfile, dev extras included. Named
    # Lefthook jobs run validators through `uv run --frozen`, so .venv is the
    # environment that must exist for a push to validate without downloads.
    uv sync --frozen --extra dev
    echo "✓ Python dependencies synced into .venv (uv sync --frozen --extra dev)"

    if [[ "$REPO_ONLY" == true ]] && git config --show-scope --get-all core.hooksPath | grep -qvE '^(local|worktree)'; then
        # Other repositories use that folder too. An unscoped read sees includes.
        warn_incomplete git-hooks "core.hooksPath is set outside this repository, so the Git hooks were NOT installed. Ask the user first: removing it affects every repository. After it is removed, run: uv run --frozen lefthook install --reset-hooks-path"
    elif [[ -f "lefthook.yml" ]]; then
        uv run --frozen lefthook install --reset-hooks-path
        uv run --frozen lefthook check-install
        echo "✓ Lefthook installed"
    fi

    if [[ "$REPO_ONLY" == true ]]; then
        install_gate_deps
        warn_if_uv_is_shadowed
        report_done
        exit 0
    fi

    # Put the project venv first on PATH for this run and future shells so
    # bare `python3 scripts/...` invocations (AGENTS.md, CI docs) resolve to
    # the synced environment. Installing project deps into the interpreter
    # itself is not an option: uv-managed interpreters are PEP 668
    # externally-managed and uv refuses to modify them. The venv is the one
    # environment that has the project deps.
    VENV_BIN="$(pwd)/.venv/bin"
    export PATH="$VENV_BIN:$PATH"
    grep -qF "$VENV_BIN" "$HOME/.bashrc" 2>/dev/null \
        || echo "export PATH=\"$VENV_BIN:\$PATH\"" >> "$HOME/.bashrc"

    # Verify key tools are available through the project environment
    if uv run --frozen ruff --version &>/dev/null; then
        echo "✓ ruff $(uv run --frozen ruff --version) available for Python linting"
    fi
    if uv run --frozen pytest --version &>/dev/null; then
        echo "✓ pytest $(uv run --frozen pytest --version 2>&1 | head -1) available for Python testing"
    fi
elif [[ -f "pyproject.toml" ]]; then
    echo "Installing Python dependencies from pyproject.toml..."
    # Non-fatal: when python3 resolves to a uv-managed interpreter this
    # fails under PEP 668 (externally managed), and `set -e` would abort
    # the rest of bootstrap. This repo always has uv.lock, so this branch
    # only serves forks or derivatives without a lockfile.
    if uv pip install --system -e ".[dev]"; then
        echo "✓ Python dependencies installed"
    else
        echo "⚠ uv pip install --system failed (PEP 668 externally-managed interpreter?); run 'uv venv && uv pip install -e .[dev]' instead"
    fi
else
    echo "⚠ No pyproject.toml found, skipping Python dependency installation"
fi

echo "=== markdownlint-cli2 ==="
# Match the version .github/actions/setup-code-env/action.yml installs in CI.
MARKDOWNLINT_CLI2_VERSION="0.23.1"
# `--help` exits 2 but its first line is the version banner. `--version` is
# not a flag: the CLI treats it as a glob and lints the working directory.
markdownlint_cli2_pinned() {
    local banner
    banner=$(markdownlint-cli2 --help 2>/dev/null || true)
    [[ "${banner%%$'\n'*}" == "markdownlint-cli2 v${MARKDOWNLINT_CLI2_VERSION} "* ]]
}
if markdownlint_cli2_pinned; then
    echo "markdownlint-cli2 $MARKDOWNLINT_CLI2_VERSION already installed; skipping"
else
    if command -v npm &>/dev/null; then
        NPM_PATH=$(command -v npm)

        # Check if npm is from nvm (user-writable prefix)
        NPM_PREFIX=$(npm config get prefix 2>/dev/null || echo "")

        if [[ "$(id -u)" -eq 0 ]]; then
            # Running as root - use npm directly with absolute path
            "$NPM_PATH" install -g "markdownlint-cli2@${MARKDOWNLINT_CLI2_VERSION}"
        elif [[ "$NPM_PREFIX" =~ \.nvm ]]; then
            # nvm installation - prefix is user-writable, no sudo needed
            "$NPM_PATH" install -g "markdownlint-cli2@${MARKDOWNLINT_CLI2_VERSION}"
        else
            # System npm - use sudo with safe PATH and absolute npm path
            NPM_DIR=$(dirname "$NPM_PATH")
            SAFE_PATH="${NPM_DIR}:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
            sudo env "PATH=$SAFE_PATH" "$NPM_PATH" install -g "markdownlint-cli2@${MARKDOWNLINT_CLI2_VERSION}"
        fi
    else
        echo "npm not found. Please install Node.js (which includes npm) from https://nodejs.org or via your package manager, then re-run this script to complete markdownlint setup." >&2
        exit 1
    fi
    if ! markdownlint_cli2_pinned; then
        echo "WARNING: markdownlint-cli2 on PATH is not $MARKDOWNLINT_CLI2_VERSION after install; another copy may shadow it." >&2
    fi
fi

echo "=== Pester ==="
# Skip the PSGallery round-trip (~1-2 min) when the pinned version is already
# installed. The pin must match the Prerequisites in CONTRIBUTING.md.
PESTER_VERSION="5.7.1"
if pwsh -NoProfile -Command "if (Get-Module -ListAvailable -Name Pester | Where-Object Version -eq '$PESTER_VERSION') { exit 0 }; exit 1" &>/dev/null; then
    echo "Pester $PESTER_VERSION already installed; skipping"
else
    pwsh -NoProfile -Command "
        Set-PSRepository -Name PSGallery -InstallationPolicy Trusted
        Install-Module -Name Pester -RequiredVersion $PESTER_VERSION -Force -Scope CurrentUser
    "
fi

echo "=== powershell-yaml ==="
POWERSHELL_YAML_VERSION="0.4.12"
if pwsh -NoProfile -Command "if (Get-Module -ListAvailable -Name powershell-yaml | Where-Object Version -eq '$POWERSHELL_YAML_VERSION') { exit 0 }; exit 1" &>/dev/null; then
    echo "powershell-yaml $POWERSHELL_YAML_VERSION already installed; skipping"
else
    # Trust PSGallery here too: with the Pester install skipped on warm
    # containers, this branch can no longer rely on the Pester block having
    # set the policy first.
    pwsh -NoProfile -Command "
        Set-PSRepository -Name PSGallery -InstallationPolicy Trusted
        Install-Module -Name powershell-yaml -RequiredVersion $POWERSHELL_YAML_VERSION -Force -Scope CurrentUser -EA SilentlyContinue
    " 2>/dev/null || true
fi
# PowerShell installs module versions side by side and an unqualified
# import loads the highest one. Remove other user-installed versions so the
# pin is the version that resolves, then confirm which version wins.
pwsh -NoProfile -Command "
    Get-InstalledModule -Name powershell-yaml -AllVersions -EA SilentlyContinue |
        Where-Object { \$_.Version -ne [version]'$POWERSHELL_YAML_VERSION' } |
        ForEach-Object { Uninstall-Module -Name powershell-yaml -RequiredVersion \$_.Version -Force -EA SilentlyContinue }
" &>/dev/null || true
if ! pwsh -NoProfile -Command "\$top = Get-Module -ListAvailable -Name powershell-yaml | Sort-Object Version -Descending | Select-Object -First 1; if (\$top -and \$top.Version -eq [version]'$POWERSHELL_YAML_VERSION') { exit 0 }; exit 1" &>/dev/null; then
    echo "WARNING: powershell-yaml resolves to a version other than $POWERSHELL_YAML_VERSION; a copy outside CurrentUser may shadow it." >&2
fi

echo "=== Git Configuration ==="
git config --global core.autocrlf input

echo "=== Linting Tools ==="
# actionlint: pinned to v1.7.11 with checksum verification
ACTIONLINT_VERSION="1.7.11"
if ! command -v actionlint &>/dev/null; then
    ARCH="$(uname -m)"
    case "$ARCH" in
        x86_64)  AL_ARCH="amd64"; AL_SHA256="900919a84f2229bac68ca9cd4103ea297abc35e9689ebb842c6e34a3d1b01b0a" ;;
        aarch64) AL_ARCH="arm64"; AL_SHA256="21bc0dfb57a913fe175298c2a9e906ee630f747cb66d0a934d0d4b69f4ee1235" ;;
        *) echo "Unsupported architecture: $ARCH" >&2; exit 1 ;;
    esac
    AL_TARBALL="actionlint_${ACTIONLINT_VERSION}_linux_${AL_ARCH}.tar.gz"
    AL_URL="https://github.com/rhysd/actionlint/releases/download/v${ACTIONLINT_VERSION}/${AL_TARBALL}"

    mkdir -p "$HOME/.local/bin"
    TMP_DIR=$(mktemp -d)
    curl "${CURL_RETRY_OPTS[@]}" -fsSL "$AL_URL" -o "$TMP_DIR/$AL_TARBALL"
    echo "${AL_SHA256}  $TMP_DIR/$AL_TARBALL" | sha256sum --check --strict
    tar -xzf "$TMP_DIR/$AL_TARBALL" -C "$TMP_DIR" actionlint
    install -m 755 "$TMP_DIR/actionlint" "$HOME/.local/bin/actionlint"

    if ! command -v actionlint &>/dev/null; then
        echo "actionlint installation failed: binary not found on PATH" >&2
        exit 1
    fi
fi
YAMLLINT_VERSION="1.38.0"
yamllint_pinned() {
    [[ "$(yamllint --version 2>/dev/null || true)" == "yamllint ${YAMLLINT_VERSION}" ]]
}
if yamllint_pinned; then
    echo "yamllint $YAMLLINT_VERSION already installed; skipping"
else
    # `uv tool install` puts the yamllint shim into ~/.local/bin (on PATH);
    # a `uv pip install` into the uv-managed interpreter would land the
    # entry point in the interpreter's own bin dir, off PATH.
    # --force replaces an older uv-managed yamllint in place.
    uv tool install --quiet --force "yamllint==${YAMLLINT_VERSION}"

    if ! command -v yamllint &>/dev/null; then
        echo "yamllint installation failed: binary not found on PATH" >&2
        exit 1
    fi
    if ! yamllint_pinned; then
        echo "WARNING: yamllint on PATH is not $YAMLLINT_VERSION after install; another copy may shadow it." >&2
    fi
fi

echo "=== Environment ==="
grep -q 'SKIP_AUTOFIX' "$HOME/.bashrc" 2>/dev/null || echo 'export SKIP_AUTOFIX=0' >> "$HOME/.bashrc"
export SKIP_AUTOFIX=0

# Last, so a slow registry delays no other step here.
install_gate_deps
report_done
