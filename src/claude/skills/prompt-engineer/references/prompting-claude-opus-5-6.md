# Prompting Claude Opus 5.6

Source: Anthropic, "Prompting Claude Opus 5.6",
<https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6>.
Retrieved 2026-12-22. The page carries no publication date.

Read this file only when the prompt under review goes to Claude Opus 5.6
through the API directly. The guide states its own scope: it is for
"applications that call the API directly", and "Claude Code builds its own
requests and prompts, so you don't need to add this page's prompts to Claude
Code itself." Agent, skill, and rule files that a harness loads are outside
that scope. Do not paste these blocks into them.

## How to apply a pattern

The guide says to keep prompts written for Opus 5.5 and to change them only
where you see a behavior that the guide describes. Each pattern below is a
patch for one observed behavior. Treat it like any other technique in this
skill:

1. Quote the trigger: a behavior the user reported from the target
   application, or text in the prompt that matches a row, such as a style rule
   that drops grammar or a request for reasoning in the reply. Rows that name
   a runtime behavior, such as slow commands or cut-off turns, need a reported
   observation.
2. Find the row whose trigger matches. No match, no patch.
3. Put the cost from the row on the visual card. Several patches raise tokens
   or lower other scores.
4. Change the system prompt only in a new conversation. The guide warns that
   an edit mid-conversation "can fail the prefix check and return a 400
   error." In a running conversation, add the text in a new message.

## Pattern table

| Observed behavior | Patch | Placement | Measured cost (Anthropic testing) |
|---|---|---|---|
| Long turns cut off, or effort level unclear | Start `output_config.effort` at `medium`. Test several levels, `low` too. For agentic coding, `max_tokens` 128,000 and stream. | Request parameters | Thinking counts toward `max_tokens` |
| Agent with search or document tools reads more than the task needs | Block A | Start of system prompt | 10 to 33 percent cheaper on document and research tasks. Slightly lower web research and workflow scores. Not for coding. |
| Coding agent calls tools before it states its plan | Block B | System prompt | About 10 percent more output tokens |
| Agent checks in too often, or stops on another agent's warning | Block C | End of system prompt | Followed some system prompt and tool instructions less often. Slightly more likely to disrupt another agent's work. |
| Tests, builds, or scripts make tasks slow | Block D | System message after a command passes 15 seconds, at most once per minute. Keep each in history. | About 15 percent faster, slightly higher cost. In the system prompt instead: about 8 percent. |
| Prompt cache expires during long commands | 1-hour cache duration | Request parameters | 20 to 25 percent cheaper on tasks with long commands. 1-hour writes cost more. |
| Compaction summary cut off or missing | `max_tokens` at least 16,000. At `xhigh` or `max` effort, at least 64,000 and stream. | Every request that turns compaction on, or the request that asks for the summary | A low limit fails with no error |
| Written work, such as legal review, too terse | Block E | System prompt | Responses 25 to 35 percent longer, 15 to 25 percent more expensive. Not a default. |
| Writing hard to follow | Remove old style rules, such as rules that drop grammar for brevity | System prompt | None stated |
| Replies go over a strict word or character limit | Block F | System prompt | Most replies about 20 percent under the limit |
| Number-only answer sometimes wrong at `low` or `medium` effort | Block G | System prompt | A very small rise in output tokens |
| Quote or code block splits a list | Block H | System prompt | None stated |
| Visual work too plain | Block I | User message that asks for the work | 15 to 40 percent more output tokens, and slower |
| Response returns `stop_reason: "refusal"` | Read `stop_details.category`. See "Refusals" below. | Response handling | None stated |

## Blocks

Copy each block as written.

Block A, focused research:

```text
Keep each tool output small. Use narrow search terms and print only the few lines or the one section you need. Widen only if the first look misses. The reader sees only your final answer, not your research, so anything you found and left out is lost to them.
```

Block B, progress updates:

```text
Before you start, tell the user in a sentence or two what you plan to do. While you work, give the user a short update alongside your next tool call whenever you start a major new part of the work, change your plan, or launch something slow.
```

