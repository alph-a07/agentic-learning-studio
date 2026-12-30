#!/bin/sh
# Agentic Learning Studio — Universal Skill & Workspace Updater (v5.3.3)
# Updates skills, subagents, and the `als` CLI while preserving learner progress,
# lessons, custom instructions, and notes.

set -e
(set -o pipefail) 2>/dev/null && set -o pipefail || true

SKILL_NAME="als"
ARCHIVE_URL="${ALS_ARCHIVE_URL:-https://github.com/alph-a07/agentic-learning-studio/archive/refs/heads/main.tar.gz}"

echo "=========================================================="
echo "   Agentic Learning Studio — Universal Updater (v5.3.3)   "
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
GLOBAL_BIN="${GLOBAL_STUDIO_DIR}/bin"

INSTANCE_DIR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --instance-dir=*) INSTANCE_DIR="${1#*=}" ;;
    --instance-dir) shift; INSTANCE_DIR="$1" ;;
  esac
  shift
done

if [ -z "$INSTANCE_DIR" ]; then
  if [ -d ".learning-studio" ]; then
    INSTANCE_DIR=".learning-studio"
  elif [ -d ".system-design" ]; then
    INSTANCE_DIR=".system-design"
  fi
fi

TEMP_DIR=""
cleanup() {
  if [ -n "$TEMP_DIR" ] && [ -d "$TEMP_DIR" ]; then
    rm -rf "$TEMP_DIR"
  fi
}
trap cleanup EXIT INT TERM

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

SOURCE_ROOT=""
if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/install.sh" ] && [ -f "$SCRIPT_DIR/bin/als" ] && [ -f "$SCRIPT_DIR/skills/$SKILL_NAME/SKILL.md" ]; then
  SOURCE_ROOT="$SCRIPT_DIR"
