# Check a page against the latest release

Readers run the latest release, not your branch. In a repository that ships
versioned releases, code on your branch can be right and still wrong for them.

1. Find the latest stable tag. Your clone can lack new tags, so ask the remote:
   `git ls-remote --tags --refs --sort=-v:refname origin`. In a fork, use the
   upstream remote. Skip pre-releases such as `v2.4.0-rc.1`, which sort first.
   Get a tag you lack with `git fetch origin tag <tag>`.
   - The remote does not answer, or lists no tags: use the newest stable tag in
     `git tag --sort=-v:refname`, and say you could not check for a newer one.
   - You have no tag to open: report the comparison as `UNAVAILABLE`, even when
     a changelog names a version.
2. List what the release lacks. `git diff --name-status <tag> -- <source> <docs>`
   marks each new file `A`, and `git diff <tag> -- <source file>` shows new
   options, messages, and defaults. Search the page for each new name, in links
   too. Then check that the tag has each behavior, count, and default the page
   states.
3. Where the release differs, say what the release does and which versions have
   the new behavior, such as "Not in 2.3.0". Do not promise a future version.
