#!/usr/bin/env python3
"""Build native Antigravity and Codex harness packages from `plugin/claude/`.

Upstream `haowjy/creative-writing-skills` generates `plugin/claude/` via Mars
with all bundled dependencies (`meridian-base`, `writing-sync`, plus this
repo's own agents and skills) already resolved. Reading from `plugin/claude/`
and writing to separate harness directories keeps upstream files untouched so
future upstream merges stay conflict-free.

Outputs:
  - plugins/antigravity/               Native Antigravity plugin (plugin.json,
                                       logo, README, 24 skills, 16 agents)
  - plugins/codex/                     Native Codex plugin (.codex-plugin/plugin.json,
                                       README, 24 skills + agents/openai.yaml,
                                       16 custom subagent TOMLs + config example)
  - .agents/plugins/marketplace.json   Repo-scoped Codex marketplace catalog

Usage:
    python3 scripts/build_harnesses.py          # rebuild committed outputs
    python3 scripts/build_harnesses.py --check  # fail if outputs are stale
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE_PLUGIN = REPO_ROOT / "plugin" / "claude"

FORK_REPO_SLUG = "Bayern99/creative-writing-skills"
FORK_REPO_URL = f"https://github.com/{FORK_REPO_SLUG}"
UPSTREAM_REPO_SLUG = "haowjy/creative-writing-skills"
PLUGIN_NAME = "creative-writing-skills"

# Skills that should require explicit user invocation (mirroring Claude's
# `disable-model-invocation: true`).
EXPLICIT_ONLY_SKILLS = {
    "creative-writing-muse",
    "project-setup",
    "qi-maintenance",
}

# Verified built-in Antigravity tool names (see antigravity.google/docs/subagents
# and antigravity.google/docs/migration/claude-code). Never emit unmapped names.
AGY_READ_ONLY_TOOLS = ["read_file", "send_message"]
AGY_WRITER_TOOLS = ["read_file", "write_file", "edit_file", "send_message"]
AGY_RESEARCH_TOOLS = ["read_file", "search_web", "send_message"]
AGY_MINER_TOOLS = ["read_file", "run_command", "send_message"]
AGY_MAINTAINER_TOOLS = ["read_file", "write_file", "edit_file", "run_command", "send_message"]
AGY_KB_LEAD_TOOLS = [
    "read_file",
    "write_file",
    "edit_file",
    "run_command",
    "invoke_subagent",
    "send_message",
]


@dataclass(frozen=True)
class AgentHarnessSpec:
    # Antigravity settings
    agy_main_agent: bool
    agy_subagent: bool
    agy_model: str  # inherit | flash_lite | flash | pro
    agy_tools: list[str] | None  # None => omit `tools:` (all tools for primary agents)
    # Codex settings
    codex_name: str  # differs from stem for `explorer` to avoid shadowing Codex built-in
    codex_effort: str  # high | medium | low
    read_only: bool


AGENT_SPECS: dict[str, AgentHarnessSpec] = {
    "muse": AgentHarnessSpec(
        agy_main_agent=True,
        agy_subagent=False,
        agy_model="pro",
        agy_tools=None,
        codex_name="muse",
        codex_effort="high",
        read_only=False,
    ),
    "spark": AgentHarnessSpec(
        agy_main_agent=True,
        agy_subagent=False,
        agy_model="inherit",
        agy_tools=None,
        codex_name="spark",
        codex_effort="medium",
        read_only=False,
    ),
    "writer": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_WRITER_TOOLS,
        codex_name="writer",
        codex_effort="high",
        read_only=False,
    ),
    "critic": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_READ_ONLY_TOOLS,
        codex_name="critic",
        codex_effort="high",
        read_only=True,
    ),
    "reader-sim": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_READ_ONLY_TOOLS,
        codex_name="reader-sim",
        codex_effort="high",
        read_only=True,
    ),
    "character-sim": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_READ_ONLY_TOOLS,
        codex_name="character-sim",
        codex_effort="high",
        read_only=True,
    ),
    "continuity-checker": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_READ_ONLY_TOOLS,
        codex_name="continuity-checker",
        codex_effort="high",
        read_only=True,
    ),
    "brainstormer": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_WRITER_TOOLS,
        codex_name="brainstormer",
        codex_effort="high",
        read_only=False,
    ),
    "outliner": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="inherit",
        agy_tools=AGY_WRITER_TOOLS,
        codex_name="outliner",
        codex_effort="high",
        read_only=False,
    ),
    "style-creator": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_WRITER_TOOLS,
        codex_name="style-creator",
        codex_effort="high",
        read_only=False,
    ),
    "creative-researcher": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="inherit",
        agy_tools=AGY_RESEARCH_TOOLS,
        codex_name="creative-researcher",
        codex_effort="medium",
        read_only=True,
    ),
    "kb-lead": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="pro",
        agy_tools=AGY_KB_LEAD_TOOLS,
        codex_name="kb-lead",
        codex_effort="medium",
        read_only=False,
    ),
    "kb-maintainer": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="inherit",
        agy_tools=AGY_MAINTAINER_TOOLS,
        codex_name="kb-maintainer",
        codex_effort="medium",
        read_only=False,
    ),
    "cold-reader": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="flash",
        agy_tools=AGY_READ_ONLY_TOOLS,
        codex_name="cold-reader",
        codex_effort="medium",
        read_only=True,
    ),
    "explorer": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="flash",
        agy_tools=AGY_READ_ONLY_TOOLS,
        codex_name="story-explorer",
        codex_effort="medium",
        read_only=True,
    ),
    "session-miner": AgentHarnessSpec(
        agy_main_agent=False,
        agy_subagent=True,
        agy_model="flash",
        agy_tools=AGY_MINER_TOOLS,
        codex_name="session-miner",
        codex_effort="medium",
        read_only=True,
    ),
}

# Human-friendly Codex openai.yaml display metadata per skill.
SKILL_UI_META: dict[str, tuple[str, str, str]] = {
    "atlas": (
        "Atlas Visual Guide",
        "Build browsable HTML maps, walkthroughs, and catch-up pages",
        "Use $creative-writing-skills:atlas to build a browsable visual map or walkthrough for my story.",
    ),
    "character-sim": (
        "Character Simulation",
        "Run in-character dialogue to test voice and relationships",
        "Use $creative-writing-skills:character-sim to test this character's voice in a scene.",
    ),
    "creative-research": (
        "Creative Research",
        "Research historical, cultural, and domain details for fiction",
        "Use $creative-writing-skills:creative-research to fact-check the real-world details in this scene.",
    ),
    "creative-writing-craft": (
        "Creative Writing Craft",
        "Prose modes, scene construction, style, voice, and genre craft",
        "Use $creative-writing-skills:creative-writing-craft to draft or revise this scene in my project's voice.",
    ),
    "creative-writing-muse": (
        "Creative Writing Muse",
        "Full creative partner for planning, drafting, critique, and story KB",
        "Use $creative-writing-skills:creative-writing-muse to work with me on my story.",
    ),
    "explore-and-engage": (
        "Explore and Engage",
        "Investigate options while sharing reads and next questions",
        "Use $creative-writing-skills:explore-and-engage to explore directions for this story decision.",
    ),
    "grill": (
        "Design Interview",
        "Sharpen open creative decisions through targeted questions",
        "Use $creative-writing-skills:grill to pressure-test this plot or character decision.",
    ),
    "intent-modeling": (
        "Intent Modeling",
        "Separate literal wording from the author's creative intent",
        "Use $creative-writing-skills:intent-modeling before planning this scene.",
    ),
    "knowledge-layers": (
        "Knowledge Layers",
        "Organize durable story docs across AGENTS.md, KB, and work/",
        "Use $creative-writing-skills:knowledge-layers to place and structure this story knowledge.",
    ),
    "llm-writing": (
        "Intentional Prose Hygiene",
        "Strip default LLM phrasing from notes, briefs, and KB docs",
        "Use $creative-writing-skills:llm-writing to tighten this note or KB page.",
    ),
    "md-validation": (
        "Markdown Validation",
        "Check KB links, cross-references, and Mermaid diagrams",
        "Use $creative-writing-skills:md-validation to validate links and diagrams across kb/.",
    ),
    "project-setup": (
        "Project Setup",
        "One-time guided setup for AGENTS.md, kb/, and style files",
        "Use $creative-writing-skills:project-setup to set up my creative writing project.",
    ),
    "qi-layer": (
        "AGENTS.md Authoring",
        "Keep AGENTS.md and .context/ concise and high-signal",
        "Use $creative-writing-skills:qi-layer to draft or refine this project's AGENTS.md.",
    ),
    "qi-maintenance": (
        "Context Maintenance",
        "Keep colocated AGENTS.md and .context/ docs accurate after edits",
        "Use $creative-writing-skills:qi-maintenance to update AGENTS.md after these story changes.",
    ),
    "reader-sim": (
        "Reader Simulation",
        "Simulate a first-time reader's moment-by-moment reaction",
        "Use $creative-writing-skills:reader-sim to react to this draft as a first-time reader.",
    ),
    "shared-dao": (
        "Shared Vocabulary",
        "Maintain canonical story terms, aliases, and vocab files",
        "Use $creative-writing-skills:shared-dao to align canonical story terms in kb/vocab.md.",
    ),
    "shared-workspace": (
        "Shared Workspace Safety",
        "Work safely alongside parallel edits in a shared project tree",
        "Use $creative-writing-skills:shared-workspace before editing in a dirty workspace.",
    ),
    "story-memory": (
        "Story Memory",
        "Fact extraction, context handoffs, KB layout, and issue tracking",
        "Use $creative-writing-skills:story-memory to record settled canon and character state in kb/.",
    ),
    "story-planning": (
        "Story Planning",
        "Direction, brainstorming, outlining, and story architecture",
        "Use $creative-writing-skills:story-planning to brainstorm and outline the next arc.",
    ),
    "story-review": (
        "Story Review",
        "Editorial review, developmental/line/copy edits, and craft critique",
        "Use $creative-writing-skills:story-review to run an editorial review on this chapter draft.",
    ),
    "story-workflow": (
        "Story Workflow",
        "End-to-end story lifecycle: intent, draft, critique, verdict, KB",
        "Use $creative-writing-skills:story-workflow to carry this chapter from brief to settled draft.",
    ),
    "writing-principles": (
        "Writing Principles",
        "Reader reward channels, taste discipline, and AI antipatterns",
        "Use $creative-writing-skills:writing-principles to evaluate and elevate this prose.",
    ),
    "writing-staffing": (
        "Writing Staffing",
        "Assign specialist lanes, skill loads, and review rounds",
        "Use $creative-writing-skills:writing-staffing to plan specialist review or drafting lanes.",
    ),
    "writing-sync": (
        "Google Docs Writing Sync",
        "Sync selected manuscript files to Google Docs and pull edits back",
        "Use $creative-writing-skills:writing-sync to sync selected chapters with Google Docs.",
    ),
}

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" fill="none">
  <rect x="12" y="12" width="104" height="104" rx="24" fill="#1E293B"/>
  <rect x="14" y="14" width="100" height="100" rx="22" stroke="#F59E0B" stroke-opacity="0.35" stroke-width="2"/>
  <path d="M36 92 C44 64, 62 42, 92 32 C88 54, 74 74, 52 84 L40 94 Z" fill="#F59E0B"/>
  <path d="M40 94 C54 78, 70 58, 86 38" stroke="#1E293B" stroke-width="3.5" stroke-linecap="round"/>
  <path d="M34 96 H94" stroke="#E2E8F0" stroke-width="4" stroke-linecap="round"/>
  <circle cx="88" cy="84" r="5" fill="#38BDF8"/>
</svg>
"""


