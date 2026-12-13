#!/usr/bin/env python3
"""Install, symlink, or remove the bundled Codex custom subagent TOML files.

Codex discovers custom subagent definitions in:
  - <project>/.codex/agents/<name>.toml   (project-scoped, recommended)
  - ~/.codex/agents/<name>.toml           (global / personal)

Examples:
    python3 scripts/install_codex_agents.py --project /path/to/my-story
    python3 scripts/install_codex_agents.py --project /path/to/my-story --symlink
    python3 scripts/install_codex_agents.py --global
    python3 scripts/install_codex_agents.py --global --uninstall
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "plugins" / "codex" / "codex-agents"
EXCLUDE_FILES = {"config.example.toml"}


def list_agent_tomls() -> list[pathlib.Path]:
    if not SRC_DIR.is_dir():
        raise FileNotFoundError(
            f"Codex agent TOMLs not found at {SRC_DIR}. Run `python3 scripts/build_harnesses.py` first."
        )
    return sorted(p for p in SRC_DIR.glob("*.toml") if p.name not in EXCLUDE_FILES)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument(
        "--project",
        type=pathlib.Path,
        help="Install into <project>/.codex/agents/ (recommended for writing projects).",
    )
    scope.add_argument(
        "--global",
        dest="is_global",
        action="store_true",
        help="Install into ~/.codex/agents/ across all Codex sessions.",
    )
    parser.add_argument(
        "--symlink",
        action="store_true",
        help="Symlink TOML files to this checkout so `git pull` updates them automatically.",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove this package's installed Codex agent TOML files from the target scope.",
    )
    args = parser.parse_args()

    target_dir = (
        pathlib.Path.home() / ".codex" / "agents"
        if args.is_global
        else args.project.expanduser().resolve() / ".codex" / "agents"
    )
    agent_files = list_agent_tomls()

    if args.uninstall:
        removed = 0
        for src in agent_files:
            dst = target_dir / src.name
            if dst.exists() or dst.is_symlink():
                dst.unlink()
                removed += 1
        print(f"Removed {removed} Codex custom agent(s) from {target_dir}")
        return 0

    target_dir.mkdir(parents=True, exist_ok=True)
    for src in agent_files:
        dst = target_dir / src.name
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        if args.symlink:
            dst.symlink_to(src.resolve())
        else:
            shutil.copy2(src, dst)

    mode = "symlinked" if args.symlink else "copied"
    print(f"Installed ({mode}) {len(agent_files)} Codex custom agents into {target_dir}:")
    print("  " + ", ".join(p.stem for p in agent_files))
    print("\nTip: start a new Codex session (and run `/subagents` in CLI to inspect threads).")
    if not args.is_global:
        print(
            f"Optional: merge `{SRC_DIR / 'config.example.toml'}` into "
            f"`{target_dir.parent / 'config.toml'}` to tune concurrency."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
