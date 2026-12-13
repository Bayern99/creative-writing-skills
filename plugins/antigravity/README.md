# Creative Writing (Antigravity Plugin)

Native Google Antigravity packaging of `haowjy/creative-writing-skills` **v0.11.5**, built for the Antigravity App, CLI (`agy`), and IDE extensions.

## What's Included

- **2 primary agents**: `muse` (full creative partner that delegates specialist lanes) and `spark` (lighter single-session partner).
- **14 specialist subagents**: `writer`, `critic`, `reader-sim`, `character-sim`, `continuity-checker`, `brainstormer`, `outliner`, `style-creator`, `creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `explorer`, and `session-miner` — each with Antigravity-native `model` tiers and strict `tools` allowlists (read-only reviewers cannot edit files).
- **24 skills**: full craft, planning, review, memory, reader/character simulation, visual `atlas`, and `writing-sync` skills with native `/<skill>` slash references.

## Install & Validate

```bash
agy plugin validate --strict ./plugins/antigravity
agy plugin install ./plugins/antigravity
agy plugin list
```

## Quick Start

1. Open your story folder and run `/project-setup` once to create `AGENTS.md`, `kb/`, `work/`, and style files.
2. Start a session with `agy --agent muse` (or choose **muse** in `/agents` or the App agent selector), or invoke `/creative-writing-muse` directly.