# ---------------------------------------------------------------------------
# Minimal, strict YAML frontmatter parser & emitter (stdlib-only)
# ---------------------------------------------------------------------------


def parse_frontmatter(text: str, path: pathlib.Path) -> tuple[dict[str, object], str]:
    """Parse YAML frontmatter emitted by Mars into a Python dict and body."""
    m = re.match(r"^---\n(.*?)\n---\n?(.*)", text, re.S)
    if not m:
        raise ValueError(f"Missing YAML frontmatter in {path}")
    raw_fm, body = m.group(1), m.group(2)
    lines = raw_fm.splitlines()
    data: dict[str, object] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        km = re.match(r"^([a-zA-Z0-9_-]+):(?:\s*(.*))?$", line)
        if not km:
            raise ValueError(f"Unexpected frontmatter line in {path}: {line!r}")
        key, val = km.group(1), (km.group(2) or "").strip()
        i += 1
        if val in ("|", "|-", ">", ">-"):
            block: list[str] = []
            while i < len(lines) and (lines[i].startswith("  ") or lines[i] == ""):
                block.append(lines[i][2:] if lines[i].startswith("  ") else "")
                i += 1
            joined = "\n".join(block).strip()
            if val.startswith(">"):
                joined = re.sub(r"\n(?!\n)", " ", joined)
            data[key] = joined
        elif val == "":
            # Either a YAML list (`- item`) or a nested mapping (`  subkey: val`)
            items: list[str] = []
            submap: dict[str, str] = {}
            while i < len(lines):
                nxt = lines[i]
                if nxt.startswith("- "):
                    items.append(unquote_yaml_scalar(nxt[2:].strip()))
                    i += 1
                elif nxt.startswith("  - "):
                    items.append(unquote_yaml_scalar(nxt[4:].strip()))
                    i += 1
                elif nxt.startswith("  ") and ":" in nxt:
                    sk, sv = nxt.strip().split(":", 1)
                    submap[sk.strip()] = unquote_yaml_scalar(sv.strip())
                    i += 1
                else:
                    break
            data[key] = items if items else submap
        else:
            data[key] = parse_yaml_scalar(val)
    return data, body


