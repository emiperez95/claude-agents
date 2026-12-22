# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Purpose

This repository is a **private workspace** for developing and managing Claude Code plugins (agents, commands, and skills). It combines:

- **Private plugins** (root level): Personal plugins not intended for public distribution
- **Public plugins** (cc-toolkit submodule): Shareable plugins distributed via the Claude Code marketplace

## Repository Structure

```
03-agents/                          # Private workspace (this repo)
├── cc-toolkit/                     # Public submodule → github.com/emiperez95/cc-toolkit
│   ├── agents/*/agents/*.md        # Public agents (nested plugin format)
│   ├── commands/*/commands/*.md    # Public commands (nested plugin format)
│   ├── skills/*/skills/*/SKILL.md  # Public skills (nested plugin format)
│   ├── hooks/*/hooks/hooks.json    # Public hook plugins (installed via /plugin)
│   └── .claude-plugin/marketplace.json
├── agents/                         # Private agents (flat files)
├── commands/                       # Private commands (flat files)
│   └── jira-status.md
├── skills/                         # Private skills (folders with SKILL.md)
├── install-agents.sh               # Installs from both sources
└── uninstall-agents.sh
```

## Plugin Inventory

### Public Plugins (cc-toolkit)
Distributed via `/plugin marketplace add emiperez95/cc-toolkit`

| Type | Name | Description |
|------|------|-------------|
| Agent | atlas-jira-analyst | Fetches Jira issue information |
| Agent | apollo-jira-scribe | Creates and updates Jira tickets |
| Agent | clio-docs-oracle | Reads Google Drive files |
| Agent | heimdall-pr-guardian | Monitors PR status and comments |
| Agent | hermes-pr-courier | Collects PR content and metadata |
| Agent | minerva-notion-oracle | Searches Notion workspaces |
| Command | gemini | Large codebase analysis with Gemini via Antigravity CLI (`agy`) |
| Command | codex | OpenAI Codex CLI with local and cloud execution |
| Command | memory-compact | Compact and reorganize Claude Code memory files |
| Command | pr-status | Get all open PRs with CI state, reviews, and freshness |
| Skill | athena-pr-reviewer-workflow | PR reviewer — 7 Claude specialists + Codex and Gemini external reviewers + batched verifiers + synthesis, runs in a background workflow to keep main-thread context clean |
| Skill | harvest-timesheet | Automate Harvest timesheet from Google Calendar |
| Hook | workflow-model-tiering | PreToolUse hook on the Workflow and Agent tools: every `agent()` call and every Agent-tool call (except a fork) must set `model` and `effort`. Installed as a plugin (`/plugin install workflow-model-tiering@cc-toolkit`), not by `install-agents.sh` |

### Private Plugins (root level)
Personal use only, not distributed

| Type | Name | Description |
|------|------|-------------|
| Command | jira-status | Shows Jira board with session indicators |

### External Plugins (managed in other projects)

| Type | Name | Location | Description |
|------|------|----------|-------------|
| Agent | janus-wt-portal | `/Users/emilianoperez/Projects/00-Personal/hive/.claude/agents/` | Proactive worktree management via hive wt |

## Installation and Management

```bash
# Install all plugins (private + public)
./install-agents.sh

# Force reinstall
./install-agents.sh --force

# Uninstall
./uninstall-agents.sh

# Verify installation shows both sources
ls -la ~/.claude/agents/
ls -la ~/.claude/commands/
ls -la ~/.claude/skills/
```

## Working with Submodule

```bash
# Update cc-toolkit to latest
cd cc-toolkit && git pull origin main && cd ..

# Make changes to public plugins
cd cc-toolkit
# ... edit files ...
git add -A && git commit -m "Change description" && git push

# Update parent to track new cc-toolkit commit
cd ..
git add cc-toolkit && git commit -m "Update cc-toolkit submodule"
```

## Skills Also Published Elsewhere

Some of our skills have a copy in a repo outside this workspace. When you change our copy, the external one must follow:

1. In the same task, check the external copy and any open PR on it.
2. Prepare the update. Merge our change in and keep what the external copy has on purpose (its own frontmatter, install steps and options). Run our tests against it.
3. Ask for permission before you push to the external repo or edit a PR there.

| Skill | Our copy | External copy |
|---|---|---|
| workflow-model-tiering | `cc-toolkit/hooks/workflow-model-tiering/` | A company skills repo. This repo is public, so its name is in Claude's memory for this project, not here |

Add a row when a skill is published somewhere else.

## Promoting/Demoting Plugins

**Promote** (private → public):
```bash
mv agents/my-agent cc-toolkit/agents/
cd cc-toolkit && git add -A && git commit -m "Add my-agent" && git push
cd .. && git add -A && git commit -m "Promoted my-agent to cc-toolkit"
```

**Demote** (public → private):
```bash
mv cc-toolkit/agents/my-agent agents/
cd cc-toolkit && git add -A && git commit -m "Remove my-agent" && git push
cd .. && git add -A && git commit -m "Demoted my-agent to private"
```

## Plugin Architecture

### Plugin Structure
Each plugin follows this format:

