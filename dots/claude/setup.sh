#!/usr/bin/env bash
# Symlink tracked Claude config files into ~/.claude/
set -e
# Pull in safe_link (handles existing files / .local backups)
source "$(dirname "$0")/../../util.sh"

# Ensure ~/.claude exists as the link target directory
CLAUDE_DIR="$HOME/.claude"
mkdir -p "$CLAUDE_DIR"

# Resolve absolute paths so symlinks point at the repo, not relative paths
DIR="$(cd "$(dirname "$0")" && pwd)"
AGENTS_DIR="$(cd "$DIR/../agents" && pwd)"

# Link every tracked item in this directory into ~/.claude/, except this script itself
for item in "$DIR"/*; do
  [[ "$(basename "$item")" == "setup.sh" ]] && continue
  safe_link "$item" "$CLAUDE_DIR/$(basename "$item")"
done

# Global instructions: one shared AGENTS.md (all agents), exposed to Claude Code as CLAUDE.md
safe_link "$AGENTS_DIR/AGENTS.md" "$CLAUDE_DIR/CLAUDE.md"

# skills/: ~/.claude/skills must stay a real directory (NOT a symlink to ~/.agents/skills or the repo),
# otherwise `npx skills add` writes relative links (../../.agents/skills/...) that self-loop or pollute git.
SKILLS_DIR="$CLAUDE_DIR/skills"
if [[ -L "$SKILLS_DIR" ]]; then
  rm "$SKILLS_DIR"
fi
mkdir -p "$SKILLS_DIR"

# Prune dangling links to skills removed or moved from dots/{claude,agents}/skills (leaves npx links alone)
for link in "$SKILLS_DIR"/*; do
  if [[ -L "$link" ]] && [[ ! -e "$link" ]]; then
    case "$(readlink "$link")" in
      "$AGENTS_DIR"/skills/*|"$DIR"/skills/*) rm "$link" ;;
    esac
  fi
done

# Link each tracked shared skill into ~/.claude/skills/
for skill in "$AGENTS_DIR"/skills/*; do
  [[ -e "$skill" ]] || continue
  safe_link "$skill" "$SKILLS_DIR/$(basename "$skill")"
done

# MCP servers: user-scope MCP config lives in ~/.claude.json (not tracked), so register it here.
# Headless Playwright (no window / no extra Dock icon); replaces the official playwright plugin,
# which is disabled in settings.json.
if command -v claude >/dev/null 2>&1; then
  claude mcp get playwright-headless >/dev/null 2>&1 \
    || claude mcp add --scope user playwright-headless -- npx @playwright/mcp@latest --headless
fi
