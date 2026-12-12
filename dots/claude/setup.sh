#!/usr/bin/env bash
# Symlink tracked Claude config files into ~/.claude/
set -e
# Pull in safe_link (handles existing files / .local backups)
source "$(dirname "$0")/../../util.sh"

# Ensure ~/.claude exists as the link target directory
CLAUDE_DIR="$HOME/.claude"
mkdir -p "$CLAUDE_DIR"

# Resolve absolute path to this script's directory so symlinks point at the repo, not relative paths
DIR="$(cd "$(dirname "$0")" && pwd)"
# Link every tracked item in this directory into ~/.claude/, except this script itself
for item in "$DIR"/*; do
  [ "$(basename "$item")" = "setup.sh" ] && continue
  # skills/ is handled below: it must be a real dir so `npx skills add` can drop links in it
  [ "$(basename "$item")" = "skills" ] && continue
  safe_link "$item" "$CLAUDE_DIR/$(basename "$item")"
done

# Global instructions: one shared AGENTS.md (all agents), exposed to Claude Code as CLAUDE.md
safe_link "$(cd "$DIR/../agents" && pwd)/AGENTS.md" "$CLAUDE_DIR/CLAUDE.md"

# skills/: ~/.claude/skills is a real directory (NOT a symlink into the repo), otherwise
# `npx skills add` creates its relative links (../../.agents/...) inside the repo, where they dangle.
SKILLS_DIR="$CLAUDE_DIR/skills"
# Migrate from the old whole-directory symlink
[ -L "$SKILLS_DIR" ] && rm "$SKILLS_DIR"
mkdir -p "$SKILLS_DIR"
for skill in "$DIR"/skills/*; do
  # skip dangling links (e.g. leftovers from npx) -- those are not tracked skills
  [ -e "$skill" ] || continue
  safe_link "$skill" "$SKILLS_DIR/$(basename "$skill")"
done
# Prune links to skills deleted from the repo (leaves npx-managed links alone)
for link in "$SKILLS_DIR"/*; do
  if [ -L "$link" ] && [ ! -e "$link" ]; then
    case "$(readlink "$link")" in "$DIR"/skills/*) rm "$link" ;; esac
  fi
done

# MCP servers: user-scope MCP config lives in ~/.claude.json (not tracked), so register it here.
# Headless Playwright (no window / no extra Dock icon); replaces the official playwright plugin,
# which is disabled in settings.json.
if command -v claude >/dev/null 2>&1; then
  claude mcp get playwright-headless >/dev/null 2>&1 \
    || claude mcp add --scope user playwright-headless -- npx @playwright/mcp@latest --headless
fi
