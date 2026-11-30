# TypeScript anti-slop rule sources

These development-only rules are vendored from the following revisions.

- Anti-slop by Dillon Mulroy, MIT, [63dbb09f73438e550a6991dc6d778f979ffbf183](https://github.com/dmmulroy/anti-slop/tree/63dbb09f73438e550a6991dc6d778f979ffbf183). The original MIT license is in `anti-slop/LICENSE`.
- Factory Infrastructure Team, Apache-2.0, [e713ca4f0376c4389a80a8dff23da368a487e8f5](https://github.com/Factory-AI/eslint-plugin/tree/e713ca4f0376c4389a80a8dff23da368a487e8f5). The original Apache-2.0 license is in `factory/LICENSE`.

Anti-slop's generic plugin, shared helpers, and vendored ESLint Stylistic
component are copied byte-for-byte from the pinned revision. The Stylistic
license and upstream attribution are in `anti-slop/vendor/eslint-stylistic/`.

Factory's custom rule modules and registry are copied byte-for-byte. The
local `factory/oxlint-plugin.cjs` registers the upstream registry with Oxlint.
The published npm package also installs plugins and configurations for Next.js,
React, Jest and ESLint, which the custom rules do not import.

The local `oxlint.json` selects 17 generic Anti-slop rules, its native
Oxlint dependency, and the 12 framework-independent Factory rules. The
Effect, React, API-route and Jest rule groups are not enabled. The upstream
dictionary rule is disabled because its alias analysis can recurse without
termination. Factory's filename rule uses its published `ignoredFiles`
option for `constants.ts` and `constants.tsx`.