def unquote_yaml_scalar(val: str) -> str:
    if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
        return val[1:-1].replace("''", "'")
    if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        return json.loads(val)
    return val


def parse_yaml_scalar(val: str) -> object:
    if val == "true":
        return True
    if val == "false":
        return False
    return unquote_yaml_scalar(val)


def yaml_quote(text: str) -> str:
    """Return a JSON-compatible double-quoted YAML scalar (always single-line safe)."""
    collapsed = " ".join(text.split())
    return json.dumps(collapsed, ensure_ascii=False)


def toml_escape_basic(text: str) -> str:
    return json.dumps(" ".join(text.split()), ensure_ascii=False)


def toml_multiline_string(text: str) -> str:
    """Format a TOML basic multiline string (`\"\"\"...\"\"\"`) safely."""
    clean = text.replace("\r\n", "\n").strip("\n")
    # Escape backslashes and any run of 3+ double-quotes inside TOML basic multiline strings.
    clean = clean.replace("\\", "\\\\")
    clean = clean.replace('"""', '\\"\\"\\"')
    if clean.endswith('"'):
        clean = clean[:-1] + '\\"'
    return f'"""\n{clean}\n"""'


# ---------------------------------------------------------------------------
# Text rewriting helpers for each harness
# ---------------------------------------------------------------------------