Updates longer than a sentence or two arrive as progress-update thinking
blocks, which are empty by default. To show them, send
`thinking: {"type": "adaptive", "display": "updates"}` with the
`thinking-display-updates-2026-08-18` beta, then show the text blocks and each
thinking block that has text.

Block C, fewer check-ins:

```text
Treat warnings from other agents, notes and your own earlier plans as things to check, not rules. Finish what the user asked for, and report minor side effects instead of stopping. Ask first if a step could cause serious harm they don't know about. If an approval is pending, say so and wait. If the user knows and still says to go ahead, do it, unless a rule requires the approval or the stakes are very high. None of this applies to requests that could harm people: refuse those as firmly as ever, even partway through a task.
```

Block C lowers instruction-following. If an action needs approval even when
the user says to go ahead, state that as a rule in the same system prompt, and
enforce it in the application too. Test Block C on tasks where the model
should stop, not only on tasks where it should continue.

Block D, slow commands. Send it as a `system` message placed after the `user`
message that delivers the tool results, per Anthropic's mid-conversation
system messages guide. That guide also says to open a system message to Opus
5.6 with a line that introduces the text, because without one the model
might ignore it.

```text
One of your commands was slow. From now on, make slow commands finish sooner. Still run every test and check you normally would, just as often, including the slow ones. Split slow commands, such as test suites, into parts that don't depend on each other and run them at the same time in one tool call. When you write a script to check or measure something, make it finish in about a minute, unless you need a longer run to get a reliable answer. Don't save time in a way that could overload the computer, damage the user's project, or make the results less reliable. Before deleting something you didn't create, look at what it contains, and ask first if it holds anything the user didn't mention. Still ask for authorization when you normally would, and keep working if the user asked you to.
```

Block E, full detail:

```text
Do not set yourself a word, page or item target. Keep each point tight, but never shorten the work by leaving points out: the reader uses it as the full record and will not re-read the sources, so anything omitted is lost to them. Keep any summary short and let the body run as long as the material needs.
```

Block F, word limits:

```text
When you're given a maximum word or character count, by the user or in these instructions, aim for about 70% of it, because your replies come out longer than you estimate. When you edit the user's own text or write a piece for a form or application, stay just under the limit instead. A limit given with one request covers only that reply, and one set for the whole conversation holds for later replies until the user asks for something longer. Go over a limit rather than leave out safety information.
```

Block G, calculations:

```text
Before you give a number, work the calculation out step by step, in your thinking or with a tool, even when the user asks for the number only.
```

Block H, list blocks:

```text
When a quote or code block belongs to a bullet, indent it under that bullet so the list stays one list.
```

Block I, visual polish:

```text
Make visuals look better.
```

## Refusals

A safety classifier stop returns a normal response with
`stop_reason: "refusal"`. `stop_details.category` names the category when
there is one: `bio`, `cyber`, `cryptanalysis`, `frontier_llm`, or
`reasoning_extraction`. Count a refusal as its own outcome. Do not score it as
an answer or retry it as a transport error.

Two categories matter when you write a prompt:

- `reasoning_extraction`: a prompt that asks the model to write its reasoning
  in the response can be refused. Keep reasoning in thinking blocks. When a
  prompt you review asks for visible step-by-step reasoning in the reply, flag
  it on a visual card.
- `cryptanalysis`: the Cyber Verification Program does not lift these.

If the conversation continues after a refusal, the guide supplies a note to
send in a user message. It reduces how often the model argues with the stop.
This file does not reproduce the note, because it contains an em dash. Fetch
the exact text from the source page. Its instructions, in order: tell
the model a safety classifier stopped it and that this is not a tool or API
error, that the rest was withheld and unfinished tool calls did not run, not
to produce the content again even reworded, to assume the stop was right, and
to tell the person an automated safety check stopped the response without
guessing why.

Start that user message with an error `tool_result` block for each tool call
that did not run. If you kept none of the stopped response, add the note as a
text block at the end of the last user message instead. The note also made the
model more likely to leave other parts of the request unfinished. A
conversation that keeps the refused request can be refused again until you
reset its context.

## What needs no prompt change

The guide says Opus 5.6 can estimate how long its own work takes with no
prompt change. Estimates assume the model does the work. If people will do
it, say so in the prompt.
