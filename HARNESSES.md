# Native Harnesses: Google Antigravity & OpenAI Codex

This fork (`Bayern99/creative-writing-skills`) keeps all upstream `haowjy/creative-writing-skills` source and Mars outputs (`agents/`, `skills/`, `plugin/claude/`, `plugin/opencode/`, `.claude-plugin/`, `README.md`) untouched for conflict-free upstream syncs, and compiles two first-class native harness packages directly from the resolved `plugin/claude/` tree:

| Harness | Location | Skills | Agents / Subagents | Install Source |
|---|---|---:|---:|---|
| **Google Antigravity** | `plugins/antigravity/` | 24 (`/<skill>`) | 16 native `.md` (`2` primary + `14` subagents) | Local clone → `agy plugin install ./plugins/antigravity` |
| **OpenAI Codex** | `.agents/plugins/marketplace.json` + `plugins/codex/` | 24 (`$creative-writing-skills:<skill>` + `agents/openai.yaml`) | 16 native `.toml` (`plugins/codex/codex-agents/`) | GitHub marketplace + optional `scripts/install_codex_agents.py` |

---

## Google Antigravity

Built to conform strictly to Antigravity's native v1 plugin specification (`https://antigravity.google/schemas/v1/plugin.json`) and custom subagent schema.

### What's Adapted for Antigravity

- **Native manifest & assets**: `plugins/antigravity/plugin.json` (strict v1 schema, `suggestedPrompts`, `assets/logo.svg`, pre-install `README.md`).
- **24 native skills**: Claude namespaces (`/creative-writing-skills:<skill>`) are rewritten to Antigravity's native `/<skill>` slash syntax, explicit-only skills (`creative-writing-muse`, `project-setup`, `qi-maintenance`) retain `disable-model-invocation: true`, and `project-setup` includes a native `resources/antigravity.md` walkthrough.
- **16 native agents & subagents**:
  - **Primary session agents (`mainAgent: true, subagent: false`)**: `muse` (`model: pro`) and `spark` (`model: inherit`).
  - **Read-only specialist subagents (`tools: [read_file, send_message]`)**: `critic` (`pro`), `reader-sim` (`pro`), `character-sim` (`pro`), `continuity-checker` (`pro`), `cold-reader` (`flash`), `explorer` (`flash`).
  - **Research & transcript subagents**: `creative-researcher` (`inherit`, `[read_file, search_web, send_message]`), `session-miner` (`flash`, `[read_file, run_command, send_message]`).
  - **Drafting & KB subagents**: `writer` (`pro`), `brainstormer` (`pro`), `style-creator` (`pro`), `outliner` (`inherit`), `kb-maintainer` (`inherit`), and `kb-lead` (`pro`, with `invoke_subagent` to dispatch `explorer`, `session-miner`, and `kb-maintainer`).
  - Every `tools:` entry uses Antigravity's verified built-in tool names only, and every `skills:` entry uses plugin-relative `skills/<name>` paths.

### Install (Antigravity App, CLI `agy`, or IDE)

```bash
git clone https://github.com/Bayern99/creative-writing-skills
agy plugin validate --strict ./creative-writing-skills/plugins/antigravity
agy plugin install ./creative-writing-skills/plugins/antigravity
agy plugin list
```

> **Workspace-only install**: copy `plugins/antigravity/` to `<my-story>/.agents/plugins/creative-writing-skills/`.

### Update (Antigravity)

```bash
cd creative-writing-skills && git pull
agy plugin uninstall creative-writing-skills
agy plugin install ./plugins/antigravity
```

### Use (Antigravity)

1. In your story folder, run `/project-setup` once to create `AGENTS.md`, `kb/`, `work/`, and style files.
2. Launch a session with `muse`:
   - CLI: `agy --agent muse` (or switch inside a session via `/agents`)
   - App: pick **muse** in the agent selector (or **Customizations → Installed → Custom Agents**)
   - Or invoke `/creative-writing-muse` in any default session.
3. For quick single-session brainstorming/drafting without subagents, pick `spark`.

---

## OpenAI Codex (CLI & ChatGPT Desktop App)