NS_SKILL_RE = re.compile(r"/creative-writing-skills:([a-z0-9-]+)")


def rewrite_refs_antigravity(text: str, rel_path: str) -> str:
    """Convert Claude-namespaced `/creative-writing-skills:<skill>` to Antigravity `/<skill>`."""
    if rel_path.endswith("project-setup/resources/claude-code.md"):
        return text
    return NS_SKILL_RE.sub(r"/\1", text)


def rewrite_refs_codex(text: str, rel_path: str) -> str:
    """Convert `/creative-writing-skills:<skill>` to Codex `$creative-writing-skills:<skill>`."""
    if rel_path.endswith("project-setup/resources/claude-code.md"):
        return text
    return NS_SKILL_RE.sub(r"$creative-writing-skills:\1", text)


def adapt_project_setup_skill(body: str, target: str) -> str:
    """Insert the native harness walkthrough at the top of project-setup/SKILL.md."""
    if target == "antigravity":
        extra = "- `resources/antigravity.md` — Google Antigravity App, CLI (`agy`), or IDE with this plugin.\n"
    elif target == "codex":
        extra = "- `resources/codex.md` — OpenAI Codex CLI or ChatGPT desktop app with this plugin (and optional custom subagents).\n"
    else:
        return body
    marker = "- `resources/meridian-cli.md`"
    if marker in body:
        return body.replace(marker, extra + marker, 1)
    return body


def adapt_story_workflow_skill(body: str, target: str) -> str:
    """Add concise harness-native orchestration guidance without changing craft rules."""
    if target == "antigravity":
        section = """
## Antigravity Harness Notes

- **Primary sessions**: select `muse` (full multi-agent workflow) or `spark` (lightweight single-session partner) via `/agents`, the App agent picker, or `agy --agent muse`. You can also invoke `/creative-writing-muse` in a default session.
- **Parallel specialist lanes**: delegate critique, continuity, reader simulation, research, and KB capture with `invoke_subagent`, passing each bundled specialist name (`critic`, `writer`, `reader-sim`, `continuity-checker`, `character-sim`, `brainstormer`, `outliner`, `style-creator`, `creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `explorer`, `session-miner`). Launch independent lanes concurrently in one `invoke_subagent` call and follow up via `send_message`.
"""
    elif target == "codex":
        section = """
## Codex Harness Notes

- **Starting a session**: invoke `$creative-writing-skills:creative-writing-muse` for full story work (or `$creative-writing-skills:project-setup` once to initialize `AGENTS.md`, `kb/`, and style files).
- **Parallel specialist subagents**: when the bundled custom agent TOML files are installed in `.codex/agents/` (project) or `~/.codex/agents/` (personal), spawn specialist lanes in parallel (`critic`, `writer`, `reader-sim`, `continuity-checker`, `character-sim`, `brainstormer`, `outliner`, `style-creator`, `creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `story-explorer`, `session-miner`) and inspect threads with `/subagents`. If custom agents are not installed, run each lane sequentially in the main thread using the matching `$creative-writing-skills:<skill>` skill.
"""
    else:
        return body
    return body.rstrip() + "\n" + section


def adapt_writing_staffing_skill(body: str, target: str) -> str:
    """Add harness-native spawning and model-tier guidance to writing-staffing."""
    if target == "antigravity":
        section = """
## Antigravity Delegation

Use `invoke_subagent` with `TypeName` set to the specialist agent name (for example `critic`, `writer`, `reader-sim`, `continuity-checker`, `kb-lead`) and `Model: "inherit"` unless the author explicitly asks for a different tier (`pro`, `flash`, `flash_lite`). Each bundled agent already configures its own default `model`, `tools` allowlist (read-only for reviewers), and core `skills`.

Launch independent focus-area critiques or brainstorm angles in parallel inside a single `invoke_subagent` call, and reuse idle specialists with `send_message` rather than spawning duplicates.
"""
    elif target == "codex":
        section = """
## Codex Subagent Delegation

When this package's custom agent TOML files are installed in `.codex/agents/` or `~/.codex/agents/`, spawn specialist subagents by name (for example `critic`, `writer`, `reader-sim`, `continuity-checker`, `kb-lead`, `story-explorer`) and wait for all parallel lanes before synthesizing. Each custom agent inherits your active Codex model and sets an appropriate `model_reasoning_effort` (`high` for deep craft/review, `medium` for faster lanes).

Read-only agents (`critic`, `reader-sim`, `character-sim`, `continuity-checker`, `cold-reader`, `story-explorer`, `session-miner`) enforce read-only behavior by instruction—keep your parent session's sandbox and approval policy aligned. Note that the KB explorer is named `story-explorer` in Codex so it never shadows Codex's built-in `explorer` agent.
"""
    else:
        return body
    return body.rstrip() + "\n" + section


ANTIGRAVITY_SETUP_WALKTHROUGH = """# Google Antigravity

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
"""

CODEX_SETUP_WALKTHROUGH = """# OpenAI Codex (CLI & ChatGPT Desktop App)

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
"""


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def load_source_meta() -> dict[str, object]:
    p = SOURCE_PLUGIN / ".claude-plugin" / "plugin.json"
    return json.loads(p.read_text(encoding="utf-8"))


