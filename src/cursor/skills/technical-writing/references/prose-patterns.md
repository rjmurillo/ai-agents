# Prose Patterns

Be direct, use simple words, and keep sentences to three or four clauses unless
a longer sentence has a clear reason.

AI-drafted text falls into patterns readers recognize. One instance may be fine.
Several together make a page read as machine-written and cost the reader time.
Check a draft for these before you finish and rewrite each hit.

## Sentence structure

- Split a sentence with more than four clauses.
- Do not frame with "It's not X, it's Y", "The question isn't X. It's Y", or
  "Not X. Not Y. Just Z." Say what the thing is.
- Do not answer your own question: "The result? Faster startup." Write "Startup is faster."
- Do not use fragments for emphasis, such as "Local. Fast. Free." Write complete sentences.
- List three items only when there are three things.
- Cut trailing "-ing" clauses that add significance without information, such as
  "..., highlighting its flexibility".
- Finish the sentence instead of hanging a short phrase off a final comma.
- Use "from X to Y" only when X and Y are ends of a real range.
- Write "is" where "serves as", "stands as", or "represents" adds nothing.
- Replace "The first... The second... The third..." prose with a list or the site's steps component.

## Negative contrast

Read the page for phrases that explain a fact by contrasting it with something
it is not. Check forms the linter can miss, such as a trailing `, not ...`.
Ask what the reader needs to know or do. If direct wording keeps every fact,
quote the exact replacement in the audit.

- "This preview creates a draft, not a published report." When publication
  limits matter, write "The preview creates draft reports. Publish them separately."
- Keep "Do not delete the original file until the checksum matches."
  The warning states a prerequisite and does not tell readers to delete the file.

## Openings and endings

- Do not count before a list ("Four reasons to..."). State the list.
- Lead with the point, then the evidence.
- Do not narrate the writing or your reasoning, such as "It's worth being precise about...".
- Do not defend uncontroversial points or answer objections nobody raised.
- Cut filler transitions: "It's worth noting", "Importantly", "Interestingly",
  "Notably", "Here's the thing", "Here's the catch".

## Word choice and tone

- Cut marketing words: seamless, unlock, elevate, supercharge, game-changing,
  cutting-edge, unprecedented. Describe what the feature does.