Upstream only exposes `.claude-plugin/marketplace.json` and treats Codex as skills-only. This fork adds Codex's native repo marketplace, native `.codex-plugin/plugin.json`, per-skill `agents/openai.yaml` metadata, **and** all 16 native Codex custom subagent `.toml` files.

### What's Adapted for Codex

- **Repo-scoped marketplace**: `.agents/plugins/marketplace.json` points directly to `./plugins/codex` under category `Creativity`.
- **Native plugin manifest**: `plugins/codex/.codex-plugin/plugin.json` matches OpenAI's official `community-plugins` layout with `interface` metadata and `$creative-writing-skills:...` default prompts.
- **24 native skills + `agents/openai.yaml`**:
  - Skill references are rewritten to Codex's plugin syntax (`$creative-writing-skills:<skill>`).
  - Total skill description length stays comfortably within Codex's 8,000-character fallback budget.
  - Every skill ships `agents/openai.yaml` with `display_name`, `short_description`, and `default_prompt`; user-only skills (`creative-writing-muse`, `project-setup`, `qi-maintenance`) set `policy.allow_implicit_invocation: false`.
  - `project-setup` includes a native `resources/codex.md` walkthrough, and `story-workflow` / `writing-staffing` teach Codex how to dispatch parallel subagents with graceful single-thread fallback.
- **16 native Codex custom subagents (`plugins/codex/codex-agents/*.toml`)**:
  - Leave `model` unset so every subagent inherits your active Codex session model (e.g. Sol / Astra) and configure `model_reasoning_effort` (`high` for deep craft/review, `medium` for fast lanes).
  - Read-only agents include an explicit read-only contract and set `[features] request_permissions_tool = false`.
  - The KB explorer is named **`story-explorer`** so installing globally into `~/.codex/agents/` never shadows Codex's built-in `explorer` agent.

### Install the Plugin (Skills)

```bash
codex plugin marketplace add Bayern99/creative-writing-skills
codex plugin add creative-writing-skills@creative-writing-skills
```

Start a **new** Codex session so the bundled skills load.

### Update the Plugin (Codex)

```bash
codex plugin marketplace upgrade creative-writing-skills
```

If an earlier auto-upgrade was interrupted and `codex plugin list --json` still shows an older version, reinstall cleanly:

```bash
codex plugin remove creative-writing-skills@creative-writing-skills
codex plugin add creative-writing-skills@creative-writing-skills
```

### Optional: Install Native Codex Custom Subagents

Codex discovers custom subagents from `.codex/agents/*.toml` (project-scoped, recommended) or `~/.codex/agents/*.toml` (global):

```bash
git clone https://github.com/Bayern99/creative-writing-skills

# Recommended: symlink into your story project so `git pull` keeps them fresh
python3 creative-writing-skills/scripts/install_codex_agents.py --project /path/to/my-story --symlink

# Or install globally across all Codex sessions
python3 creative-writing-skills/scripts/install_codex_agents.py --global --symlink
```

You can also merge `plugins/codex/codex-agents/config.example.toml` into your story project's `.codex/config.toml` to tune `max_concurrent_threads_per_session`.

### Use (Codex)

1. Run `$creative-writing-skills:project-setup` once in your story project.
2. Invoke `$creative-writing-skills:creative-writing-muse` to plan, draft, critique, and update `kb/`.
3. When custom subagents are installed, Codex can spawn parallel `critic`, `reader-sim`, `continuity-checker`, `writer`, and `kb-lead` threads; run `/subagents` in the CLI to inspect them.

---

## Syncing Future Upstream Releases

Whenever `haowjy/creative-writing-skills` publishes a new version (e.g. `v0.11.6`):

```bash
# 1. Sync upstream main (zero conflicts because upstream files stay untouched)
git fetch upstream && git merge upstream/main

# 2. Rebuild Antigravity & Codex packages from the updated plugin/claude/
python3 scripts/build_harnesses.py

# 3. Validate everything
python3 scripts/build_harnesses.py --check
python3 scripts/check_harnesses.py
python3 scripts/check_refs.py

# 4. Commit and push
git add .agents plugins
git commit -m "chore: rebuild Antigravity and Codex harnesses"
git push origin main
```