def copy_skill_tree(
    src_skill_dir: pathlib.Path,
    dst_skill_dir: pathlib.Path,
    target: str,
) -> tuple[str, str, bool]:
    """Copy a single skill directory, rewriting SKILL.md and markdown resources.

    Returns (name, description, explicit_only).
    """
    dst_skill_dir.mkdir(parents=True, exist_ok=True)
    skill_name = src_skill_dir.name
    rewriter = rewrite_refs_antigravity if target == "antigravity" else rewrite_refs_codex

    skill_md_path = src_skill_dir / "SKILL.md"
    fm, body = parse_frontmatter(skill_md_path.read_text(encoding="utf-8"), skill_md_path)
    name = str(fm["name"])
    description = str(fm["description"])
    explicit_only = bool(fm.get("disable-model-invocation", False)) or (name in EXPLICIT_ONLY_SKILLS)

    rel_skill_md = f"skills/{skill_name}/SKILL.md"
    body = rewriter(body, rel_skill_md)
    if target == "codex":
        body = body.replace("`explorer`", "`story-explorer`")

    if skill_name == "project-setup":
        body = adapt_project_setup_skill(body, target)
    elif skill_name == "story-workflow":
        body = adapt_story_workflow_skill(body, target)
    elif skill_name == "writing-staffing":
        body = adapt_writing_staffing_skill(body, target)

    # Emit clean harness-specific SKILL.md frontmatter
    fm_lines = [
        "---",
        f"name: {name}",
        f"description: {yaml_quote(description)}",
    ]
    if target == "antigravity" and explicit_only:
        fm_lines.append("disable-model-invocation: true")
    fm_lines.append("---")
    new_skill_md = "\n".join(fm_lines) + "\n\n" + body.lstrip("\n")
    (dst_skill_dir / "SKILL.md").write_text(new_skill_md, encoding="utf-8")

    # Copy remaining files in skill dir
    for item in sorted(src_skill_dir.rglob("*")):
        rel = item.relative_to(src_skill_dir)
        if rel == pathlib.Path("SKILL.md"):
            continue
        dst = dst_skill_dir / rel
        if item.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        rel_full = f"{skill_name}/{rel.as_posix()}"
        # Do not rewrite vendored template assets (e.g. atlas/assets/)
        if item.suffix == ".md" and "assets" not in rel.parts:
            content = item.read_text(encoding="utf-8")
            content = rewriter(content, rel_full)
            if target == "codex" and not rel_full.endswith("project-setup/resources/claude-code.md"):
                content = content.replace("`explorer`", "`story-explorer`")
            dst.write_text(content, encoding="utf-8")
        else:
            shutil.copy2(item, dst)
        # Ensure scripts in skills/<name>/scripts/ are executable when shebanged or .mjs/.py
        if "scripts" in rel.parts and item.suffix in (".mjs", ".py", ".sh"):
            mode = dst.stat().st_mode
            dst.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    # Inject harness-specific project-setup walkthrough
    if skill_name == "project-setup":
        res_dir = dst_skill_dir / "resources"
        res_dir.mkdir(parents=True, exist_ok=True)
        if target == "antigravity":
            (res_dir / "antigravity.md").write_text(ANTIGRAVITY_SETUP_WALKTHROUGH, encoding="utf-8")
        elif target == "codex":
            (res_dir / "codex.md").write_text(CODEX_SETUP_WALKTHROUGH, encoding="utf-8")

    # Emit Codex per-skill `agents/openai.yaml`
    if target == "codex":
        display_name, short_desc, default_prompt = SKILL_UI_META[skill_name]
        openai_yaml_lines = [
            "interface:",
            f"  display_name: {yaml_quote(display_name)}",
            f"  short_description: {yaml_quote(short_desc)}",
            f"  default_prompt: {yaml_quote(default_prompt)}",
        ]
        if explicit_only:
            openai_yaml_lines.extend([
                "policy:",
                "  allow_implicit_invocation: false",
            ])
        agents_meta_dir = dst_skill_dir / "agents"
        agents_meta_dir.mkdir(parents=True, exist_ok=True)
        (agents_meta_dir / "openai.yaml").write_text(
            "\n".join(openai_yaml_lines) + "\n",
            encoding="utf-8",
        )

    return name, description, explicit_only


