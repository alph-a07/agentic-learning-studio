#!/bin/sh
# Agentic Learning Studio — Universal Agent Skill Installer (v5.2.0)
# Configures global studio preferences (~/.learning-studio/config.json)
# and installs the als skill, 4 agentic chat commands, 6 specialized subagents,
# and the 7-command mechanical CLI (`als`) across AI coding agents.
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/install.sh | bash
#   ./install.sh [--theme <theme>] [--notes <true|false>] [--notes-structure <mode>] [--defaults]

set -e
(set -o pipefail) 2>/dev/null && set -o pipefail || true

REPO_URL="${ALS_REPO_URL:-https://github.com/alph-a07/agentic-learning-studio.git}"
ARCHIVE_URL="${ALS_ARCHIVE_URL:-https://github.com/alph-a07/agentic-learning-studio/archive/refs/heads/main.tar.gz}"
SKILL_NAME="als"

echo "=========================================================="
echo "  Agentic Learning Studio — Universal Installer (v5.2.0)  "
echo "=========================================================="

OS_TYPE="$(uname -s 2>/dev/null || echo "Unknown")"
case "$OS_TYPE" in
  Darwin*)  PLATFORM="macos" ;;
  Linux*)   PLATFORM="linux" ;;
  CYGWIN*|MINGW*|MSYS*) PLATFORM="windows" ;;
  FreeBSD*|OpenBSD*|NetBSD*) PLATFORM="bsd" ;;
  *)        PLATFORM="unix" ;;
esac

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
GLOBAL_CONFIG="${GLOBAL_STUDIO_DIR}/config.json"
GLOBAL_PROJECTS="${GLOBAL_STUDIO_DIR}/projects.json"
GLOBAL_BIN="${GLOBAL_STUDIO_DIR}/bin"

THEME_STYLE="slate-clean"
OUTPUT_FORMAT="html"
AUTO_NOTES="true"
NOTES_STRUCTURE="per-topic"
INTERACTIVE=true
MANUAL_AGENT_SELECTION=false

INSTALL_ALL=false
INSTALL_ANTIGRAVITY=false
INSTALL_CLAUDE=false
INSTALL_CURSOR=false
INSTALL_CODEX=false

if [ -f "$GLOBAL_CONFIG" ] && command -v python3 >/dev/null 2>&1; then
  THEME_STYLE="$(python3 -c "import json, sys; d=json.load(open(sys.argv[1])); print(d.get('themeId') or d.get('artifactStyle') or 'slate-clean')" "$GLOBAL_CONFIG" 2>/dev/null || echo "slate-clean")"
  NOTES_STRUCTURE="$(python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get('notesStructure', 'per-topic'))" "$GLOBAL_CONFIG" 2>/dev/null || echo "per-topic")"
  AUTO_NOTES="$(python3 -c "import json, sys; print(str(json.load(open(sys.argv[1])).get('autoGenerateNotes', True)).lower())" "$GLOBAL_CONFIG" 2>/dev/null || echo "true")"
fi

EXPLICIT_THEME=false
EXPLICIT_NOTES=false
EXPLICIT_STRUCT=false

