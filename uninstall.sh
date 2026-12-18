#!/bin/sh
# Agentic Learning Studio — Universal Uninstaller (v5.1.0)
# Removes Agentic Learning Studio (and legacy System Design Studio) skills,
# subagents, chat commands, CLI wrappers and PATH entries across AI coding agents.
# Learning workspaces are kept unless --purge is passed.

set -e
(set -o pipefail) 2>/dev/null && set -o pipefail || true

echo "=========================================================="
echo "  Agentic Learning Studio — Skill Uninstaller (v5.1.0)    "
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
LEGACY_STUDIO_DIR="${SDS_GLOBAL_DIR:-$HOME_DIR/.system-design-studio}"

PURGE=false
INTERACTIVE=true

for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=true ;;
    --defaults|--non-interactive|-y) INTERACTIVE=false ;;
    --help|-h)
      echo "Agentic Learning Studio Uninstaller"
      echo "Usage: uninstall.sh [OPTIONS]"
      echo ""
      echo "Always removes: skills, subagents, chat commands, the als/sds CLI and their PATH entries."
      echo ""
      echo "Options:"
      echo "  --purge        Also delete every learning project, notes, settings, instructions,"
      echo "                 the project registry and the global studio directory"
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
LEGACY_SKILL_NAMES="agentic-learning-studio als-config als-curriculum als-dashboard als-delete als-instructions als-notes als-open als-profile als-projects als-rollback als-status als-update system-design-studio sds-complete sds-config sds-curriculum sds-dashboard sds-delete sds-discuss sds-notes sds-open sds-projects sds-rollback sds-status sds-teach sds-update"
ALL_AGENT_NAMES="als-curriculum-architect als-pedagogy-analyzer als-lesson-crafter als-pedagogy-auditor als-sounding-board als-notes-crafter sds-dialectic-challenger sds-lesson-crafter sds-notes-crafter sds-pedagogy-auditor"

FOUND_FILE="$(mktemp 2>/dev/null || printf '/tmp/als_uninstall_%s\n' "$$")"
PROJECTS_FILE="$(mktemp 2>/dev/null || printf '/tmp/als_uninstall_projects_%s\n' "$$")"
cleanup() {
  rm -f "$FOUND_FILE" "$PROJECTS_FILE"
}
trap cleanup EXIT INT TERM

SKILL_PARENTS="$HOME_DIR/.gemini/antigravity/skills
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
$LEGACY_STUDIO_DIR/skills"

AGENT_PARENTS="$HOME_DIR/.gemini/antigravity/agents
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
$LEGACY_STUDIO_DIR/agents"

: > "$FOUND_FILE"
while IFS= read -r parent; do
  [ -n "$parent" ] || continue
  [ -d "$parent" ] || continue
  for item in $ALL_SKILL_NAMES; do
    if [ -d "$parent/$item" ]; then
      printf '%s\n' "$parent/$item" >> "$FOUND_FILE"
    fi
  done
  for item in $LEGACY_SKILL_NAMES; do
    if [ -f "$parent/$item/SKILL.md" ]; then
      printf '%s\n' "$parent/$item" >> "$FOUND_FILE"
    fi
  done
done <<EOF
$SKILL_PARENTS
EOF

# Registered projects, read before the registry itself is deleted.
: > "$PROJECTS_FILE"
if [ "$PURGE" = true ]; then
  if command -v python3 >/dev/null 2>&1; then
    python3 - "$HOME_DIR" "$GLOBAL_STUDIO_DIR" "$LEGACY_STUDIO_DIR" > "$PROJECTS_FILE" <<'PYEOF' || true
import json
import os
import sys

home, global_dir, legacy_dir = (os.path.realpath(p) for p in sys.argv[1:4])
seen = set()
for studio_dir in (global_dir, legacy_dir):
    try:
        with open(os.path.join(studio_dir, "projects.json"), encoding="utf-8") as f:
            registry = json.load(f)
    except (OSError, ValueError):
        continue
    for project in registry.get("projects", []) if isinstance(registry, dict) else []:
        raw = project.get("projectPath") if isinstance(project, dict) else None
        if not raw:
            continue
        path = os.path.realpath(os.path.expanduser(raw))
        if path in seen or not os.path.isdir(path):
            continue
        seen.add(path)
        notes = project.get("notesDir") or ""
        notes = os.path.realpath(os.path.expanduser(notes)) if notes else ""
        print(f"{path}\t{notes}")
PYEOF
  else
    echo "⚠️  python3 not found: registered projects outside $GLOBAL_STUDIO_DIR cannot be located and will be kept."
  fi
fi

if [ ! -s "$FOUND_FILE" ]; then
  echo "ℹ️  No active skill installations found in agent discovery paths."
else
  echo "🔍 Discovered skill installations:"
  while IFS= read -r loc; do
    [ -n "$loc" ] || continue
    echo "   • $loc"
  done < "$FOUND_FILE"
fi