```
<type>/<plugin-name>/
├── .claude-plugin/
│   └── plugin.json          # Plugin manifest
└── <type>/
    └── <name>.md            # Definition (or SKILL.md in folder for skills)
```

### Agent Definition Format
- **Frontmatter**: YAML with name, description, tools, model
- **Description**: Must include "PROACTIVELY USED" for auto-triggering
- **Prompt**: Data collection instructions
- **Output**: LLM-optimized structured text

### Key Design Principles
1. **Pure Information Gathering**: Agents collect data without analysis
2. **Proactive Triggering**: Activate on keyword mentions
3. **Model Optimization**: Sonnet at low effort for well-defined work, Opus at high effort for judgment

## Agent Capabilities

### Public Agents (cc-toolkit)

**Atlas Jira Analyst** - Extracts Jira issue IDs from branches, fetches comprehensive context including epic details

**Apollo Jira Scribe** - Creates tickets, transitions states, moves to sprints

**Heimdall PR Guardian** - Monitors PR status, fetches comments (general, code review, summaries)

**Hermes PR Courier** - Collects PR content, categorizes files, calculates size

**Minerva Notion Oracle** - Searches Notion workspaces via MCP tools

**Clio Docs Oracle** - Reads Google Drive files via rclone CLI

### Private Agents

### Skills

**Athena PR Reviewer (Workflow Edition)** - The PR reviewer. The full pipeline runs inside a background Workflow, keeping reviewer agents out of main-thread context; the main thread sees only the curated structured report. Default for any "review PR X" / "review this branch" / "review CSD-123" request, plus explicit "workflow review", "background review", or `/athena-workflow`.

**Key Features:**
- 7 Claude specialists on Opus at high effort
- 2 external reviewers (Codex CLI, Gemini via Antigravity CLI) for a second-model opinion; skipped with a reason when a CLI is unavailable
- Batched verifiers on Opus at high effort (one per reviewer, narrow hallucination filter)
- 1 synthesis pass on Opus at high effort groups findings across reviewers and assigns emergent themes; gather, the external-reviewer wrappers and the report save run on Haiku at low effort
- Cross-reviewer agreement triggers severity priority-boost
- Verifier verdicts: VERIFIED / PARTIAL (real but inaccurate, surfaced) / REJECTED (hallucination, hidden)
- Annotated diff with explicit line numbers for accurate references
- Full artifact persistence under `/tmp/athena-review-<PR>/` for forensics
- Self-contained: bundles its own reviewer prompts + context-gathering scripts (no other skill required)

**Harvest Timesheet** - Automates monthly Harvest timesheet from Google Calendar meetings

**Key Features:**
- Reads Google Calendar meetings via Chrome DevTools MCP
- Categorizes meetings (project, other, ignored) with growing memory
- Fills Harvest weekly grid with calculated hours
- Config + learned categorizations stored in `~/.claude/harvest-timesheet.local.md`
- Handles login detection for both Google Calendar and Harvest

## CLI Reference

### GitHub CLI (PR agents)
```bash
gh api repos/:owner/:repo/pulls/[PR]/comments  # Code review comments
gh pr view [PR] --comments                      # General comments
gh pr view [PR] --json reviews,latestReviews   # Review summaries
```

### Atlassian CLI (Jira agents)
```bash
acli jira workitem view ISSUE-123 --fields *all --json
acli jira workitem create --summary "Title" --project "PROJ" --type "Story" --json
acli jira workitem transition --key "PROJ-123" --status "In Progress" --json
```

### rclone (Drive agent)
```bash
rclone config                                  # Setup: name 'gdrive', scope read-only
rclone backend copyid gdrive: {FILE_ID} /tmp/  # Download
```

### Antigravity CLI (Gemini)
```bash
agy --mode plan -p "@src/ Analyze architecture" </dev/null   # flags before -p; plan = read-only
```

### Codex CLI
```bash
codex exec "Your prompt here"                  # Local execution
codex exec --sandbox workspace-write "Fix lint errors"  # Allow edits in the workspace
codex cloud exec --env ENV --attempts 3 "msg"  # Parallel cloud execution
```

## Testing Triggers

After `./install-agents.sh --force`, restart terminal and test:

- "Check PR comments" → heimdall-pr-guardian
- "Get context for PROJ-123" → atlas-jira-analyst
- "Create a ticket" → apollo-jira-scribe
- "Review PR #789" → athena-pr-reviewer-workflow skill
- "Find API docs in Notion" → minerva-notion-oracle
- "Read this Google Doc" → clio-docs-oracle
- "/gemini @src/ overview" → gemini command
- "/codex review this approach" → codex command
- "/harvest-timesheet" or "fill my timesheet" → harvest-timesheet skill
- "/memory-compact" → memory-compact command
- "/pr-status" → pr-status command

## Requirements

```bash
# Required
gh auth status                    # GitHub CLI
acli jira auth status            # Atlassian CLI

# Optional (for specific plugins)
rclone listremotes               # Should show gdrive:
agy --version                    # Antigravity CLI (Gemini)
codex --version                  # Codex CLI
```