while [ $# -gt 0 ]; do
  case "$1" in
    --all|-a) INSTALL_ALL=true; MANUAL_AGENT_SELECTION=true ;;
    --antigravity|--gemini) INSTALL_ANTIGRAVITY=true; MANUAL_AGENT_SELECTION=true ;;
    --claude) INSTALL_CLAUDE=true; MANUAL_AGENT_SELECTION=true ;;
    --cursor) INSTALL_CURSOR=true; MANUAL_AGENT_SELECTION=true ;;
    --codex) INSTALL_CODEX=true; MANUAL_AGENT_SELECTION=true ;;
    --theme=*) THEME_STYLE="${1#*=}"; EXPLICIT_THEME=true ;;
    --theme) shift; THEME_STYLE="$1"; EXPLICIT_THEME=true ;;
    --notes=*) AUTO_NOTES="${1#*=}"; EXPLICIT_NOTES=true ;;
    --notes) shift; AUTO_NOTES="$1"; EXPLICIT_NOTES=true ;;
    --notes-structure=*) NOTES_STRUCTURE="${1#*=}"; EXPLICIT_STRUCT=true ;;
    --notes-structure) shift; NOTES_STRUCTURE="$1"; EXPLICIT_STRUCT=true ;;
    --defaults|--non-interactive|-y) INTERACTIVE=false ;;
    --help|-h)
      echo "Agentic Learning Studio Installer (v5.2.0)"
      echo "Usage: install.sh [OPTIONS]"
      echo ""
      echo "Options:"
      echo "  --theme <id>             slate-clean, editorial-paper, midnight-neon, nordic-frost, warm-amber, solarized-ink, forest-zen"
      echo "  --notes <bool>           true | false"
      echo "  --notes-structure <str>  per-topic | per-cluster | per-tier | single-file"
      echo "  --all, -a                Install for all supported AI agents"
      echo "  --antigravity            Install for Google Antigravity"
      echo "  --claude                 Install for Anthropic Claude Code"
      echo "  --cursor                 Install for Cursor IDE"
      echo "  --codex                  Install for OpenAI Codex"
      echo "  --defaults, -y           Non-interactive install with recommended defaults"
      exit 0
      ;;
    *) ;;
  esac
  shift
done

case "$THEME_STYLE" in
  slate-clean|editorial-paper|midnight-neon|nordic-frost|warm-amber|solarized-ink|forest-zen) ;;
  *)
    echo "⚠️  Warning: Unknown theme '$THEME_STYLE'. Falling back to 'slate-clean'."
    THEME_STYLE="slate-clean"
    ;;
esac

case "$AUTO_NOTES" in
  true|1|yes|y) AUTO_NOTES="true" ;;
  false|0|no|n) AUTO_NOTES="false" ;;
  *) AUTO_NOTES="true" ;;
esac

case "$NOTES_STRUCTURE" in
  per-topic|per-cluster|per-tier|single-file) ;;
  *) NOTES_STRUCTURE="per-topic" ;;
esac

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

if [ "$INTERACTIVE" = true ]; then
  echo ""
  echo "⚙️  Agentic Learning Studio Global Preferences"
  echo "----------------------------------------------------------"
  if [ "$EXPLICIT_THEME" = false ]; then
    echo "🎨 Select Default Lesson Visual Theme (current: ${THEME_STYLE}):"
    echo "   [1] Modern Slate (Dark Tech)"
    echo "   [2] Clean Editorial (Warm Light Paper)"
    echo "   [3] Cyber Obsidian (High Contrast Neon)"
    echo "   [4] Nordic Frost (Polar Calm Dark)"
    echo "   [5] Warm Amber (Espresso Glow)"
    echo "   [6] Solarized Ink (Warm Daylight)"
    echo "   [7] Forest Zen (Botanical Calm)"
    printf "   Choose theme [Enter keeps %s]: " "$THEME_STYLE"
    read_input input_theme
    case "$input_theme" in
      1) THEME_STYLE="slate-clean" ;;
      2) THEME_STYLE="editorial-paper" ;;
      3) THEME_STYLE="midnight-neon" ;;
      4) THEME_STYLE="nordic-frost" ;;
      5) THEME_STYLE="warm-amber" ;;
      6) THEME_STYLE="solarized-ink" ;;
      7) THEME_STYLE="forest-zen" ;;
      *) ;;
    esac
  fi

  if [ "$EXPLICIT_NOTES" = false ]; then
    echo ""
    echo "📝 Auto-Generate Study Notes on Topic Completion? (current: ${AUTO_NOTES})"
    echo "   [1] Enabled"
    echo "   [2] Disabled"
    printf "   Enable notes [Enter keeps %s]: " "$AUTO_NOTES"
    read_input input_notes
    case "$input_notes" in
      1) AUTO_NOTES="true" ;;
      2) AUTO_NOTES="false" ;;
      *) ;;
    esac
  fi

  if [ "$AUTO_NOTES" = "true" ] && [ "$EXPLICIT_STRUCT" = false ]; then
    echo ""
    echo "🗂️  Default Notes Structuring Strategy (current: ${NOTES_STRUCTURE}):"
    echo "   [1] Per-Topic Files (notes/<tier>/<cluster>/<topic>.md)"
    echo "   [2] Per-Cluster Files (notes/<tier>/<cluster>.md)"
    echo "   [3] Per-Tier Files (notes/tier-<N>.md)"
    echo "   [4] Single Master File (notes/STUDY-NOTES.md)"
    printf "   Choose structuring [Enter keeps %s]: " "$NOTES_STRUCTURE"
    read_input input_struct
    case "$input_struct" in
      1) NOTES_STRUCTURE="per-topic" ;;
      2) NOTES_STRUCTURE="per-cluster" ;;
      3) NOTES_STRUCTURE="per-tier" ;;
      4) NOTES_STRUCTURE="single-file" ;;
      *) ;;
    esac
  fi