echo ""
echo "This will remove skills, subagents, chat commands, the als/sds CLI and their PATH entries."
if [ "$PURGE" = true ]; then
  echo ""
  echo "⚠️  --purge will also permanently delete:"
  echo "   • $GLOBAL_STUDIO_DIR (settings, instructions, project registry, default projects)"
  if [ -d "$LEGACY_STUDIO_DIR" ]; then
    echo "   • $LEGACY_STUDIO_DIR (legacy System Design Studio data)"
  fi
  while IFS="	" read -r project_path _notes; do
    [ -n "$project_path" ] || continue
    echo "   • Learning workspace and notes in: $project_path"
  done < "$PROJECTS_FILE"
else
  echo "Your learning workspaces (.learning-studio/), notes and mastery logs are kept. Use --purge to delete them too."
fi
echo ""

if [ "$INTERACTIVE" = true ]; then
  if [ "$PURGE" = true ]; then
    printf "👉 Remove Agentic Learning Studio and delete all learning data? [y/N]: "
  else
    printf "👉 Remove Agentic Learning Studio from all agents? [y/N]: "
  fi
  read_input confirm_uninstall
  case "$confirm_uninstall" in
    y*|Y*) ;;
    *) echo "❌ Uninstallation aborted."; exit 0 ;;
  esac
fi

# Stop dashboards and highlight servers that run from the files being removed.
if command -v ps >/dev/null 2>&1; then
  ps -eo pid=,args= 2>/dev/null | while read -r pid args; do
    case "$args" in
      *serve-dashboard.py*|*highlight-server.py*) ;;
      *) continue ;;
    esac
    owned=false
    case "$args" in
      *"$GLOBAL_STUDIO_DIR/"*|*"$LEGACY_STUDIO_DIR/"*) owned=true ;;
    esac
    if [ "$owned" = false ]; then
      while IFS= read -r loc; do
        [ -n "$loc" ] || continue
        case "$args" in *"$loc/"*) owned=true ;; esac
      done < "$FOUND_FILE"
    fi
    if [ "$owned" = true ]; then
      kill "$pid" 2>/dev/null && echo "   🛑 Stopped running studio server (pid $pid)" || true
    fi
  done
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
$AGENT_PARENTS
EOF

for cmd_parent in "$HOME_DIR/.claude/commands" "$HOME_DIR/.codex/prompts"; do
  [ -d "$cmd_parent" ] || continue
  for item in $ALL_SKILL_NAMES $LEGACY_SKILL_NAMES; do
    if [ -f "$cmd_parent/${item}.md" ]; then
      rm -f "$cmd_parent/${item}.md"
      echo "   🗑️  Removed command: $cmd_parent/${item}.md"
    fi
  done
done

# ---------------------------------------------------------------------------
# CLI wrappers, symlinks and PATH entries (always)
# ---------------------------------------------------------------------------
for bin_dir in "$GLOBAL_STUDIO_DIR/bin" "$LEGACY_STUDIO_DIR/bin"; do
  [ -d "$bin_dir" ] || continue
  rm -f "$bin_dir/als" "$bin_dir/als.cmd" "$bin_dir/als.ps1" "$bin_dir/sds" "$bin_dir/sds.cmd" "$bin_dir/sds.ps1"
  rmdir "$bin_dir" 2>/dev/null || true
  echo "   🗑️  Removed CLI wrappers from $bin_dir"
done

for command_name in als sds; do
  for bin_link in "$HOME_DIR/.local/bin/$command_name" "/usr/local/bin/$command_name"; do
    if [ -L "$bin_link" ]; then
      _target="$(readlink "$bin_link" 2>/dev/null || echo "")"
      case "$_target" in
        *"/.learning-studio/"*|*"/.system-design-studio/"*|*"${GLOBAL_STUDIO_DIR}/"*|*"${LEGACY_STUDIO_DIR}/"*)
          rm -f "$bin_link" 2>/dev/null && echo "   🗑️  Removed symlink: $bin_link" || true
          ;;
      esac
    fi
  done
done

