# OpenAI Codex (CLI & ChatGPT Desktop App)

This repository includes a native Codex repo marketplace (`.agents/plugins/marketplace.json`), a native Codex plugin (`plugins/codex/`), and optional native Codex custom subagent TOML definitions (`plugins/codex/codex-agents/*.toml`).

## Install the Plugin (Skills)

```bash
codex plugin marketplace add Bayern99/creative-writing-skills
codex plugin add creative-writing-skills@creative-writing-skills
```

Start a **new** Codex session so the 24 bundled skills load.

To update later:

```bash
codex plugin marketplace upgrade creative-writing-skills
```

## Optional: Install Native Codex Custom Subagents

Codex supports parallel custom subagents defined as TOML files in `.codex/agents/` (project-scoped, recommended) or `~/.codex/agents/` (global). Clone the repo and install them:

```bash
git clone https://github.com/Bayern99/creative-writing-skills
# Recommended: install into your writing project's .codex/agents/
python3 creative-writing-skills/scripts/install_codex_agents.py --project /path/to/my-story

# Or install globally into ~/.codex/agents/
python3 creative-writing-skills/scripts/install_codex_agents.py --global
```

The KB explorer is named `story-explorer` in Codex so it never shadows Codex's built-in `explorer` agent.

## First-Run Walkthrough

1. Open your story folder in Codex CLI (`codex`) or the ChatGPT desktop app.
2. Run `$creative-writing-skills:project-setup` once to create `AGENTS.md`, `kb/`, `work/`, and initial style files.
3. Start writing with `$creative-writing-skills:creative-writing-muse`. If you installed the custom subagents, Codex can spawn parallel `critic`, `reader-sim`, `continuity-checker`, `writer`, and `kb-lead` threads (inspect them with `/subagents` in the CLI); otherwise it runs each pass sequentially in the main thread.
