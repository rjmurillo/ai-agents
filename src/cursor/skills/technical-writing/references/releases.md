# Check a page against the latest release

Readers run the latest release, not your branch. In a repository that ships
versioned releases, code on your branch can be right and still wrong for them.

1. Find the latest stable tag: `git tag --sort=-v:refname`. With no tags, fetch
   them or read the changelog. Report `UNAVAILABLE` when neither names a release.
2. List what the release lacks. `git diff --name-status <tag> -- <source> <docs>`
   marks each new file `A`, and `git diff <tag> -- <source file>` shows new
   options, messages, and defaults. Search the page for each new name, in links
   too. Then check that the tag has each behavior, count, and default the page
   states.
3. Where the release differs, say what the release does and which versions have
   the new behavior, such as "Not in 2.3.0". Do not promise a future version.