def build_antigravity_agent(src_agent: pathlib.Path, dst_agent: pathlib.Path) -> None:
    fm, body = parse_frontmatter(src_agent.read_text(encoding="utf-8"), src_agent)
    name = str(fm["name"])
    if name not in AGENT_SPECS:
        raise KeyError(f"Agent {name!r} missing from AGENT_SPECS")
    spec = AGENT_SPECS[name]
    desc = str(fm["description"])

    # Normalize skill list from `creative-writing-skills:<sk>` -> `skills/<sk>`
    raw_skills = fm.get("skills", [])
    agy_skills: list[str] = []
    if isinstance(raw_skills, list):
        for s in raw_skills:
            sk = s.split(":", 1)[-1]
            agy_skills.append(f"skills/{sk}")

    body = rewrite_refs_antigravity(body, f"agents/{name}.md")
    if name == "session-miner":
        body = body.replace(
            "Before mining, read Meridian's guidance on past sessions:\n"
            "`meridian skills sessions__meridian`. Without Meridian, read the harness's\n"
            "own transcript files.",
            "Search the session's transcript logs (in Antigravity, JSONL transcripts under "
            "`~/.gemini/jetski/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`, "
            "or Meridian logs via `meridian skills sessions__meridian` if running under Meridian).",
        )
    elif name == "muse":
        body = (
            body.rstrip()
            + "\n\nIn Antigravity, delegate specialist lanes (`critic`, `writer`, `reader-sim`, "
            "`continuity-checker`, `character-sim`, `brainstormer`, `outliner`, `style-creator`, "
            "`creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `explorer`, "
            "`session-miner`) with `invoke_subagent` and follow up via `send_message`.\n"
        )

    fm_lines = [
        "---",
        f"name: {name}",
        f"description: {yaml_quote(desc)}",
        f"mainAgent: {'true' if spec.agy_main_agent else 'false'}",
        f"subagent: {'true' if spec.agy_subagent else 'false'}",
        f"model: {spec.agy_model}",
        "commandExecutionPolicy: sandbox",
    ]
    if spec.agy_tools is not None:
        fm_lines.append("tools:")
        for t in spec.agy_tools:
            fm_lines.append(f"  - {t}")
    if agy_skills:
        fm_lines.append("skills:")
        for sk in agy_skills:
            fm_lines.append(f"  - {sk}")
    fm_lines.extend([
        "inheritMcp: true",
        "inheritCustomizations: true",
        "---",
    ])
    dst_agent.parent.mkdir(parents=True, exist_ok=True)
    dst_agent.write_text("\n".join(fm_lines) + "\n\n" + body.lstrip("\n"), encoding="utf-8")


def build_codex_agent_toml(src_agent: pathlib.Path, dst_dir: pathlib.Path) -> str:
    fm, body = parse_frontmatter(src_agent.read_text(encoding="utf-8"), src_agent)
    stem = str(fm["name"])
    if stem not in AGENT_SPECS:
        raise KeyError(f"Agent {stem!r} missing from AGENT_SPECS")
    spec = AGENT_SPECS[stem]
    desc = str(fm["description"])

    body = rewrite_refs_codex(body, f"agents/{stem}.md")
    if stem == "kb-lead":
        body = body.replace("`explorer`", "`story-explorer`")
    elif stem == "session-miner":
        body = body.replace(
            "Before mining, read Meridian's guidance on past sessions:\n"
            "`meridian skills sessions__meridian`. Without Meridian, read the harness's\n"
            "own transcript files.",
            "Search Codex's local session rollout/transcript logs (under `~/.codex/sessions/`) "
            "or Meridian session logs if running under Meridian.",
        )

    notes: list[str] = []
    if spec.read_only:
        notes.append(
            "Read-only contract: never create, edit, or delete project files, and do not run "
            "mutating shell commands. Return your findings in your report."
        )
    if stem == "muse":
        notes.append(
            "In Codex, spawn installed specialist subagents (`critic`, `writer`, `reader-sim`, "
            "`continuity-checker`, `character-sim`, `brainstormer`, `outliner`, `style-creator`, "
            "`creative-researcher`, `kb-lead`, `kb-maintainer`, `cold-reader`, `story-explorer`, "
            "`session-miner`) in parallel for independent lanes, wait for their results, and "
            "synthesize the verdict for the author."
        )
    if notes:
        body = body.rstrip() + "\n\n## Codex Execution Rules\n\n" + "\n".join(f"- {n}" for n in notes) + "\n"

    toml_lines = [
        f"# Generated from plugin/claude/agents/{stem}.md by scripts/build_harnesses.py",
        f"name = {toml_escape_basic(spec.codex_name)}",
        f"description = {toml_escape_basic(desc)}",
        f"model_reasoning_effort = {toml_escape_basic(spec.codex_effort)}",
        f"developer_instructions = {toml_multiline_string(body)}",
    ]
    if spec.read_only:
        toml_lines.extend([
            "",
            "[features]",
            "request_permissions_tool = false",
        ])

    dst_dir.mkdir(parents=True, exist_ok=True)
    dst_file = dst_dir / f"{spec.codex_name}.toml"
    dst_file.write_text("\n".join(toml_lines) + "\n", encoding="utf-8")
    return spec.codex_name