else
  TEMP_DIR="$(mktemp -d 2>/dev/null || mktemp -d -t 'als-update')"
  echo "📥 Fetching latest release from GitHub..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$ARCHIVE_URL" -o "$TEMP_DIR/als.tar.gz"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$TEMP_DIR/als.tar.gz" "$ARCHIVE_URL"
  else
    echo "❌ Error: curl or wget is required to download updates." >&2
    exit 1
  fi
  tar -xzf "$TEMP_DIR/als.tar.gz" -C "$TEMP_DIR"
  for d in "$TEMP_DIR"/*/; do
    if [ -f "${d}skills/$SKILL_NAME/SKILL.md" ]; then
      SOURCE_ROOT="${d%/}"
      break
    fi
  done
fi

SOURCE_SKILLS_DIR="$SOURCE_ROOT/skills"
SOURCE_AGENTS_DIR="$SOURCE_ROOT/agents"
SOURCE_SKILL="$SOURCE_SKILLS_DIR/$SKILL_NAME"
if [ ! -f "$SOURCE_SKILL/SKILL.md" ]; then
  echo "❌ Error: Update payload missing skills/als/SKILL.md." >&2
  exit 1
fi

CANON_SOURCE_SKILL="$(canon_dir "$SOURCE_SKILL")"

copy_clean_dir() {
  _src="$1"
  _dst="$2"
  rm -rf "$_dst"
  cp -R "$_src" "$_dst"
  find "$_dst" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "$_dst" -type f -name "*.py[co]" -delete 2>/dev/null || true
}

echo "📦 Updating agent skills..."
UPDATED_COUNT=0
while IFS= read -r target_parent; do
  [ -n "$target_parent" ] || continue
  if [ -d "$target_parent" ]; then
    target_dir="${target_parent}/${SKILL_NAME}"
    CANON_TARGET_PARENT="$(canon_dir "$target_parent")"
    if [ "$CANON_SOURCE_SKILL" != "${CANON_TARGET_PARENT}/${SKILL_NAME}" ]; then
      copy_clean_dir "$SOURCE_SKILL" "$target_dir"
      chmod -R u+rwX,go+rX "$target_dir" 2>/dev/null || true
      chmod +x "$target_dir/scripts/"*.sh "$target_dir/scripts/"*.py 2>/dev/null || true
    fi

    companion_count=0
    for cmd_dir in "$SOURCE_SKILLS_DIR"/als-*; do
      if [ -d "$cmd_dir" ]; then
        cmd_name="$(basename "$cmd_dir")"
        CANON_CMD_SRC="$(canon_dir "$cmd_dir")"
        if [ "$CANON_CMD_SRC" != "${CANON_TARGET_PARENT}/${cmd_name}" ]; then
          copy_clean_dir "$cmd_dir" "${target_parent}/${cmd_name}"
          chmod -R u+rwX,go+rX "${target_parent}/${cmd_name}" 2>/dev/null || true
        fi
        companion_count=$((companion_count + 1))
      fi
    done
    echo "   ✅ Updated at ${target_dir} (+ ${companion_count} agentic chat commands)"
    UPDATED_COUNT=$((UPDATED_COUNT + 1))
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

if [ -d "$SOURCE_AGENTS_DIR" ]; then
  echo "🤖 Updating specialized subagents..."
  while IFS= read -r target_agent_parent; do
    [ -n "$target_agent_parent" ] || continue
    if [ -d "$target_agent_parent" ]; then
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
      echo "   ✅ Updated subagents at ${target_agent_parent}"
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
fi

if [ -d "$HOME_DIR/.claude/commands" ]; then
  for cmd_dir in "$SOURCE_SKILLS_DIR"/als-*; do
    if [ -d "$cmd_dir" ] && [ -f "$cmd_dir/SKILL.md" ]; then
      cmd_name="$(basename "$cmd_dir")"
      cp "$cmd_dir/SKILL.md" "$HOME_DIR/.claude/commands/${cmd_name}.md" 2>/dev/null || true
    fi
  done
fi

if [ -d "$HOME_DIR/.codex/prompts" ]; then
  for cmd_dir in "$SOURCE_SKILLS_DIR"/als-*; do
    if [ -d "$cmd_dir" ] && [ -f "$cmd_dir/SKILL.md" ]; then
      cmd_name="$(basename "$cmd_dir")"
      cp "$cmd_dir/SKILL.md" "$HOME_DIR/.codex/prompts/${cmd_name}.md" 2>/dev/null || true
    fi
  done
fi

echo "⚡ Updating CLI binary in ${GLOBAL_BIN}..."
mkdir -p "$GLOBAL_BIN" "$GLOBAL_STUDIO_DIR"
for f in als als.cmd als.ps1; do
  [ -f "$SOURCE_ROOT/bin/$f" ] && cp "$SOURCE_ROOT/bin/$f" "$GLOBAL_BIN/$f" 2>/dev/null || true
done
chmod +x "$GLOBAL_BIN/als" 2>/dev/null || true

for f in plugin.json marketplace.json update.sh update.ps1; do
  if [ -f "$SOURCE_ROOT/$f" ] && [ "$(canon_dir "$SOURCE_ROOT")/$f" != "$(canon_dir "$GLOBAL_STUDIO_DIR")/$f" ]; then
    cp "$SOURCE_ROOT/$f" "$GLOBAL_STUDIO_DIR/$f" 2>/dev/null || true
  fi
done
chmod +x "$GLOBAL_STUDIO_DIR/update.sh" 2>/dev/null || true

rm -f "$GLOBAL_STUDIO_DIR/.update-check.json" 2>/dev/null || true
[ -n "$INSTANCE_DIR" ] && rm -f "${INSTANCE_DIR}/.update-check.json" 2>/dev/null || true

if [ -f "${SOURCE_SKILL}/resources/studio-core.css" ] && command -v python3 >/dev/null 2>&1; then
  ALS_SRC_RES="${SOURCE_SKILL}/resources" ALS_GLOBAL_DIR="$GLOBAL_STUDIO_DIR" ALS_INSTANCE_DIR="$INSTANCE_DIR" python3 - <<'PYEOF' || true
import json, os, shutil

res_dir = os.environ["ALS_SRC_RES"]
global_dir = os.environ.get("ALS_GLOBAL_DIR", "")
inst_override = os.environ.get("ALS_INSTANCE_DIR", "")
SHARED_ASSETS = ("studio-core.css", "highlight.min.js", "highlight.js.LICENSE", "studio-highlight.js")

targets = set()
if inst_override and os.path.isdir(inst_override):
    targets.add(os.path.abspath(inst_override))

def add_project_path(proj_path):
    if not proj_path or not os.path.isdir(proj_path):
        return
    for name in (".learning-studio", ".system-design"):
        cand = os.path.join(proj_path, name)
        if os.path.isdir(cand):
            targets.add(os.path.abspath(cand))

reg_file = os.path.join(global_dir, "projects.json") if global_dir else ""
if reg_file and os.path.isfile(reg_file):
    try:
        reg = json.load(open(reg_file, encoding="utf-8"))
        for p in reg.get("projects", []) or []:
            if isinstance(p, dict):
                add_project_path(p.get("projectPath", ""))
    except Exception:
        pass

projects_root = os.path.join(global_dir, "projects") if global_dir else ""
if projects_root and os.path.isdir(projects_root):
    for entry in os.listdir(projects_root):
        add_project_path(os.path.join(projects_root, entry))

synced = 0
refreshed_lessons = 0
src_css_text = ""
src_css_path = os.path.join(res_dir, "studio-core.css")
if os.path.isfile(src_css_path):
    with open(src_css_path, "r", encoding="utf-8") as cf:
        src_css_text = cf.read()

import re as _re
fallback_re = _re.compile(r'(<style\s+id="studio-core-css-fallback">)([\s\S]*?)(</style>)')

for inst in sorted(targets):
    try:
        assets_dir = os.path.join(inst, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        for asset_name in SHARED_ASSETS:
            src_asset = os.path.join(res_dir, asset_name)
            if os.path.isfile(src_asset):
                shutil.copy2(src_asset, os.path.join(assets_dir, asset_name))
        synced += 1
        # Refresh inline fallback CSS in already-delivered HTML lessons (preserves all content/JS/progress)
        lessons_dir = os.path.join(inst, "lessons")
        if src_css_text and os.path.isdir(lessons_dir):
            for fn in os.listdir(lessons_dir):
                if not fn.endswith(".html"):
                    continue
                hp = os.path.join(lessons_dir, fn)
                if not os.path.isfile(hp):
                    continue
                with open(hp, "r", encoding="utf-8") as hf:
                    content = hf.read()
                m = fallback_re.search(content)
                if m and m.group(2).strip() != src_css_text.strip():
                    updated = content[:m.start(2)] + "\n" + src_css_text + "\n  " + content[m.end(2):]
                    with open(hp, "w", encoding="utf-8") as hf:
                        hf.write(updated)
                    refreshed_lessons += 1
    except Exception:
        pass
if synced:
    extra = f" & refreshed inline CSS in {refreshed_lessons} delivered lesson(s)" if refreshed_lessons else ""
    print(f"🎨 Synced studio-core.css & highlight.js assets across {synced} learning project(s){extra}")
PYEOF
fi

if [ -n "$INSTANCE_DIR" ] && [ -d "$INSTANCE_DIR" ] && command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "🔧 Local project instance found at '${INSTANCE_DIR}/':"
  SETTINGS_FILE="${INSTANCE_DIR}/settings.json"
  TEMPLATE_SETTINGS="${SOURCE_SKILL}/resources/settings-template.json"
  MERGE_SCRIPT="${SOURCE_SKILL}/scripts/merge-settings.py"
  if [ -f "$SETTINGS_FILE" ] && [ -f "$TEMPLATE_SETTINGS" ] && [ -f "$MERGE_SCRIPT" ]; then
    python3 "$MERGE_SCRIPT" --current "$SETTINGS_FILE" --template "$TEMPLATE_SETTINGS" --output "$SETTINGS_FILE" || true
  fi
  VERIFY_SCRIPT="${SOURCE_SKILL}/scripts/verify-instance.py"
  if [ -f "$VERIFY_SCRIPT" ]; then
    python3 "$VERIFY_SCRIPT" "$INSTANCE_DIR" || true
  fi
fi

echo ""
echo "=========================================================="
echo "🎉 Agentic Learning Studio updated across ${UPDATED_COUNT} agent location(s)!"
echo "   🛡️  All learning progress and custom user settings were preserved."
echo "=========================================================="
