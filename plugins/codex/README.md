# Creative Writing Skills (Codex Plugin)

Native OpenAI Codex packaging of `haowjy/creative-writing-skills` **v0.11.5**, built for Codex CLI and the ChatGPT desktop app.

## Install the Plugin

```bash
codex plugin marketplace add Bayern99/creative-writing-skills
codex plugin add creative-writing-skills@creative-writing-skills
```

Start a **new** Codex session after installing. To update later:

```bash
codex plugin marketplace upgrade creative-writing-skills
```

## Optional: Enable Parallel Multi-Agent Subagents

This plugin also ships **16 native Codex custom subagent TOML definitions** in `codex-agents/` (`muse`, `spark`, `writer`, `critic`, `reader-sim`, `character-sim`, `continuity-checker`, `brainstormer`, `outliner`, `style-creator`, `creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `story-explorer`, `session-miner`).

Install them into your writing project (`.codex/agents/`, recommended) or globally (`~/.codex/agents/`):

```bash
python3 scripts/install_codex_agents.py --project /path/to/my-story
# or globally:
python3 scripts/install_codex_agents.py --global
```

## Quick Start

1. Run `$creative-writing-skills:project-setup` once to set up `AGENTS.md`, `kb/`, `work/`, and style files.
2. Invoke `$creative-writing-skills:creative-writing-muse` to write, critique, and maintain story memory.
