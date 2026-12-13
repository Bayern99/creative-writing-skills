# Google Antigravity

This plugin ships natively for Google Antigravity (App, CLI `agy`, and IDE extensions) with all 24 skills and 16 custom agents/subagents.

## Install

```bash
git clone https://github.com/Bayern99/creative-writing-skills
agy plugin install ./creative-writing-skills/plugins/antigravity
agy plugin list
```

For workspace-only installation, copy `plugins/antigravity` into `<my-story>/.agents/plugins/creative-writing-skills/`.

## How the Plugin Works in Antigravity

- **Primary agents**: `muse` (full creative partner that delegates specialist lanes via `invoke_subagent`) and `spark` (lighter single-session partner). Pick them in the App agent selector, via `/agents` in the CLI, or launch directly with `agy --agent muse`.
- **Specialist subagents**: `writer`, `critic`, `reader-sim`, `character-sim`, `continuity-checker`, `brainstormer`, `outliner`, `style-creator`, `creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `explorer`, and `session-miner`. Read-only reviewers have an explicit read-only `tools` allowlist.
- **Skills**: invoked explicitly as `/<skill-name>` (for example `/project-setup`, `/creative-writing-muse`, `/story-review`, `/atlas`).

## First-Run Walkthrough

1. Open your story folder in Antigravity (or run `agy` there) and invoke `/project-setup` once to create `AGENTS.md`, `kb/`, `work/`, and initial style files.
2. Switch to the `muse` agent (`agy --agent muse` or `/agents` -> `muse`), or invoke `/creative-writing-muse`, and describe what you want to write.
3. For quick single-session brainstorming or drafting without subagent lanes, pick `spark`.