def build_antigravity_plugin(out_dir: pathlib.Path, source_meta: dict[str, object]) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    version = str(source_meta["version"])

    # 1. Native Antigravity plugin.json (strict v1 schema)
    plugin_json = {
        "$schema": "https://antigravity.google/schemas/v1/plugin.json",
        "name": PLUGIN_NAME,
        "displayName": "Creative Writing",
        "version": version,
        "description": (
            "Creative partner, craft skills, and specialist subagents for novels, short stories, "
            "and serial fiction—drafting, critique, reader simulation, and story KB."
        ),
        "logo": "assets/logo.svg",
        "suggestedPrompts": [
            "Set up my fiction project with /project-setup",
            "Start a story session with /creative-writing-muse to brainstorm and draft",
            "Run an editorial review on my latest chapter draft with /story-review",
        ],
        "author": {
            "name": "Jimmy Yao (Antigravity packaging by Bayern99)",
            "url": FORK_REPO_URL,
        },
        "homepage": FORK_REPO_URL,
        "repository": FORK_REPO_URL,
        "license": str(source_meta.get("license", "Apache-2.0")),
        "keywords": [
            "creative-writing",
            "fiction",
            "novel",
            "storytelling",
            "editing",
            "critique",
            "worldbuilding",
            "skills",
            "subagents",
        ],
    }
    (out_dir / "plugin.json").write_text(
        json.dumps(plugin_json, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # 2. Vector logo asset
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "logo.svg").write_text(LOGO_SVG, encoding="utf-8")

    # 3. Pre-install README.md
    readme = f"""# Creative Writing (Antigravity Plugin)

Native Google Antigravity packaging of `{UPSTREAM_REPO_SLUG}` **v{version}**, built for the Antigravity App, CLI (`agy`), and IDE extensions.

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
"""
    (out_dir / "README.md").write_text(readme, encoding="utf-8")

    # 4. Skills (24)
    for src_skill in sorted((SOURCE_PLUGIN / "skills").iterdir()):
        if src_skill.is_dir():
            copy_skill_tree(src_skill, out_dir / "skills" / src_skill.name, target="antigravity")

    # 5. Agents (16)
    for src_agent in sorted((SOURCE_PLUGIN / "agents").glob("*.md")):
        build_antigravity_agent(src_agent, out_dir / "agents" / src_agent.name)


def build_codex_plugin(
    out_dir: pathlib.Path,
    marketplace_path: pathlib.Path,
    source_meta: dict[str, object],
) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    version = str(source_meta["version"])

    # 1. Native Codex plugin manifest (.codex-plugin/plugin.json)
    codex_manifest_dir = out_dir / ".codex-plugin"
    codex_manifest_dir.mkdir(parents=True, exist_ok=True)
    codex_plugin_json = {
        "name": PLUGIN_NAME,
        "version": version,
        "description": (
            "Creative partner, craft skills, and editorial review workflows for novels, "
            "short stories, and serial fiction."
        ),
        "author": {
            "name": "Jimmy Yao (Codex packaging by Bayern99)",
            "url": FORK_REPO_URL,
        },
        "homepage": f"{FORK_REPO_URL}/tree/main/plugins/codex",
        "repository": FORK_REPO_URL,
        "license": str(source_meta.get("license", "Apache-2.0")),
        "keywords": [
            "creative-writing",
            "fiction",
            "novel",
            "storytelling",
            "editing",
            "critique",
            "worldbuilding",
            "skills",
        ],
        "skills": "./skills/",
        "interface": {
            "displayName": "Creative Writing Skills",
            "shortDescription": "Creative partner, craft skills, and editorial review for fiction.",
            "longDescription": (
                "Write novels, short stories, and serial fiction with a creative partner that keeps "
                "your voice, runs structured editorial reviews and reader simulations, and maintains "
                "a durable story knowledge base. Ships 24 Codex-native skills with openai.yaml "
                "metadata plus optional TOML custom subagents for parallel review and drafting lanes."
            ),
            "developerName": "Bayern99 (upstream: haowjy)",
            "category": "Creativity",
            "websiteURL": FORK_REPO_URL,
            "capabilities": ["Read", "Write"],
            "defaultPrompt": [
                "Use $creative-writing-skills:project-setup to initialize my fiction project's AGENTS.md, kb/ layout, and style files.",
                "Use $creative-writing-skills:creative-writing-muse to brainstorm, plan, and draft the next scene in my voice.",
                "Use $creative-writing-skills:story-review to run an editorial review on my latest chapter draft.",
            ],
        },
    }
    (codex_manifest_dir / "plugin.json").write_text(
        json.dumps(codex_plugin_json, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # 2. Plugin README.md
    readme = f"""# Creative Writing Skills (Codex Plugin)

Native OpenAI Codex packaging of `{UPSTREAM_REPO_SLUG}` **v{version}**, built for Codex CLI and the ChatGPT desktop app.

## Install the Plugin

```bash
codex plugin marketplace add {FORK_REPO_SLUG}
codex plugin add {PLUGIN_NAME}@{PLUGIN_NAME}
```

Start a **new** Codex session after installing. To update later:

```bash
codex plugin marketplace upgrade {PLUGIN_NAME}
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
"""
    (out_dir / "README.md").write_text(readme, encoding="utf-8")

    # 3. Skills (24, each with agents/openai.yaml)
    for src_skill in sorted((SOURCE_PLUGIN / "skills").iterdir()):
        if src_skill.is_dir():
            copy_skill_tree(src_skill, out_dir / "skills" / src_skill.name, target="codex")

    # 4. Native Codex custom subagent TOMLs (16) + example project config
    codex_agents_dir = out_dir / "codex-agents"
    for src_agent in sorted((SOURCE_PLUGIN / "agents").glob("*.md")):
        build_codex_agent_toml(src_agent, codex_agents_dir)

    config_example = """# Sample .codex/config.toml snippet for a creative writing project.
# Merge these keys into your story project's .codex/config.toml (after trusting the project).

[agents]
enabled = true
max_concurrent_threads_per_session = 6
# Optional: override the default model or reasoning effort for spawned subagents.
# Leaving these unset inherits your active Codex session model.
# default_subagent_model = "gpt-6.2-sol"
# default_subagent_reasoning_effort = "high"

[plugins."creative-writing-skills@creative-writing-skills"]
enabled = true
"""
    (codex_agents_dir / "config.example.toml").write_text(config_example, encoding="utf-8")

    # 5. Repo-scoped Codex marketplace catalog (.agents/plugins/marketplace.json)
    marketplace_path.parent.mkdir(parents=True, exist_ok=True)
    marketplace_json = {
        "name": PLUGIN_NAME,
        "interface": {
            "displayName": "Creative Writing Skills",
        },
        "plugins": [
            {
                "name": PLUGIN_NAME,
                "source": {
                    "source": "local",
                    "path": "./plugins/codex",
                },
                "policy": {
                    "installation": "AVAILABLE",
                    "authentication": "ON_USE",
                },
                "category": "Creativity",
            }
        ],
    }
    marketplace_path.write_text(
        json.dumps(marketplace_json, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def dirs_identical(dir_a: pathlib.Path, dir_b: pathlib.Path) -> list[str]:
    """Return a list of byte-exact differences between two directory trees."""
    diffs: list[str] = []
    if not dir_a.exists() or not dir_b.exists():
        return [f"Missing directory: {dir_a} or {dir_b}"]

    files_a = {p.relative_to(dir_a).as_posix(): p for p in sorted(dir_a.rglob("*")) if p.is_file()}
    files_b = {p.relative_to(dir_b).as_posix(): p for p in sorted(dir_b.rglob("*")) if p.is_file()}

    for rel in sorted(files_a.keys() - files_b.keys()):
        diffs.append(f"Only in committed: {rel}")
    for rel in sorted(files_b.keys() - files_a.keys()):
        diffs.append(f"Only in freshly built: {rel}")
    for rel in sorted(files_a.keys() & files_b.keys()):
        if files_a[rel].read_bytes() != files_b[rel].read_bytes():
            diffs.append(f"Modified: {rel}")
    return diffs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify committed harness outputs match a fresh build without modifying files.",
    )
    args = parser.parse_args()

    if not SOURCE_PLUGIN.is_dir():
        print(f"error: source plugin tree not found at {SOURCE_PLUGIN}", file=sys.stderr)
        return 1

    source_meta = load_source_meta()

    if args.check:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = pathlib.Path(tmp)
            agy_tmp = tmp_root / "plugins" / "antigravity"
            codex_tmp = tmp_root / "plugins" / "codex"
            mkt_tmp = tmp_root / ".agents" / "plugins" / "marketplace.json"

            build_antigravity_plugin(agy_tmp, source_meta)
            build_codex_plugin(codex_tmp, mkt_tmp, source_meta)

            diffs: list[str] = []
            diffs.extend(
                f"plugins/antigravity/{d}"
                for d in dirs_identical(REPO_ROOT / "plugins" / "antigravity", agy_tmp)
            )
            diffs.extend(
                f"plugins/codex/{d}"
                for d in dirs_identical(REPO_ROOT / "plugins" / "codex", codex_tmp)
            )
            committed_mkt = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
            if not committed_mkt.exists() or committed_mkt.read_text("utf-8") != mkt_tmp.read_text("utf-8"):
                diffs.append(".agents/plugins/marketplace.json differs")

            if diffs:
                print("Harness outputs are stale! Run `python3 scripts/build_harnesses.py`:", file=sys.stderr)
                for d in diffs[:40]:
                    print(f"  - {d}", file=sys.stderr)
                if len(diffs) > 40:
                    print(f"  ... and {len(diffs) - 40} more", file=sys.stderr)
                return 1
            print(f"build_harnesses --check: up to date (v{source_meta['version']}).")
            return 0

    agy_dir = REPO_ROOT / "plugins" / "antigravity"
    codex_dir = REPO_ROOT / "plugins" / "codex"
    marketplace_path = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"

    build_antigravity_plugin(agy_dir, source_meta)
    build_codex_plugin(codex_dir, marketplace_path, source_meta)

    agy_skills = len(list((agy_dir / "skills").iterdir()))
    agy_agents = len(list((agy_dir / "agents").glob("*.md")))
    codex_skills = len(list((codex_dir / "skills").iterdir()))
    codex_agents = len(list((codex_dir / "codex-agents").glob("*.toml")))
    print(
        f"Built native harness plugins from plugin/claude v{source_meta['version']}:\n"
        f"  - Antigravity: plugins/antigravity/ ({agy_skills} skills, {agy_agents} agents)\n"
        f"  - Codex:       plugins/codex/ ({codex_skills} skills + openai.yaml, "
        f"{codex_agents - 1} subagent TOMLs)\n"
        f"  - Marketplace: .agents/plugins/marketplace.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
