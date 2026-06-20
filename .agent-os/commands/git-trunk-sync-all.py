#!/usr/bin/env python3
"""
DEPRECATED: This command has been replaced by /git sync --all

This wrapper provides backward compatibility.
Please update your workflow to use: /git sync --all
"""

import os
import sys
import subprocess
from pathlib import Path

print("⚠️  DEPRECATED: Use '/git sync --all' instead")
print("   Redirecting to new command...\n")

# Convert old command to new format. Derive the subcommand from THIS file's
# name so each fixed-purpose shim maps to the right /git subcommand, rather
# than comparing two identical string literals (which always took the first
# branch and left every other branch unreachable).
args = sys.argv[1:]
name = Path(__file__).stem  # e.g. "git-trunk-sync-all"
new_args = []

if "sync-all" in name:
    new_args.extend(["sync", "--all"])
elif "sync" in name:
    new_args.append("sync")
elif "trunk-flow" in name or "trunk" in name:
    new_args.append("trunk")
elif "status" in name:
    new_args.append("status")
elif "commit" in name:
    new_args.append("commit")
    new_args.extend(args)  # Pass commit message
else:
    new_args.append("help")

# Resolve git.py next to this script; honour WORKSPACE_HUB_ROOT if set.
git_py = Path(__file__).resolve().parent / "git.py"
workspace_root = os.environ.get("WORKSPACE_HUB_ROOT")
if workspace_root:
    candidate = Path(workspace_root) / ".agent-os" / "commands" / "git.py"
    if candidate.exists():
        git_py = candidate

cmd = [sys.executable, str(git_py)] + new_args
subprocess.run(cmd)