clean_profile_path() {
  p_file="$1"
  [ -f "$p_file" ] || return 0
  if ! grep -Fq "# Agentic Learning Studio CLI" "$p_file" 2>/dev/null \
    && ! grep -Fq "# System Design Studio CLI" "$p_file" 2>/dev/null \
    && ! grep -Fq "${GLOBAL_STUDIO_DIR}/bin" "$p_file" 2>/dev/null \
    && ! grep -Fq "${LEGACY_STUDIO_DIR}/bin" "$p_file" 2>/dev/null \
    && ! grep -Fq ".learning-studio/bin" "$p_file" 2>/dev/null \
    && ! grep -Fq ".system-design-studio/bin" "$p_file" 2>/dev/null; then
    return 0
  fi
  if command -v python3 >/dev/null 2>&1; then
    python3 - "$p_file" "${GLOBAL_STUDIO_DIR}/bin" "$HOME_DIR/.learning-studio/bin" "$LEGACY_STUDIO_DIR/bin" "$HOME_DIR/.system-design-studio/bin" "$HOME_DIR" <<'PYEOF' && echo "   ✅ Cleaned PATH from: $p_file"
import sys
import os
import re

p = sys.argv[1]
managed_bins = {os.path.normpath(path) for path in sys.argv[2:6]}
home = os.path.normpath(sys.argv[6])
markers = ("# Agentic Learning Studio CLI", "# System Design Studio CLI")

def is_managed_bin(component):
    component = component.strip()
    component = component.replace("${HOME}", home).replace("$HOME", home)
    if component.startswith("~/"):
        component = os.path.join(home, component[2:])
    return os.path.normpath(component) in managed_bins

with open(p, "r", encoding="utf-8", errors="ignore") as f:
    lines = f.readlines()
new_lines = []
remove_next_path = False
for line in lines:
    if remove_next_path:
        remove_next_path = False
        if not line.strip() or line.lstrip().startswith("export PATH="):
            continue
    if any(marker in line for marker in markers):
        remove_next_path = True
        continue
    match = re.match(r"^(\s*(?:export\s+)?PATH=)(.*?)(\r?\n)?$", line)
    if match:
        prefix, value, newline = match.groups()
        newline = newline or ""
        quote = value[0] if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"" else ""
        if quote:
            value = value[1:-1]
        components = value.split(":")
        filtered = [component for component in components if not is_managed_bin(component)]
        if len(filtered) != len(components):
            if not filtered or filtered == ["$PATH"] or filtered == ["${PATH}"]:
                continue
            line = f"{prefix}{quote}{':'.join(filtered)}{quote}{newline}"
    new_lines.append(line)
with open(p, "w", encoding="utf-8") as f:
    f.writelines(new_lines)
PYEOF
  else
    tmp_profile="${p_file}.als-tmp.$$"
    awk -v g="${GLOBAL_STUDIO_DIR}/bin" -v l="${LEGACY_STUDIO_DIR}/bin" '
      /# Agentic Learning Studio CLI|# System Design Studio CLI/ { next }
      /PATH=/ && (index($0, g) || index($0, l) || index($0, ".learning-studio/bin") || index($0, ".system-design-studio/bin")) { next }
      { print }
    ' "$p_file" > "$tmp_profile" && cat "$tmp_profile" > "$p_file"
    rm -f "$tmp_profile"
    echo "   ✅ Cleaned PATH from: $p_file"
  fi
}

for profile in .zshrc .zprofile .zshenv .bashrc .bash_profile .profile; do
  clean_profile_path "$HOME_DIR/$profile"
done
for fish_file in "$XDG_CONFIG/fish/conf.d/als.fish" "$XDG_CONFIG/fish/conf.d/sds.fish" "$HOME_DIR/.config/fish/conf.d/als.fish" "$HOME_DIR/.config/fish/conf.d/sds.fish"; do
  if [ -f "$fish_file" ]; then
    rm -f "$fish_file" && echo "   ✅ Removed fish PATH config: $fish_file"
  fi
done

# ---------------------------------------------------------------------------
# --purge: every project, note, setting and the global studio directories
# ---------------------------------------------------------------------------
if [ "$PURGE" = true ]; then
  echo ""
  echo "🧹 Purging learning projects and studio data..."

  HOME_REAL="$(cd "$HOME_DIR" 2>/dev/null && pwd -P || echo "$HOME_DIR")"
  while IFS="	" read -r project_path notes_dir; do
    [ -n "$project_path" ] || continue
    case "$project_path" in
      /|"$HOME_REAL") echo "   ⚠️  Skipped unsafe project path: $project_path"; continue ;;
    esac
    case "$HOME_REAL/" in
      "$project_path"/*) echo "   ⚠️  Skipped project path containing your home folder: $project_path"; continue ;;
    esac
    for state_dir in .learning-studio .system-design; do
      if [ -e "$project_path/$state_dir" ] || [ -L "$project_path/$state_dir" ]; then
        rm -rf "$project_path/$state_dir"
      fi
    done
    case "$notes_dir" in
      "$project_path"/*)
        rm -rf "$notes_dir"
        ;;
      "")
        rm -rf "$project_path/notes"
        ;;
      *)
        if [ -d "$notes_dir" ]; then
          echo "   ℹ️  Kept notes outside the project folder: $notes_dir"
        fi
        ;;
    esac
    if rmdir "$project_path" 2>/dev/null; then
      echo "   🗑️  Deleted project: $project_path"
    else
      echo "   🗑️  Deleted learning data in: $project_path (other files in the folder were kept)"
    fi
  done < "$PROJECTS_FILE"

  for studio_dir in "$GLOBAL_STUDIO_DIR" "$LEGACY_STUDIO_DIR"; do
    if [ -d "$studio_dir" ]; then
      rm -rf "$studio_dir"
      echo "   🗑️  Purged studio directory: $studio_dir"
    fi
  done
fi

echo ""
echo "=========================================================="
echo "✅ Uninstallation Complete! ($REMOVED_COUNT location(s) cleaned)"
echo "=========================================================="
echo "Open a new terminal so the PATH change takes effect."
