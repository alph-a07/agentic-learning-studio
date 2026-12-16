#!/bin/sh
# Agentic Learning Studio — Universal Uninstaller (v5.0.0)
# Safely removes Agentic Learning Studio skills, subagents, and CLI wrappers
# across AI coding agents while strictly preserving user workspaces and notes.

set -e
(set -o pipefail) 2>/dev/null && set -o pipefail || true

echo "=========================================================="
echo "  Agentic Learning Studio — Skill Uninstaller (v5.0.0)    "
echo "=========================================================="

HOME_DIR="${HOME:-}"
if [ -z "$HOME_DIR" ] && [ -n "${USERPROFILE:-}" ]; then
  HOME_DIR="$USERPROFILE"
fi
if [ -z "$HOME_DIR" ]; then
  echo "❌ Error: Could not determine user home directory." >&2
  exit 1
fi

XDG_CONFIG="${XDG_CONFIG_HOME:-$HOME_DIR/.config}"
GLOBAL_STUDIO_DIR="${ALS_GLOBAL_DIR:-$HOME_DIR/.learning-studio}"

PURGE_GLOBAL_CONFIG=false
INTERACTIVE=true

for arg in "$@"; do
  case "$arg" in
    --purge) PURGE_GLOBAL_CONFIG=true ;;
    --defaults|--non-interactive|-y) INTERACTIVE=false ;;
    --help|-h)
      echo "Agentic Learning Studio Uninstaller"
      echo "Usage: uninstall.sh [OPTIONS]"
      echo ""
      echo "Options:"
      echo "  --purge        Also remove ~/.learning-studio/ global cache, CLI, and PATH entries"
      echo "  -y, --defaults Non-interactive removal"
      exit 0
      ;;
  esac
done

TTY_IN=""
if [ -n "${CI:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ] || [ -n "${CONTINUOUS_INTEGRATION:-}" ] || [ "$INTERACTIVE" = false ]; then
  INTERACTIVE=false
elif [ -t 0 ]; then
  TTY_IN="-"
elif [ -t 1 ] && (exec < /dev/tty) 2>/dev/null; then
  TTY_IN="/dev/tty"
else
  INTERACTIVE=false
fi

read_input() {
  if [ "$TTY_IN" = "/dev/tty" ]; then
    read -r "$1" < /dev/tty || true
  else
    read -r "$1" || true
  fi
}

ALL_SKILL_NAMES="als als-onboard als-teach als-complete als-review"
ALL_AGENT_NAMES="als-curriculum-architect als-pedagogy-analyzer als-lesson-crafter als-pedagogy-auditor als-sounding-board als-notes-crafter"

FOUND_FILE="$(mktemp 2>/dev/null || printf '/tmp/als_uninstall_%s\n' "$$")"
cleanup() {
  rm -f "$FOUND_FILE"
}
trap cleanup EXIT INT TERM

: > "$FOUND_FILE"
while IFS= read -r parent; do
  [ -n "$parent" ] || continue
  if [ -d "$parent" ]; then
    for item in $ALL_SKILL_NAMES; do
      if [ -d "$parent/$item" ]; then
        printf '%s\n' "$parent/$item" >> "$FOUND_FILE"
      fi
    done
  fi
done <<EOF
$HOME_DIR/.gemini/antigravity/skills
$HOME_DIR/.gemini/config/skills
$HOME_DIR/.agents/skills
$HOME_DIR/.claude/skills
$XDG_CONFIG/claude/skills
$HOME_DIR/.cursor/skills
$HOME_DIR/Library/Application Support/Cursor/User/skills
$XDG_CONFIG/Cursor/User/skills
$HOME_DIR/.codex/skills
$XDG_CONFIG/codex/skills
$GLOBAL_STUDIO_DIR/skills
EOF

if [ ! -s "$FOUND_FILE" ]; then
  echo "ℹ️  No active skill installations found in agent discovery paths."
else
  echo "🔍 Discovered active skill installations:"
  while IFS= read -r loc; do
    [ -n "$loc" ] || continue
    echo "   • $loc"
  done < "$FOUND_FILE"
fi

echo ""
echo "🛡️  Safety Guarantee:"
echo "   This ONLY removes Agentic Learning Studio skills, agents, and CLI wrappers."
echo "   Your project workspaces (.learning-studio/), notes, and mastery logs remain intact."
echo ""

if [ "$INTERACTIVE" = true ]; then
  printf "👉 Remove Agentic Learning Studio from all agents? [y/N]: "
  read_input confirm_uninstall
  case "$confirm_uninstall" in
    y*|Y*) ;;
    *) echo "❌ Uninstallation aborted."; exit 0 ;;
  esac
