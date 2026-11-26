#!/usr/bin/env python3
"""Install the bundled skill locally; updates keep a recoverable backup."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

SKILL_NAME = "mac-app-disposition"


def skill_name(directory):
    content = (directory / "SKILL.md").read_text()
    match = re.search(r"(?m)^name:\s*([a-z0-9-]+)\s*$", content)
    return match.group(1) if match else None


def install(source, destination, update=False, dry_run=False):
    source = source.resolve(strict=True)
    destination = destination.expanduser().absolute()
    if destination.name != SKILL_NAME:
        raise ValueError("Destination directory must be named " + SKILL_NAME)
    if destination.is_symlink():
        raise ValueError("Refusing to replace a symbolic-link destination")
    resolved = destination.resolve()
    if resolved == source or source in resolved.parents or resolved in source.parents:
        raise ValueError("Destination and source must be separate directories")
    if skill_name(source) != SKILL_NAME:
        raise ValueError("Bundled skill identity does not match")
    if destination.exists():
        if not update:
            raise FileExistsError("Skill already exists; use --update to retain a backup and replace it")
        if not destination.is_dir() or skill_name(destination) != SKILL_NAME:
            raise ValueError("Refusing to replace a directory containing a different skill")
    if dry_run:
        print("Would install: " + str(destination))
        print("Existing skill would be backed up: " + str(destination.exists()))
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".mac-app-skill-install-", dir=destination.parent))
    stage = work / SKILL_NAME
    backup = None
    try:
        shutil.copytree(source, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "target", "dist", "gen"))
        if skill_name(stage) != SKILL_NAME:
            raise ValueError("Staged skill identity does not match")
        if destination.exists():
            backup = destination.with_name(SKILL_NAME + ".backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
            destination.rename(backup)
        try:
            stage.rename(destination)
        except Exception:
            if backup and not destination.exists():
                backup.rename(destination)
            raise
        print("Installed: " + str(destination))
        if backup:
            print("Previous version retained: " + str(backup))
    finally:
        if work.exists():
            shutil.rmtree(work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    parser.add_argument("--destination", type=Path, default=default_home / "skills" / SKILL_NAME)
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1] / "skills" / SKILL_NAME
    try:
        install(source, args.destination, args.update, args.dry_run)
    except (OSError, ValueError) as exc:
        print("Installation failed: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