fi

mkdir -p "$GLOBAL_STUDIO_DIR" "$GLOBAL_STUDIO_DIR/projects" "$GLOBAL_BIN"

if [ -f "$GLOBAL_CONFIG" ] && command -v python3 >/dev/null 2>&1; then
  python3 - "$GLOBAL_CONFIG" "$THEME_STYLE" "$OUTPUT_FORMAT" "$AUTO_NOTES" "$NOTES_STRUCTURE" <<'PYEOF'
import json, sys
p, theme, fmt, notes_s, struct = sys.argv[1:6]
try:
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
except Exception:
    data = {}
data.update({
    "$schemaVersion": "5.0",
    "schemaVersion": "5.0",
    "artifactStyle": theme,
    "themeId": theme,
    "typographyPreset": data.get("typographyPreset", "technical-sans"),
    "deliveryChannel": data.get("deliveryChannel", "artifact-first-html"),
    "outputType": fmt,
    "autoGenerateNotes": notes_s == "true",
    "notesStructure": struct,
    "offlineMode": True,
})
with open(p, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
PYEOF
else
  cat <<EOF > "$GLOBAL_CONFIG"
{
  "\$schemaVersion": "5.0",
  "schemaVersion": "5.0",
  "artifactStyle": "${THEME_STYLE}",
  "themeId": "${THEME_STYLE}",
  "typographyPreset": "technical-sans",
  "deliveryChannel": "artifact-first-html",
  "outputType": "${OUTPUT_FORMAT}",
  "autoGenerateNotes": ${AUTO_NOTES},
  "notesStructure": "${NOTES_STRUCTURE}",
  "offlineMode": true
}
EOF
fi

if [ ! -f "$GLOBAL_PROJECTS" ]; then
  cat <<EOF > "$GLOBAL_PROJECTS"
{
  "\$schemaVersion": "5.0",
  "activeProjectId": null,
  "projects": []
}
EOF
fi

if [ ! -f "${GLOBAL_STUDIO_DIR}/USER-INSTRUCTIONS.md" ]; then
  cat <<'EOF' > "${GLOBAL_STUDIO_DIR}/USER-INSTRUCTIONS.md"
# User Global Custom Instructions

> Applies to ALL projects across this machine.
> Edit directly here or in the Localhost Workbench (`als dashboard`).

## Global

## Curriculum & Pacing

## Lesson Crafter

## Visuals & Formatting

## Verification & Sounding Board

## Study Notes
EOF
fi

echo ""
echo "💾 Global preferences saved to ${GLOBAL_CONFIG}"

if [ "$MANUAL_AGENT_SELECTION" = false ]; then
  echo "🔍 Auto-detecting AI coding agents on this system (${PLATFORM})..."
  if command -v agy >/dev/null 2>&1 || command -v gemini >/dev/null 2>&1 || [ -d "$HOME_DIR/.gemini" ] || [ -d "$HOME_DIR/.agents" ]; then
    INSTALL_ANTIGRAVITY=true
    echo "   Found Google Antigravity / Gemini CLI"
  fi
  if command -v claude >/dev/null 2>&1 || [ -d "$HOME_DIR/.claude" ] || [ -d "$XDG_CONFIG/claude" ]; then
    INSTALL_CLAUDE=true
    echo "   Found Anthropic Claude Code"
  fi
  if command -v cursor >/dev/null 2>&1 || [ -d "$HOME_DIR/.cursor" ] || [ -d "$HOME_DIR/Library/Application Support/Cursor" ] || [ -d "$XDG_CONFIG/Cursor" ] || [ -f ".cursorrules" ] || [ -d ".cursor" ]; then
    INSTALL_CURSOR=true
    echo "   Found Cursor IDE"
  fi
  if command -v codex >/dev/null 2>&1 || [ -d "$HOME_DIR/.codex" ] || [ -d "$XDG_CONFIG/codex" ]; then
    INSTALL_CODEX=true
    echo "   Found OpenAI Codex"
  fi
  if [ "$INSTALL_ANTIGRAVITY" = false ] && [ "$INSTALL_CLAUDE" = false ] && [ "$INSTALL_CURSOR" = false ] && [ "$INSTALL_CODEX" = false ]; then
    echo "   No agent profiles specifically detected; installing universal skill across all paths."
    INSTALL_ALL=true
  fi
fi

if [ "$INSTALL_ALL" = true ]; then
  INSTALL_ANTIGRAVITY=true
  INSTALL_CLAUDE=true
  INSTALL_CURSOR=true
  INSTALL_CODEX=true
fi

canon_dir() {
  (cd "$1" 2>/dev/null && pwd -P) || printf '%s\n' "$1"
}

resolve_script_dir() {
  _sp="$1"
  [ -n "$_sp" ] && [ -e "$_sp" ] || return 0
  if command -v readlink >/dev/null 2>&1; then
    while [ -L "$_sp" ]; do
      _link="$(readlink "$_sp" 2>/dev/null || break)"
      case "$_link" in
        /*) _sp="$_link" ;;
        *)  _sp="$(dirname "$_sp")/$_link" ;;
      esac
    done
  fi
  canon_dir "$(dirname "$_sp")"
}

SCRIPT_DIR="$(resolve_script_dir "${0:-}")"
TEMP_DIR=""

cleanup() {
  if [ -n "$TEMP_DIR" ] && [ -d "$TEMP_DIR" ]; then
    rm -rf "$TEMP_DIR"
  fi
}
trap cleanup EXIT INT TERM

# GitHub names the archive's top folder after the repo, which changes on renames.
find_archive_root() {
  for d in "$1"/*/; do
    if [ -f "${d}skills/$SKILL_NAME/SKILL.md" ]; then
      printf '%s' "${d%/}"
      return 0
    fi
  done
  return 1
}

SOURCE_ROOT=""
SOURCE_SKILLS_DIR=""
SOURCE_AGENTS_DIR=""

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/skills/$SKILL_NAME/SKILL.md" ]; then
  echo "📂 Using local skill source from ${SCRIPT_DIR}..."
  SOURCE_ROOT="$SCRIPT_DIR"
  SOURCE_SKILLS_DIR="$SCRIPT_DIR/skills"
  [ -d "$SCRIPT_DIR/agents" ] && SOURCE_AGENTS_DIR="$SCRIPT_DIR/agents"
else
  TEMP_DIR="$(mktemp -d 2>/dev/null || mktemp -d -t 'als_install.XXXXXX' 2>/dev/null || echo "/tmp/als_install_$$")"
  mkdir -p "$TEMP_DIR"
  if command -v git >/dev/null 2>&1; then
    echo "📥 Cloning Agentic Learning Studio from GitHub via git..."
    git clone --depth 1 --quiet "$REPO_URL" "$TEMP_DIR/repo"
    SOURCE_ROOT="$TEMP_DIR/repo"
  elif command -v curl >/dev/null 2>&1 && command -v tar >/dev/null 2>&1; then
    echo "📥 Fetching Agentic Learning Studio from GitHub via curl & tar..."
    mkdir -p "$TEMP_DIR/archive"
    curl -fsSL "$ARCHIVE_URL" | tar -xz -C "$TEMP_DIR/archive"
    SOURCE_ROOT="$(find_archive_root "$TEMP_DIR/archive")"
  elif command -v wget >/dev/null 2>&1 && command -v tar >/dev/null 2>&1; then
    echo "📥 Fetching Agentic Learning Studio from GitHub via wget & tar..."
    mkdir -p "$TEMP_DIR/archive"
    wget -qO- "$ARCHIVE_URL" | tar -xz -C "$TEMP_DIR/archive"
    SOURCE_ROOT="$(find_archive_root "$TEMP_DIR/archive")"
  else
    echo "❌ Error: git, curl, or wget with tar is required to install Agentic Learning Studio." >&2
    exit 1
  fi
  SOURCE_SKILLS_DIR="$SOURCE_ROOT/skills"
  [ -d "$SOURCE_ROOT/agents" ] && SOURCE_AGENTS_DIR="$SOURCE_ROOT/agents"
fi

if [ ! -f "$SOURCE_SKILLS_DIR/$SKILL_NAME/SKILL.md" ]; then
  echo "❌ Error: Skill package could not be verified (skills/als/SKILL.md missing)." >&2
  exit 1
fi

CANON_SOURCE_SKILL="$(canon_dir "$SOURCE_SKILLS_DIR/$SKILL_NAME")"

copy_clean_dir() {
  _src="$1"
  _dst="$2"
  rm -rf "$_dst"
  cp -R "$_src" "$_dst"
  find "$_dst" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "$_dst" -type f -name "*.py[co]" -delete 2>/dev/null || true
}

install_to_path() {
  target_parent="$1"
  agent_label="$2"
  echo "📦 Installing skills for ${agent_label}..."
  mkdir -p "$target_parent"
  CANON_TARGET_PARENT="$(canon_dir "$target_parent")"

  if [ "$CANON_SOURCE_SKILL" != "${CANON_TARGET_PARENT}/${SKILL_NAME}" ]; then
    copy_clean_dir "${SOURCE_SKILLS_DIR}/${SKILL_NAME}" "${target_parent}/${SKILL_NAME}"
    chmod -R u+rwX,go+rX "${target_parent}/${SKILL_NAME}" 2>/dev/null || true
    chmod +x "${target_parent}/${SKILL_NAME}/scripts/"*.sh "${target_parent}/${SKILL_NAME}/scripts/"*.py 2>/dev/null || true
  fi

  companion_count=0
  for cmd_dir in "${SOURCE_SKILLS_DIR}"/als-*; do
    if [ -d "$cmd_dir" ]; then
      cmd_name="$(basename "$cmd_dir")"
      if [ "$(canon_dir "$cmd_dir")" != "${CANON_TARGET_PARENT}/${cmd_name}" ]; then
        copy_clean_dir "$cmd_dir" "${target_parent}/${cmd_name}"
        chmod -R u+rwX,go+rX "${target_parent}/${cmd_name}" 2>/dev/null || true
      fi
      companion_count=$((companion_count + 1))
    fi
  done

  if [ -f "${target_parent}/${SKILL_NAME}/SKILL.md" ]; then
    echo "   ✅ Verified als + ${companion_count} agentic chat commands at ${target_parent}"
  else
    echo "   ⚠️ Warning: Could not verify ${target_parent}/${SKILL_NAME}/SKILL.md" >&2
  fi
}

install_agents_to_path() {
  target_agent_parent="$1"
  agent_label="$2"
  if [ -n "$SOURCE_AGENTS_DIR" ] && [ -d "$SOURCE_AGENTS_DIR" ]; then
    echo "🤖 Installing specialized subagents for ${agent_label}..."
    mkdir -p "$target_agent_parent"
    CANON_AGENT_PARENT="$(canon_dir "$target_agent_parent")"
    for agent_item in "${SOURCE_AGENTS_DIR}"/als-*; do
      [ -e "$agent_item" ] || continue
      item_name="$(basename "$agent_item")"
      dest_item="${target_agent_parent}/${item_name}"
      if [ -d "$agent_item" ]; then
        [ "$(canon_dir "$agent_item")" = "${CANON_AGENT_PARENT}/${item_name}" ] && continue
        copy_clean_dir "$agent_item" "$dest_item"
      else
        cp "$agent_item" "$dest_item"
      fi
    done
    chmod -R u+rwX,go+rX "$target_agent_parent" 2>/dev/null || true
    echo "   ✅ Verified specialized subagents at ${target_agent_parent}"
  fi
}

echo ""
INSTALLED_COUNT=0

if [ "$INSTALL_ANTIGRAVITY" = true ]; then
  install_to_path "$HOME_DIR/.gemini/antigravity/skills" "Google Antigravity (~/.gemini/antigravity/skills)"
  install_agents_to_path "$HOME_DIR/.gemini/antigravity/agents" "Google Antigravity Agents"
  INSTALLED_COUNT=$((INSTALLED_COUNT + 1))

  if [ -d "$HOME_DIR/.gemini/config" ] || [ "$INSTALL_ALL" = true ]; then
    install_to_path "$HOME_DIR/.gemini/config/skills" "Antigravity Global Config"
    install_agents_to_path "$HOME_DIR/.gemini/config/agents" "Antigravity Global Agents"
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  fi

  install_to_path "$HOME_DIR/.agents/skills" "Agent Skills Open Standard (~/.agents/skills)"
  install_agents_to_path "$HOME_DIR/.agents/agents" "Agent Open Standard Agents"
  INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
fi

if [ "$INSTALL_CLAUDE" = true ]; then
  install_to_path "$HOME_DIR/.claude/skills" "Claude Code (~/.claude/skills)"
  install_agents_to_path "$HOME_DIR/.claude/agents" "Claude Code Agents"
  INSTALLED_COUNT=$((INSTALLED_COUNT + 1))

  mkdir -p "$HOME_DIR/.claude/commands"
  for cmd_dir in "${SOURCE_SKILLS_DIR}"/als-*; do
    if [ -d "$cmd_dir" ] && [ -f "$cmd_dir/SKILL.md" ]; then
      cmd_name="$(basename "$cmd_dir")"
      cp "$cmd_dir/SKILL.md" "$HOME_DIR/.claude/commands/${cmd_name}.md" 2>/dev/null || true
    fi
  done

  if [ "$PLATFORM" = "linux" ] && [ -d "$XDG_CONFIG/claude" ]; then
    install_to_path "$XDG_CONFIG/claude/skills" "Claude Code XDG"
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  fi
fi

if [ "$INSTALL_CURSOR" = true ]; then
  install_to_path "$HOME_DIR/.cursor/skills" "Cursor IDE Global (~/.cursor/skills)"
  install_agents_to_path "$HOME_DIR/.cursor/agents" "Cursor IDE Agents"
  INSTALLED_COUNT=$((INSTALLED_COUNT + 1))

  if [ "$PLATFORM" = "macos" ] && [ -d "$HOME_DIR/Library/Application Support/Cursor" ]; then
    install_to_path "$HOME_DIR/Library/Application Support/Cursor/User/skills" "Cursor User Library"
    install_agents_to_path "$HOME_DIR/Library/Application Support/Cursor/User/agents" "Cursor User Library Agents"
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  fi
  if [ "$PLATFORM" = "linux" ] && [ -d "$XDG_CONFIG/Cursor" ]; then
    install_to_path "$XDG_CONFIG/Cursor/User/skills" "Cursor User XDG"
    install_agents_to_path "$XDG_CONFIG/Cursor/User/agents" "Cursor User XDG Agents"
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  fi
  if [ -n "${APPDATA:-}" ] && [ -d "$APPDATA/Cursor" ]; then
    install_to_path "$APPDATA/Cursor/User/skills" "Cursor Windows AppData"
    install_agents_to_path "$APPDATA/Cursor/User/agents" "Cursor Windows AppData Agents"
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  fi
fi

if [ "$INSTALL_CODEX" = true ]; then
  install_to_path "$HOME_DIR/.codex/skills" "OpenAI Codex (~/.codex/skills)"
  install_agents_to_path "$HOME_DIR/.codex/agents" "OpenAI Codex Agents"
  INSTALLED_COUNT=$((INSTALLED_COUNT + 1))

  mkdir -p "$HOME_DIR/.codex/prompts"
  for cmd_dir in "${SOURCE_SKILLS_DIR}"/als-*; do
    if [ -d "$cmd_dir" ] && [ -f "$cmd_dir/SKILL.md" ]; then
      cmd_name="$(basename "$cmd_dir")"
      cp "$cmd_dir/SKILL.md" "$HOME_DIR/.codex/prompts/${cmd_name}.md" 2>/dev/null || true
    fi
  done

  if [ "$PLATFORM" = "linux" ] && [ -d "$XDG_CONFIG/codex" ]; then
    install_to_path "$XDG_CONFIG/codex/skills" "OpenAI Codex XDG"
    install_agents_to_path "$XDG_CONFIG/codex/agents" "OpenAI Codex XDG Agents"
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  fi
fi

install_to_path "$GLOBAL_STUDIO_DIR/skills" "Central Studio Runtime (${GLOBAL_STUDIO_DIR}/skills)"
install_agents_to_path "$GLOBAL_STUDIO_DIR/agents" "Central Studio Runtime Agents (${GLOBAL_STUDIO_DIR}/agents)"

# Install mechanical `als` CLI binaries (never dev-only test launchers)
mkdir -p "${GLOBAL_BIN}"
if [ -n "$SOURCE_ROOT" ] && [ -f "$SOURCE_ROOT/bin/als" ]; then
  cp "$SOURCE_ROOT/bin/als" "${GLOBAL_BIN}/als"
  [ -f "$SOURCE_ROOT/bin/als.cmd" ] && cp "$SOURCE_ROOT/bin/als.cmd" "${GLOBAL_BIN}/als.cmd"
  [ -f "$SOURCE_ROOT/bin/als.ps1" ] && cp "$SOURCE_ROOT/bin/als.ps1" "${GLOBAL_BIN}/als.ps1"
  [ -f "$SOURCE_ROOT/update.sh" ] && cp "$SOURCE_ROOT/update.sh" "${GLOBAL_STUDIO_DIR}/update.sh"
  [ -f "$SOURCE_ROOT/update.ps1" ] && cp "$SOURCE_ROOT/update.ps1" "${GLOBAL_STUDIO_DIR}/update.ps1"
  [ -f "$SOURCE_ROOT/plugin.json" ] && cp "$SOURCE_ROOT/plugin.json" "${GLOBAL_STUDIO_DIR}/plugin.json"
  [ -f "$SOURCE_ROOT/marketplace.json" ] && cp "$SOURCE_ROOT/marketplace.json" "${GLOBAL_STUDIO_DIR}/marketplace.json"
  rm -f "${GLOBAL_STUDIO_DIR}/.update-check.json" 2>/dev/null || true
fi

chmod +x "${GLOBAL_BIN}/als" 2>/dev/null || true
[ -f "${GLOBAL_STUDIO_DIR}/update.sh" ] && chmod +x "${GLOBAL_STUDIO_DIR}/update.sh" 2>/dev/null || true

configure_user_path() {
  target_bin="$1"
  [ -d "$target_bin" ] || return 0
  echo ""
  echo "🔍 Configuring PATH for 'als' command..."
  MODIFIED_PROFILES=""

  add_export_to_file() {
    profile_path="$1"
    [ -n "$profile_path" ] || return 0
    profile_dir="$(dirname "$profile_path")"
    [ -d "$profile_dir" ] || mkdir -p "$profile_dir" 2>/dev/null || return 0
    if [ -f "$profile_path" ] && grep -Fq "$target_bin" "$profile_path" 2>/dev/null; then
      return 0
    fi
    if [ -f "$profile_path" ]; then
      [ -n "$(tail -c 1 "$profile_path" 2>/dev/null)" ] && echo "" >> "$profile_path"
    fi
    printf '\n# Agentic Learning Studio CLI (als)\nexport PATH="%s:$PATH"\n' "$target_bin" >> "$profile_path"
    MODIFIED_PROFILES="$MODIFIED_PROFILES $profile_path"
  }

  add_to_fish() {
    fish_conf_dir="$HOME_DIR/.config/fish/conf.d"
    if [ -d "$HOME_DIR/.config/fish" ] || command -v fish >/dev/null 2>&1; then
      mkdir -p "$fish_conf_dir" 2>/dev/null || return 0
      fish_als_file="$fish_conf_dir/als.fish"
      if [ ! -f "$fish_als_file" ] || ! grep -Fq "$target_bin" "$fish_als_file" 2>/dev/null; then
        cat <<FISH_EOF > "$fish_als_file"
# Agentic Learning Studio CLI (als)
if test -d "$target_bin"
    if not contains "$target_bin" \$PATH
        set -gx PATH "$target_bin" \$PATH
    end
end
FISH_EOF
        MODIFIED_PROFILES="$MODIFIED_PROFILES $fish_als_file"
      fi
    fi
  }

  CURRENT_SHELL="$(basename "${SHELL:-}" 2>/dev/null || echo "")"
  if [ "$PLATFORM" = "macos" ] || [ "$CURRENT_SHELL" = "zsh" ] || [ -f "$HOME_DIR/.zshrc" ]; then
    add_export_to_file "$HOME_DIR/.zshrc"
  fi
  if [ -f "$HOME_DIR/.bashrc" ] || [ "$CURRENT_SHELL" = "bash" ] || [ "$PLATFORM" = "linux" ] || [ "$PLATFORM" = "windows" ]; then
    add_export_to_file "$HOME_DIR/.bashrc"
  fi
  if [ "$PLATFORM" = "macos" ] && { [ -f "$HOME_DIR/.bash_profile" ] || [ "$CURRENT_SHELL" = "bash" ]; }; then
    add_export_to_file "$HOME_DIR/.bash_profile"
  fi
  if [ "$PLATFORM" = "windows" ]; then
    add_export_to_file "$HOME_DIR/.bash_profile"
  fi
  if [ -f "$HOME_DIR/.profile" ] || [ "$PLATFORM" = "linux" ] || [ "$PLATFORM" = "bsd" ]; then
    add_export_to_file "$HOME_DIR/.profile"
  fi
  add_to_fish

  LOCAL_BIN="$HOME_DIR/.local/bin"
  if [ -d "$LOCAL_BIN" ] || [ -w "$HOME_DIR/.local" ]; then
    mkdir -p "$LOCAL_BIN" 2>/dev/null || true
    if [ -d "$LOCAL_BIN" ] && [ -w "$LOCAL_BIN" ] && { [ ! -e "$LOCAL_BIN/als" ] || [ -L "$LOCAL_BIN/als" ]; }; then
      ln -sf "$target_bin/als" "$LOCAL_BIN/als" 2>/dev/null && echo "   ✅ Created symlink at ${LOCAL_BIN}/als" || true
    fi
  fi
  if [ -d "/usr/local/bin" ] && [ -w "/usr/local/bin" ] && { [ ! -e "/usr/local/bin/als" ] || [ -L "/usr/local/bin/als" ]; }; then
    ln -sf "$target_bin/als" "/usr/local/bin/als" 2>/dev/null && echo "   ✅ Created symlink at /usr/local/bin/als" || true
  fi

  if [ -n "$MODIFIED_PROFILES" ]; then
    for prof in $MODIFIED_PROFILES; do
      echo "   ✅ Configured PATH in: $prof"
    done
  fi
  export PATH="$target_bin:$PATH"
}

configure_user_path "${GLOBAL_BIN}"

echo ""
echo "=========================================================="
echo "🎉 Agentic Learning Studio installed across ${INSTALLED_COUNT} agent location(s)!"
echo "=========================================================="
echo ""
echo "⚙️  Global Defaults:"
echo "   • Visual Theme:  ${THEME_STYLE}"
echo "   • Auto-Notes:    ${AUTO_NOTES} (${NOTES_STRUCTURE})"
echo "   • Machine Root:  ${GLOBAL_STUDIO_DIR}"
echo "   • CLI Binary:    ${GLOBAL_BIN}/als"
echo ""
echo "🚀 Get Started in Any Directory:"
echo "   • Mechanical setup:   als init --starter system-design && als dashboard"
echo "   • Agentic chat flow:  /als-onboard -> /als-teach -> /als-complete -> /als-review"
echo "=========================================================="