fi

REMOVED_COUNT=0
while IFS= read -r loc; do
  [ -n "$loc" ] || continue
  if [ -d "$loc" ]; then
    rm -rf "$loc"
    echo "   🗑️  Removed: $loc"
    REMOVED_COUNT=$((REMOVED_COUNT + 1))
  fi
done < "$FOUND_FILE"

while IFS= read -r aparent; do
  [ -n "$aparent" ] || continue
  if [ -d "$aparent" ]; then
    for ag in $ALL_AGENT_NAMES; do
      rm -rf "$aparent/$ag" "$aparent/${ag}.md" 2>/dev/null || true
    done
  fi
done <<EOF
$HOME_DIR/.gemini/antigravity/agents
$HOME_DIR/.gemini/config/agents
$HOME_DIR/.agents/agents
$HOME_DIR/.claude/agents
$XDG_CONFIG/claude/agents
$HOME_DIR/.cursor/agents
$HOME_DIR/Library/Application Support/Cursor/User/agents
$XDG_CONFIG/Cursor/User/agents
$HOME_DIR/.codex/agents
$XDG_CONFIG/codex/agents
$GLOBAL_STUDIO_DIR/agents
EOF

if [ -d "$GLOBAL_STUDIO_DIR/bin" ]; then
  rm -f "$GLOBAL_STUDIO_DIR/bin/als" "$GLOBAL_STUDIO_DIR/bin/als.cmd" "$GLOBAL_STUDIO_DIR/bin/als.ps1"
  echo "   🗑️  Removed CLI wrappers from $GLOBAL_STUDIO_DIR/bin"
fi

for bin_link in "$HOME_DIR/.local/bin/als" "/usr/local/bin/als"; do
  if [ -L "$bin_link" ]; then
    _target="$(readlink "$bin_link" 2>/dev/null || echo "")"
    case "$_target" in
      *"/.learning-studio/"*|*"${GLOBAL_STUDIO_DIR}/"*)
        rm -f "$bin_link" 2>/dev/null && echo "   🗑️  Removed symlink: $bin_link" || true
        ;;
    esac
  fi
done

if [ -d "$HOME_DIR/.claude/commands" ]; then
  for item in $ALL_SKILL_NAMES; do
    if [ -f "$HOME_DIR/.claude/commands/${item}.md" ]; then
      rm -f "$HOME_DIR/.claude/commands/${item}.md"
      echo "   🗑️  Removed command: $HOME_DIR/.claude/commands/${item}.md"
    fi
  done
fi
if [ -d "$HOME_DIR/.codex/prompts" ]; then
  for item in $ALL_SKILL_NAMES; do
    if [ -f "$HOME_DIR/.codex/prompts/${item}.md" ]; then
      rm -f "$HOME_DIR/.codex/prompts/${item}.md"
      echo "   🗑️  Removed prompt: $HOME_DIR/.codex/prompts/${item}.md"
    fi
  done
fi

if [ "$PURGE_GLOBAL_CONFIG" = true ]; then
  echo ""
  echo "🧹 Purging global studio directory and shell PATH entries..."
  clean_profile_path() {
    p_file="$1"
    [ -f "$p_file" ] || return 0
    if grep -q "\.learning-studio/bin" "$p_file" 2>/dev/null; then
      if command -v python3 >/dev/null 2>&1; then
        if python3 - "$p_file" <<'PYEOF'
import sys
p = sys.argv[1]
with open(p, "r", encoding="utf-8", errors="ignore") as f:
    lines = f.readlines()
new_lines = [l for l in lines if "# Agentic Learning Studio CLI" not in l and ".learning-studio/bin" not in l]
with open(p, "w", encoding="utf-8") as f:
    f.writelines(new_lines)
PYEOF
        then
          echo "   ✅ Cleaned PATH from: $p_file"
        fi
      fi
    fi
  }
  clean_profile_path "$HOME_DIR/.zshrc"
  clean_profile_path "$HOME_DIR/.bashrc"
  clean_profile_path "$HOME_DIR/.bash_profile"
  clean_profile_path "$HOME_DIR/.profile"
  rm -f "$HOME_DIR/.config/fish/conf.d/als.fish" 2>/dev/null || true

  if [ -d "$GLOBAL_STUDIO_DIR" ]; then
    rm -rf "$GLOBAL_STUDIO_DIR"
    echo "   🗑️  Purged global directory: $GLOBAL_STUDIO_DIR"
  fi
fi

echo ""
echo "=========================================================="
echo "✅ Uninstallation Complete! ($REMOVED_COUNT location(s) cleaned)"
echo "=========================================================="