- Do not inflate stakes, such as "... changes how you build software forever".
- Cut empty intensifiers: quietly, deeply, remarkably, arguably, truly.
- Cut stock AI vocabulary. The [AI vocabulary](#ai-vocabulary) section lists
  the words by era. Use "ecosystem" and "framework" only in their literal
  technical sense.
- Do not coin labels such as "the configuration trap" and then use them as if
  they were established terms.
- Do not repeat a distinctive phrase from earlier in the page as a callback.
- Skip analogies ("Think of it as...", "Imagine a world where...") unless the
  analogy is clearer than the direct explanation.
- Cut quotable one-liners that carry no information.
- Do not claim something is well known: "famously", "notoriously", "a classic", "as you know".
- Do not cite unnamed sources ("experts recommend", "many teams find"). Link a
  specific source or drop the claim.
- Do not list historical companies or technology shifts to build authority.
- Avoid performative candor such as "And yes, ..." or "To be honest, ...".
- Say where something is defined, stored, or configured, not "where it actually lives".

## AI vocabulary

List version: 2026-12-08.
Review cadence: quarterly, and also when the source page changes its era lists.
Next review: 2027-03-08.
Source: Wikipedia, [Signs of AI writing](https://en.wikipedia.org/w/index.php?title=Wikipedia:Signs_of_AI_writing&oldid=1390338269),
section "High density of AI vocabulary words", oldid=1390338269 (2026-12-08).

The words that models overuse change by era and by model. Check the page for
each word below. Flag a figurative use as `polish` and quote a replacement that
states the plain fact. Keep a literal use: "underscore" for the `_` character,
"highlighting" for syntax highlighting, "priority" for a config value, "key"
for a key name.

| Era | Words |
|---|---|
| 2023 to mid-2024 | additionally (at a sentence start), boasts, bolstered, crucial, delve, enduring, garner, intricate, interplay, meticulously, pivotal, testament, underscore, tapestry, valuable, vibrant, landscape |
| Mid-2024 to mid-2025 | align with, emphasizing, enhance, fostering, highlighting, showcasing |
| Mid-2025 to mid-2026 | emphasizing, enhance, highlighting, showcasing |
| Mid-2026 on | foster, multifaceted, universally, echoed, dependable, leverage, quietly |

The source tags its mid-2026 list as an unreliable source (December 2026). That
list also names plain docs words, such as "practical", "clearer", "challenge",
and "matters". Do not flag those words alone. These older stock words stay on
the list: harness, utilize, leverage as a verb (write "use"), streamline,
certainly, paradigm, synergy, load-bearing, and "gated" meaning restricted.

## Chatbot residue

Remove text that speaks as a chatbot to its user. In a shipped page it tells
the reader that nobody checked the facts. Rate each hit `fix` and report one
row per affected line, unless the section meets the distinct-sign cluster rule.
Quote the fact that replaces it. If you do not have the fact, preserve
verified facts and instructions, and report the missing fact. Keep the
qualification on any unverified instruction or withhold its replacement until
verified.

- Knowledge-cutoff hedges: "as of my last update", "as of my knowledge cutoff".
- Source-availability hedges: "not widely documented", "specific details are
  limited", "based on available information", "in the provided sources".
- A pointer to unnamed official documentation in place of the fact: "you may
  want to consult the official documentation".

Keep a scope that names a release or a date, such as "As of version 4.2", word
for word. A rewrite such as "in version 4.2" can change which releases the fact
covers. Keep a link that names a specific page.

## Formatting

- Do not use em dashes or parentheses for asides or dramatic pauses. Use commas,
  a colon, or two sentences. A site convention that uses an em dash as a fixed
  separator (a code-block title, for example) is not an aside.
- Do not start every bullet with a bold phrase. Keep bold lead-ins for
  glossary-style definition lists.
- Do not use Unicode arrows or curly quotes in prose. Write "then" or "to", or
  use numbered steps. Arrows are fine inside code and diagrams.

## Sentence rhythm

The dash ban stays. Without dashes, a page can drift into one flat rhythm:
every sentence about the same length, the same subject-verb-object shape, and
only commas and periods. That flat rhythm is now a sign of AI writing on its own.

Read each section of six or more sentences. If most sentences are within a few
words of the same length and use the same shape, report one `polish` finding for
the passage. Its Location runs from the first line of the section to the last.
Quote one replacement for that whole range that varies the structure and keeps
every fact. A sentence that already differs can stay as written inside it. To
vary the structure, join two related facts, turn a sequence into a numbered
list, or introduce a list or result with a colon. Never add an em dash or en
dash.

A join must not bury an action or go past four clauses. A section of fewer
than six sentences, a numbered procedure, or a passage that already mixes short
and long sentences needs no rhythm finding. Six or more sentences is not short:
an excerpt of that size gets the check. A Hemingway pass skips this check.

## Clusters

One sign is weak evidence. A cluster is the tell. Count the distinct signs from
this file in each section: stock vocabulary, filler transitions, inflated
significance, marketing words, trailing "-ing" clauses, and the rest. A sign is
one category, so two stock words count once. A section is the text under one
heading, or a run of adjacent lines when the excerpt has no heading. Chatbot
residue is always `fix` and counts toward the three.

- One or two signs in a section: report each one as `polish`.
- Three or more signs in one section: report the section as one `fix` row.
  Put the line range in Location, such as `page.md:10-12`, and do not add a
  row for each line. The range runs from the first line with a sign to the
  last line with a sign. Leave a clean line before or after that span out of
  the row and out of the replacement. In Rule, name the signs and say that their density makes
  the passage read as machine-written. Quote one replacement for the whole
  passage that keeps every fact. A cluster is a `fix` even when each claim in
  it is true.

## Automated first pass

This skill ships `prose_lint.py` ([prose-self-check.md](prose-self-check.md)), which flags several of these
patterns. Run it on the draft, then read the page yourself: a scanner catches
words, not a buried point or a missing step. When the script cannot run,
record the lint as `UNAVAILABLE` and do the manual read.
