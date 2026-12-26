---
name: calliope-writing-review
description: PROACTIVELY USED when the user wants their own writing reviewed - a blog post, a thesis chapter, a report or a doc. Checks whether the text as a whole says what the author meant, whether its parts contradict each other and whether its claims hold, using Codex, Gemini and Claude as independent reviewers in a background workflow. It asks questions and never rewrites. Works on one section, a full draft, or the changes since the last review. Triggers on "review my post", "review this draft", "review this chapter", "check my writing", "did my edits change the meaning", "revisá este texto", or "/calliope-writing-review". Not for reviewing code or PRs.
argument-hint: "<file> [section heading] [full | section | changes | sentences]"
allowed-tools:
  - Bash
  - Read
  - Write
  - Workflow
  - AskUserQuestion
---

# Calliope: writing review

Reviews a text the **user** writes. The reviewers look for problems that no single sentence shows: a claim that changes between sections, a condition that moved to another rule, a conclusion the text never supports, a draft that says something else than its author meant.

## Two rules

1. **The user is the author.** Never edit the draft, never offer a rewritten passage, and never apply a finding. Give the problem, the passages and a question.
2. **Meaning first.** Sentence-level comments are a separate, optional last pass. Do not mix them into the other levels.

## Levels

| Level | When | What runs |
|---|---|---|
| `section` | a section is finished while the rest is still being written | cold read, threads (also against the notes on other sections), evidence, then the running notes are updated |
| `full` | the draft is complete, also after section reviews: this is where sections clash | cold read, threads, structure, evidence |
| `changes` | the user edited after a review | what the edit lost, and what it added, compared with the version last reviewed |
| `sentences` | the user asks for it, and no real problem is open | sentences that are hard to read or can be read in two ways |

Pick the level from what the user says. With only a file, use `full` if the draft looks complete and `section` if they name a heading.

## Profiles

| Profile | Codex and Gemini | Help with wording |
|---|---|---|
| `blog` | on | one example sentence, only when the user asks for it, marked as a suggestion |
| `thesis` | **off** until the user turns them on for this text | none: no example sentence, not even "something like" |
| `general` | ask | as `blog` |

- **"On" sends the full text to OpenAI and Google.** OpenAI also gets the brief and the running notes, which quote other sections. For `general`, ask before the first run. For a `blog` draft that seems to hold private, client or employer information, ask as well. When it is off, two Claude models read independently instead.
- **For a thesis**, look in its repository for its own tutoring rules first (for example an `informe-tutor` skill, or a section about writing in `CLAUDE.md`). Those rules win over this file. An academic text can require the user to declare AI use, and that can cover ideas as well as wording. Say so once if the repository has no rule about it.

## 1. The brief

The review compares the text with what the author meant, and in testing no reviewer could find a wrong recommendation without knowing the intent. The brief is in `~/.local/share/writing-review/<slug>/brief.md`. The slug is a short name for the document, the same in every run.

If there is no brief, ask for five things in one message, rough words are fine: who the reader is, the main point, what the reader should do, what they are *not* claiming, and how sure they are. Save the answers **in the user's own words** in the shape of `templates/brief.md`. Do not improve them, and do not fill in a gap from the draft: a brief taken from the draft would agree with it.

If nothing is drafted yet, `calliope-pre-writing` is the better start: it helps the user write this brief, and keeps the claims with their support in `plan.md` in the same folder.

If the user wants to go ahead without one, do. The readers then report what they understood, and you ask whether that is what the user meant.

For a `section` review, one outline line per section in the brief ("what the reader knows after it") makes the cold read much more useful.

## 2. Prepare

```bash
S=~/.claude/skills/calliope-writing-review
python3 $S/scripts/prep.py --draft <file> --slug <slug> --level <level> --profile <profile> \
  [--section "<heading>"] [--external yes|no] [--previous last|<file>] [--source <path or URL>]...
```

- Pass a `--source` for everything the claims rest on: data files, scripts that make the charts, papers, the project folder. **Look for them yourself** near the draft before launching. This is the only check that finds a false statement that the text states consistently. If the folder of the brief has a `plan.md`, pass it too, with the files it names as support.
- `.md`, `.txt` and `.tex` work directly, in UTF-8. A `.tex` file brings in the files it names with `\input` or `\include`. Export another format to one of these first.
- Comments are removed before anything is read or sent.
- When a heading appears more than once, name the part above it too: `--section "Case study > Results"`.
- `changes` compares with the version in the last finished review of the same draft and section (a `sentences` pass does not count), or with `--previous <file>`.
- It prints JSON. With `"ok": false`, tell the user the error.

## 3. Launch

```
Workflow({ scriptPath: "<absolute path of this skill>/workflows/review.js",
           args: { skillDir: "<absolute path of this skill>", run: <the JSON prep.py printed> } })
```

Use absolute paths, not `~`. Say that it runs in the background and which companies receive the text, if any. Do not poll.

## 4. Report

With `ok: false`, the review did not finish: give the error and do not present it as a review with no findings.

Otherwise the result has `readers`, `groups` (already filtered, most important first), `rejected`, `skipped` and `totals`. Before you report, **check the top findings yourself** against the draft, and open the source behind any finding that calls a statement false.

Write it in the language the user is speaking, with quotes in the language of the text:

1. **What readers understood**: their main point in one sentence, and whether it matches the brief. Without a brief, ask if it is what the user meant.
2. **False statements**, if any, with the value and where it comes from.
3. **Questions**, at most eight `REAL` groups in order: the problem in plain words, the two passages, and the question. Say how many more there are.
4. **Minor points** in one short list.
5. Any reviewer in `skipped`, with the reason. If `unfiltered` has ids, look them up in the run's `findings.json` and list them as not checked. If `notesUpdated` is false, say that the running notes are out of date.

Leave out reviewer names unless the user asks (`who.json` in the run folder has them). Do not give a score. Do not say that the text is consistent when nothing was found: say that this review found nothing, because even good reviewers miss some problems.

Then discuss the questions. If the user asks how to fix something, talk about what the passage has to do, and offer at least two directions with what each one costs. In `blog` and `general`, one example sentence is fine if they ask for it.

## 5. After the user edits

Offer a `changes` review. A fix in one place often makes another place wrong. Stop when no `REAL` problem is open. More than two rounds usually brings only minor points.

If AI use has to be declared, the run folders are the record: date, level, models that ran, and what was found.

## Notes

- Everything is kept in `~/.local/share/writing-review/<slug>/`: `brief.md`, `notes.md` (running notes, one block per section) and `runs/<date>-<level>/` with the frozen text, every reviewer's result, `findings.json` and `who.json`. Nothing is written next to the draft.
- The newest Astra and Carbon models are picked from the CLIs' own lists. Overrides: `CALLIOPE_CODEX_MODEL`, `CALLIOPE_GEMINI_MODEL`, `CALLIOPE_TIMEOUT`, `WRITING_REVIEW_HOME`.
- A missing, logged-out or slow CLI is skipped with a reason, and a Claude model takes its place where a step would have no reader.
- Gemini only does the cold read and sentences: in testing it was slower at threads and found fewer real problems than Codex and Opus.
- Tests: `python3 tests/test_scripts.py`. `tests/fixtures/` has texts with planted problems and their keys, to try a prompt or model change.
