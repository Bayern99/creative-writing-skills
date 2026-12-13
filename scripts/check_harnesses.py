#!/usr/bin/env python3
"""Validate native Antigravity and Codex harness outputs with stdlib only.

Checks:
  1. Antigravity plugin (`plugins/antigravity/`):
     - `plugin.json` conforms strictly to Antigravity v1 JSON schema properties,
       version matches `plugin/claude/.claude-plugin/plugin.json`, logo exists.
     - All 24 skills have valid `SKILL.md` frontmatter, matching folder names,
       descriptions within 1..1024 chars, no leaked `/creative-writing-skills:`
       references (outside `claude-code.md`), and every `/<skill>` ref resolves.
     - All 16 agents have valid Antigravity frontmatter, valid `model` tier,
       only verified built-in `tools` allowlist names, read-only enforcement on
       reviewers/simulators, and every `skills:` path resolves.
  2. Codex plugin & marketplace (`.agents/plugins/marketplace.json`, `plugins/codex/`):
     - Marketplace JSON points to `./plugins/codex` with valid policy/category.
     - `.codex-plugin/plugin.json` version matches upstream and `./skills/` exists.
     - All 24 skills have valid `SKILL.md` frontmatter, total description chars
       stay within Codex's 8,000-char fallback budget, no leaked
       `/creative-writing-skills:` refs, every `$creative-writing-skills:<skill>`
       ref resolves, and every skill ships a valid `agents/openai.yaml` with
       `allow_implicit_invocation: false` on explicit-only skills.
     - All 16 `codex-agents/*.toml` and `config.example.toml` parse cleanly via
       Python stdlib `tomllib`, declare required fields, and never shadow Codex's
       built-in `default`/`worker`/`explorer` names.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
import tomllib

from build_harnesses import (
    EXPLICIT_ONLY_SKILLS,
    REPO_ROOT,
    SOURCE_PLUGIN,
    parse_frontmatter,
)

AGY_DIR = REPO_ROOT / "plugins" / "antigravity"
CODEX_DIR = REPO_ROOT / "plugins" / "codex"
MARKETPLACE_FILE = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"

AGY_MANIFEST_ALLOWED_KEYS = {
    "$schema",
    "name",
    "displayName",
    "description",
    "version",
    "disabled",
    "logo",
    "suggestedPrompts",
    "skills",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}
AGY_AUTHOR_ALLOWED_KEYS = {"name", "email", "url"}
AGY_ALLOWED_MODELS = {"inherit", "flash_lite", "flash", "pro"}
AGY_VERIFIED_TOOLS = {
    "read_file",
    "write_file",
    "edit_file",
    "run_command",
    "manage_task",
    "search_web",
    "invoke_subagent",
    "send_message",
}
AGY_READ_ONLY_AGENTS = {
    "critic",
    "reader-sim",
    "character-sim",
    "continuity-checker",
    "cold-reader",
    "explorer",
    "creative-researcher",
    "session-miner",
}

CODEX_BUILTIN_AGENTS = {"default", "worker", "explorer"}
CODEX_VALID_CATEGORIES = {
    "Business & Operations",
    "Communication",
    "Creativity",
    "Data & Analytics",
    "Developer Tools",
    "Education & Research",
    "Finance",
    "Productivity",
    "Scientific Research",
    "Security",
}
CODEX_VALID_EFFORTS = {"low", "medium", "high", "xhigh", "max", "ultra"}

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
CLAUDE_NS_RE = re.compile(r"/creative-writing-skills:[a-z0-9-]+")
CODEX_SKILL_RE = re.compile(r"\$creative-writing-skills:([a-z0-9-]+)")
AGY_SKILL_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_.:/-])/([a-z][a-z0-9-]+)(?=[`'\")\s,;:.!?]|$)")
# Known Antigravity CLI/slash commands and non-skill slash tokens that may appear in prose.
AGY_NON_SKILL_SLASHES = {
    "agents",
    "plugin",
    "plugins",
    "skills",
    "subagents",
    "help",
    "exit",
    "quit",
    "mcp",
    "diff",
    "review",
    "plan",
    "goal",
    "swarm",
    "teamwork",
    "boost",
    "browser",
    "learn",
    "schedule",
    "dev-workflow",
    "solo-dev",
    "kb",
    "work",
    "story",
    "context",
}


def validate_antigravity(expected_version: str, expected_skills: set[str], expected_agents: set[str]) -> list[str]:
    errors: list[str] = []
    manifest_path = AGY_DIR / "plugin.json"
    if not manifest_path.is_file():
        return [f"Antigravity: missing {manifest_path}"]

    manifest = json.loads(manifest_path.read_text("utf-8"))
    extra_keys = set(manifest.keys()) - AGY_MANIFEST_ALLOWED_KEYS
    if extra_keys:
        errors.append(f"Antigravity plugin.json: unsupported keys {sorted(extra_keys)}")
    if not KEBAB_RE.match(str(manifest.get("name", ""))):
        errors.append(f"Antigravity plugin.json: invalid kebab-case name {manifest.get('name')!r}")
    if manifest.get("version") != expected_version:
        errors.append(
            f"Antigravity plugin.json: version {manifest.get('version')!r} != {expected_version!r}"
        )
    if isinstance(manifest.get("author"), dict):
        bad_author = set(manifest["author"].keys()) - AGY_AUTHOR_ALLOWED_KEYS
        if bad_author:
            errors.append(f"Antigravity plugin.json: invalid author keys {sorted(bad_author)}")
    logo = manifest.get("logo")
    if not logo or not (AGY_DIR / logo).is_file():
        errors.append(f"Antigravity plugin.json: missing logo asset {logo!r}")
    prompts = manifest.get("suggestedPrompts", [])
    if not isinstance(prompts, list) or len(prompts) > 3:
        errors.append("Antigravity plugin.json: suggestedPrompts must be a list of <= 3 items")
    if not (AGY_DIR / "README.md").is_file():
        errors.append("Antigravity: missing README.md")

    # Skills
    skills_dir = AGY_DIR / "skills"
    found_skills = {p.name for p in skills_dir.iterdir() if p.is_dir()} if skills_dir.is_dir() else set()
    if found_skills != expected_skills:
        errors.append(
            f"Antigravity skills mismatch: missing={sorted(expected_skills - found_skills)}, "
            f"extra={sorted(found_skills - expected_skills)}"
        )
    for sk in sorted(found_skills):
        sm = skills_dir / sk / "SKILL.md"
        if not sm.is_file():
            errors.append(f"Antigravity skill {sk}: missing SKILL.md")
            continue
        fm, _ = parse_frontmatter(sm.read_text("utf-8"), sm)
        if fm.get("name") != sk:
            errors.append(f"Antigravity skill {sk}: frontmatter name {fm.get('name')!r} != dir name")
        desc = str(fm.get("description", ""))
        if not (1 <= len(desc) <= 1024):
            errors.append(f"Antigravity skill {sk}: description length {len(desc)} out of 1..1024")
        if sk in EXPLICIT_ONLY_SKILLS and fm.get("disable-model-invocation") is not True:
            errors.append(f"Antigravity skill {sk}: expected disable-model-invocation: true")

    # Project-setup Antigravity walkthrough exists
    if not (skills_dir / "project-setup" / "resources" / "antigravity.md").is_file():
        errors.append("Antigravity: missing project-setup/resources/antigravity.md")

    # Agents
    agents_dir = AGY_DIR / "agents"
    found_agents = {p.stem for p in agents_dir.glob("*.md")} if agents_dir.is_dir() else set()
    if found_agents != expected_agents:
        errors.append(
            f"Antigravity agents mismatch: missing={sorted(expected_agents - found_agents)}, "
            f"extra={sorted(found_agents - expected_agents)}"
        )
    for ag in sorted(found_agents):
        ap = agents_dir / f"{ag}.md"
        fm, _ = parse_frontmatter(ap.read_text("utf-8"), ap)
        if fm.get("name") != ag:
            errors.append(f"Antigravity agent {ag}: frontmatter name {fm.get('name')!r} != {ag!r}")
        if fm.get("model") not in AGY_ALLOWED_MODELS:
            errors.append(f"Antigravity agent {ag}: invalid model {fm.get('model')!r}")
        if not isinstance(fm.get("mainAgent"), bool) or not isinstance(fm.get("subagent"), bool):
            errors.append(f"Antigravity agent {ag}: mainAgent and subagent must be booleans")
        tools = fm.get("tools")
        if tools is not None:
            if not isinstance(tools, list):
                errors.append(f"Antigravity agent {ag}: tools must be a list")
            else:
                unknown = set(tools) - AGY_VERIFIED_TOOLS
                if unknown:
                    errors.append(f"Antigravity agent {ag}: unverified tool names {sorted(unknown)}")
                if ag in AGY_READ_ONLY_AGENTS and ({"write_file", "edit_file"} & set(tools)):
                    errors.append(f"Antigravity agent {ag}: read-only agent has write/edit tools")
        for sk_path in fm.get("skills", []) if isinstance(fm.get("skills"), list) else []:
            if not (AGY_DIR / sk_path / "SKILL.md").is_file():
                errors.append(f"Antigravity agent {ag}: broken skill path {sk_path!r}")

    # Check for leaked Claude namespace refs across Antigravity markdown (excluding claude-code.md & assets/)
    for md in sorted(AGY_DIR.rglob("*.md")):
        if "assets" in md.parts or md.as_posix().endswith("project-setup/resources/claude-code.md"):
            continue
        text = md.read_text("utf-8")
        leaked = CLAUDE_NS_RE.findall(text)
        if leaked:
            errors.append(
                f"Antigravity {md.relative_to(AGY_DIR)}: leaked Claude namespace ref(s) {sorted(set(leaked))}"
            )
        # Verify backticked `/<skill>` refs resolve when they look like plugin skill invocations
        for tok in re.findall(r"`/([a-z][a-z0-9-]+)`", text):
            if tok not in found_skills and tok not in AGY_NON_SKILL_SLASHES:
                errors.append(
                    f"Antigravity {md.relative_to(AGY_DIR)}: unresolved skill ref `/{tok}`"
                )

    return errors


def validate_codex(expected_version: str, expected_skills: set[str], expected_agent_count: int) -> list[str]:
    errors: list[str] = []

    # 1. Repo marketplace catalog
    if not MARKETPLACE_FILE.is_file():
        return [f"Codex: missing {MARKETPLACE_FILE}"]
    mkt = json.loads(MARKETPLACE_FILE.read_text("utf-8"))
    plugins = mkt.get("plugins", [])
    if not plugins:
        errors.append("Codex marketplace.json: empty plugins array")
    else:
        entry = plugins[0]
        rel_path = entry.get("source", {}).get("path", "")
        if not rel_path.startswith("./") or not (REPO_ROOT / rel_path).is_dir():
            errors.append(f"Codex marketplace.json: invalid source.path {rel_path!r}")
        if entry.get("category") not in CODEX_VALID_CATEGORIES:
            errors.append(f"Codex marketplace.json: invalid category {entry.get('category')!r}")

    # 2. .codex-plugin/plugin.json
    manifest_path = CODEX_DIR / ".codex-plugin" / "plugin.json"
    if not manifest_path.is_file():
        return errors + [f"Codex: missing {manifest_path}"]
    manifest = json.loads(manifest_path.read_text("utf-8"))
    if manifest.get("version") != expected_version:
        errors.append(
            f"Codex plugin.json: version {manifest.get('version')!r} != {expected_version!r}"
        )
    skills_rel = manifest.get("skills")
    if not skills_rel or not (CODEX_DIR / skills_rel).is_dir():
        errors.append(f"Codex plugin.json: invalid skills path {skills_rel!r}")
    iface = manifest.get("interface", {})
    if iface.get("category") not in CODEX_VALID_CATEGORIES:
        errors.append(f"Codex plugin.json: invalid interface.category {iface.get('category')!r}")

    # 3. Skills + agents/openai.yaml + description budget
    skills_dir = CODEX_DIR / "skills"
    found_skills = {p.name for p in skills_dir.iterdir() if p.is_dir()} if skills_dir.is_dir() else set()
    if found_skills != expected_skills:
        errors.append(
            f"Codex skills mismatch: missing={sorted(expected_skills - found_skills)}, "
            f"extra={sorted(found_skills - expected_skills)}"
        )

    total_desc_chars = 0
    for sk in sorted(found_skills):
        sm = skills_dir / sk / "SKILL.md"
        if not sm.is_file():
            errors.append(f"Codex skill {sk}: missing SKILL.md")
            continue
        fm, _ = parse_frontmatter(sm.read_text("utf-8"), sm)
        if fm.get("name") != sk:
            errors.append(f"Codex skill {sk}: frontmatter name {fm.get('name')!r} != dir name")
        desc = str(fm.get("description", ""))
        total_desc_chars += len(desc)
        if not desc:
            errors.append(f"Codex skill {sk}: empty description")

        oyaml = skills_dir / sk / "agents" / "openai.yaml"
        if not oyaml.is_file():
            errors.append(f"Codex skill {sk}: missing agents/openai.yaml")
        else:
            otxt = oyaml.read_text("utf-8")
            for required_key in ("display_name:", "short_description:", "default_prompt:"):
                if required_key not in otxt:
                    errors.append(f"Codex skill {sk}: agents/openai.yaml missing {required_key}")
            if sk in EXPLICIT_ONLY_SKILLS and "allow_implicit_invocation: false" not in otxt:
                errors.append(
                    f"Codex skill {sk}: agents/openai.yaml missing allow_implicit_invocation: false"
                )

    if total_desc_chars > 8000:
        errors.append(
            f"Codex skills total description chars ({total_desc_chars}) exceeds 8,000-char fallback budget"
        )

    if not (skills_dir / "project-setup" / "resources" / "codex.md").is_file():
        errors.append("Codex: missing project-setup/resources/codex.md")

    # Verify refs across Codex markdown (excluding claude-code.md & assets/)
    for md in sorted(CODEX_DIR.rglob("*.md")):
        if "assets" in md.parts or md.as_posix().endswith("project-setup/resources/claude-code.md"):
            continue
        text = md.read_text("utf-8")
        leaked = CLAUDE_NS_RE.findall(text)
        if leaked:
            errors.append(
                f"Codex {md.relative_to(CODEX_DIR)}: leaked Claude namespace ref(s) {sorted(set(leaked))}"
            )
        for sk_ref in CODEX_SKILL_RE.findall(text):
            if sk_ref not in found_skills:
                errors.append(
                    f"Codex {md.relative_to(CODEX_DIR)}: unresolved skill ref $creative-writing-skills:{sk_ref}"
                )

    # 4. Native Codex custom subagent TOMLs
    agents_dir = CODEX_DIR / "codex-agents"
    if not agents_dir.is_dir():
        return errors + [f"Codex: missing {agents_dir}"]

    cfg_example = agents_dir / "config.example.toml"
    if not cfg_example.is_file():
        errors.append("Codex: missing codex-agents/config.example.toml")
    else:
        try:
            tomllib.loads(cfg_example.read_text("utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.append(f"Codex config.example.toml: invalid TOML: {exc}")

    agent_tomls = sorted(p for p in agents_dir.glob("*.toml") if p.name != "config.example.toml")
    if len(agent_tomls) != expected_agent_count:
        errors.append(
            f"Codex subagent TOML count {len(agent_tomls)} != expected {expected_agent_count}"
        )

    seen_names: set[str] = set()
    for tp in agent_tomls:
        try:
            data = tomllib.loads(tp.read_text("utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.append(f"Codex agent {tp.name}: invalid TOML: {exc}")
            continue
        name = data.get("name")
        if not name or name != tp.stem:
            errors.append(f"Codex agent {tp.name}: name {name!r} must match filename stem {tp.stem!r}")
        if name in CODEX_BUILTIN_AGENTS:
            errors.append(f"Codex agent {tp.name}: name {name!r} shadows Codex built-in agent")
        if name in seen_names:
            errors.append(f"Codex agent {tp.name}: duplicate agent name {name!r}")
        seen_names.add(str(name))
        if not data.get("description") or not data.get("developer_instructions"):
            errors.append(f"Codex agent {tp.name}: missing description or developer_instructions")
        effort = data.get("model_reasoning_effort")
        if effort not in CODEX_VALID_EFFORTS:
            errors.append(f"Codex agent {tp.name}: invalid model_reasoning_effort {effort!r}")
        instr = str(data.get("developer_instructions", ""))
        leaked = CLAUDE_NS_RE.findall(instr)
        if leaked:
            errors.append(f"Codex agent {tp.name}: leaked Claude ref(s) {sorted(set(leaked))}")
        for sk_ref in CODEX_SKILL_RE.findall(instr):
            if sk_ref not in found_skills:
                errors.append(
                    f"Codex agent {tp.name}: unresolved skill ref $creative-writing-skills:{sk_ref}"
                )

    return errors


def main() -> int:
    source_meta = json.loads((SOURCE_PLUGIN / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    expected_version = str(source_meta["version"])
    expected_skills = {p.name for p in (SOURCE_PLUGIN / "skills").iterdir() if p.is_dir()}
    expected_agents = {p.stem for p in (SOURCE_PLUGIN / "agents").glob("*.md")}

    errors: list[str] = []
    errors.extend(validate_antigravity(expected_version, expected_skills, expected_agents))
    errors.extend(validate_codex(expected_version, expected_skills, len(expected_agents)))

    if errors:
        print(f"check_harnesses: FAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"check_harnesses: PASSED (v{expected_version}; "
        f"Antigravity: {len(expected_skills)} skills + {len(expected_agents)} agents; "
        f"Codex: {len(expected_skills)} skills + openai.yaml + {len(expected_agents)} TOML subagents)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
