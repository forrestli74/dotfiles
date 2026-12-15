#!/usr/bin/env bash
# Sync shared agent instructions (AGENTS.md) and skills across all harnesses via ~/.agents/
set -e

# Pull in safe_link (handles existing files / .local backups)
source "$(dirname "$0")/../../util.sh"

# Resolve absolute paths so symlinks point cleanly at the repo
DIR="$(cd "$(dirname "$0")" && pwd)"
OLD_CLAUDE_SKILLS="$(cd "$DIR/.." && pwd)/claude/skills"
AGENTS_DIR="$HOME/.agents"
AGENTS_SKILLS_DIR="$AGENTS_DIR/skills"

# Ensure ~/.agents/skills is a real directory so `npx skills add` can install real dirs here
# without polluting the dotfiles repo
if [[ -L "$AGENTS_SKILLS_DIR" ]]; then
  rm "$AGENTS_SKILLS_DIR"
fi
mkdir -p "$AGENTS_SKILLS_DIR"

# Prune dangling links to skills removed or moved in the repo (leaves npx-managed dirs untouched)
for link in "$AGENTS_SKILLS_DIR"/*; do
  if [[ -L "$link" ]] && [[ ! -e "$link" ]]; then
    case "$(readlink "$link")" in
      "$DIR"/skills/*|"$OLD_CLAUDE_SKILLS"/*) rm "$link" ;;
    esac
  fi
done

# Link each tracked skill into the shared ~/.agents/skills/ hub
# (read natively by dsh, opencode, and codex)
for skill in "$DIR"/skills/*; do
  [[ -e "$skill" ]] || continue
  safe_link "$skill" "$AGENTS_SKILLS_DIR/$(basename "$skill")"
done

# Shared AGENTS.md at ~/.agents/AGENTS.md (read natively by dsh)
safe_link "$DIR/AGENTS.md" "$AGENTS_DIR/AGENTS.md"

# Antigravity (agy CLI, IDE, and T3 Code ACP via ~/.t3/.../config/skills -> ~/.gemini/config/skills)
GEMINI_CONFIG_DIR="$HOME/.gemini/config"
mkdir -p "$GEMINI_CONFIG_DIR"
safe_link "$AGENTS_SKILLS_DIR" "$GEMINI_CONFIG_DIR/skills"
safe_link "$DIR/AGENTS.md" "$GEMINI_CONFIG_DIR/AGENTS.md"

# OpenCode (skills read natively from ~/.agents/skills; global instructions live in ~/.config/opencode)
OPENCODE_CONFIG_DIR="$HOME/.config/opencode"
mkdir -p "$OPENCODE_CONFIG_DIR"
safe_link "$DIR/AGENTS.md" "$OPENCODE_CONFIG_DIR/AGENTS.md"

# Codex (skills read natively from ~/.agents/skills; global instructions live in ~/.codex)
CODEX_DIR="$HOME/.codex"
mkdir -p "$CODEX_DIR"
safe_link "$DIR/AGENTS.md" "$CODEX_DIR/AGENTS.md"
