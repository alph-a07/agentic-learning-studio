#!/bin/sh
# Agentic Learning Studio — Learning Instance Initializer (v5.3.1)
# Scaffolds an isolated .learning-studio/ workspace with starter-pack curricula,
# curated Systems tracks, BYO markdown syllabi, or an empty studio skeleton,
# and registers it in ~/.learning-studio/projects.json.
#
# POSIX sh compliant for macOS, Linux, BSD, and Windows (Git Bash/WSL).
set -e
(set -o pipefail) 2>/dev/null && set -o pipefail || true

HOME_DIR="${HOME:-}"
if [ -z "$HOME_DIR" ] && [ -n "${USERPROFILE:-}" ]; then
  HOME_DIR="$USERPROFILE"
fi
GLOBAL_STUDIO_DIR="${ALS_GLOBAL_DIR:-$HOME_DIR/.learning-studio}"
GLOBAL_CONFIG="${GLOBAL_STUDIO_DIR}/config.json"

SCRIPT_PATH="${0:-}"
SCRIPT_DIR=""
if [ -n "$SCRIPT_PATH" ] && [ -f "$SCRIPT_PATH" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${SCRIPT_PATH}")" 2>/dev/null && pwd || echo "")"
fi
RESOURCES_DIR="${SCRIPT_DIR}/../resources"

echo "=========================================================="
echo "  Agentic Learning Studio — Workspace Initializer (v5.0)  "
echo "=========================================================="

PROJECT_NAME="Learning Studio"
PROJECT_ID="learning-studio"
TARGET_DIR=""
NOTES_DIR=""
NOTES_STRUCTURE="per-topic"
CHOSEN_TRACK=""
STARTER_PACK=""
BYO_FILE=""
THEME_STYLE="slate-clean"
OUTPUT_FORMAT="html"
AUTO_NOTES="true"
INTERACTIVE=true

if [ -f "$GLOBAL_CONFIG" ] && command -v python3 >/dev/null 2>&1; then
  THEME_STYLE="$(python3 -c "import json, sys; d=json.load(open(sys.argv[1])); print(d.get('themeId') or d.get('artifactStyle') or 'slate-clean')" "$GLOBAL_CONFIG" 2>/dev/null || echo "slate-clean")"
  OUTPUT_FORMAT="$(python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get('outputType', 'html'))" "$GLOBAL_CONFIG" 2>/dev/null || echo "html")"
  NOTES_STRUCTURE="$(python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get('notesStructure', 'per-topic'))" "$GLOBAL_CONFIG" 2>/dev/null || echo "per-topic")"
  AUTO_NOTES="$(python3 -c "import json, sys; print(str(json.load(open(sys.argv[1])).get('autoGenerateNotes', True)).lower())" "$GLOBAL_CONFIG" 2>/dev/null || echo "true")"
fi

while [ $# -gt 0 ]; do
  case "$1" in
    --name=*) PROJECT_NAME="${1#*=}" ;;
    --name) shift; PROJECT_NAME="$1" ;;
    --id=*) PROJECT_ID="${1#*=}"; EXPLICIT_ID=true ;;
    --id) shift; PROJECT_ID="$1"; EXPLICIT_ID=true ;;
    --path=*) TARGET_DIR="${1#*=}" ;;
    --path) shift; TARGET_DIR="$1" ;;
    --starter=*) STARTER_PACK="${1#*=}" ;;
    --starter) shift; STARTER_PACK="$1" ;;
    --track=*) CHOSEN_TRACK="${1#*=}" ;;
    --track) shift; CHOSEN_TRACK="$1" ;;
    --byo=*) BYO_FILE="${1#*=}" ;;
    --byo) shift; BYO_FILE="$1" ;;
    --notes-dir=*) NOTES_DIR="${1#*=}" ;;
    --notes-dir) shift; NOTES_DIR="$1" ;;
    --notes-structure=*) NOTES_STRUCTURE="${1#*=}" ;;
    --notes-structure) shift; NOTES_STRUCTURE="$1" ;;
    --theme=*) THEME_STYLE="${1#*=}" ;;
    --theme) shift; THEME_STYLE="$1" ;;
    --notes=*) AUTO_NOTES="${1#*=}" ;;
    --notes) shift; AUTO_NOTES="$1" ;;
    --defaults|--non-interactive|-y) INTERACTIVE=false ;;
    --help|-h)
      echo "Usage: init-learning-instance.sh [OPTIONS]"
      echo ""
      echo "Options:"
      echo "  --name <str>             Project display name"
      echo "  --id <str>               Project unique identifier (slug)"
      echo "  --path <dir>             Target directory"
      echo "  --starter <pack>         Starter pack slug (e.g. system-design, low-level-design, operating-systems, dsa)"
      echo "  --track <track>          Curated System Design track (full-mastery, interview-sprint, distributed-systems, staff-architect, mobile-offline)"
      echo "  --byo <file.md>          Bring-Your-Own markdown curriculum file"
      echo "  --notes-dir <dir>        Custom notes directory"
      echo "  --notes-structure <str>  per-topic | per-cluster | per-tier | single-file"
      echo "  --theme <id>             slate-clean, editorial-paper, midnight-neon, nordic-frost, warm-amber, solarized-ink, forest-zen"
      echo "  --notes <bool>           true | false"
      echo "  --defaults, -y           Non-interactive, use defaults"
      exit 0
      ;;
    *)
      if [ -z "$TARGET_DIR" ] && [ -n "$1" ]; then
        PROJECT_NAME="$1"
      fi
      ;;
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

if [ -n "${CI:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ] || [ -n "${CONTINUOUS_INTEGRATION:-}" ] || [ "$INTERACTIVE" = false ]; then
  INTERACTIVE=false
elif [ -t 0 ]; then
  TTY_IN="-"
elif [ -t 1 ] && (exec < /dev/tty) 2>/dev/null; then
  TTY_IN="/dev/tty"
else
  INTERACTIVE=false
fi

if [ "${EXPLICIT_ID:-false}" != true ]; then
  PROJECT_ID="$(echo "$PROJECT_NAME" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-//;s/-$//')"
fi
[ -z "$PROJECT_ID" ] && PROJECT_ID="learning-studio"

if [ -z "$TARGET_DIR" ]; then
  if [ "$(pwd)" = "$HOME_DIR" ]; then
    TARGET_DIR="${GLOBAL_STUDIO_DIR}/projects/${PROJECT_ID}"
  else
    TARGET_DIR="$(pwd)"
  fi
fi

if [ -z "$NOTES_DIR" ]; then
  RESOLVED_NOTES_DIR="${TARGET_DIR}/notes"
else
  RESOLVED_NOTES_DIR="$NOTES_DIR"
fi

INSTANCE_DIR="${TARGET_DIR}/.learning-studio"
LESSONS_DIR="${INSTANCE_DIR}/lessons"
mkdir -p "${LESSONS_DIR}" "${INSTANCE_DIR}/highlights" "${RESOLVED_NOTES_DIR}"

if [ "$STARTER_PACK" = "algorithms-intuition" ]; then
  STARTER_PACK="dsa"
fi

case "$STARTER_PACK" in
  system-design-fundamentals|low-level-design|high-level-design|mobile-system-design)
    CHOSEN_TRACK="$STARTER_PACK"
    STARTER_PACK=""
    ;;
esac

if [ "$STARTER_PACK" = "system-design" ] && [ -f "${SCRIPT_DIR}/configure-curriculum.py" ]; then
  echo "🎯 Configuring flagship System Design track (full-mastery)..."
  python3 "${SCRIPT_DIR}/configure-curriculum.py" \
    --track "full-mastery" \
    --output-dir "$INSTANCE_DIR" \
    --title "$PROJECT_NAME"
  EFFECTIVE_TRACK="full-mastery"
elif [ -n "$STARTER_PACK" ] && [ -f "${RESOURCES_DIR}/starter-packs/${STARTER_PACK}.json" ]; then
  echo "🚀 Compiling starter pack '${STARTER_PACK}' into ${TARGET_DIR}..."
  python3 "${SCRIPT_DIR}/compile_curriculum.py" \
    --generated "${RESOURCES_DIR}/starter-packs/${STARTER_PACK}.json" \
    --workspace "${TARGET_DIR}"
  EFFECTIVE_TRACK="$STARTER_PACK"
elif [ -n "$BYO_FILE" ] && [ -f "$BYO_FILE" ]; then
  echo "📥 Importing custom syllabus from ${BYO_FILE}..."
  python3 "${SCRIPT_DIR}/import-curriculum.py" \
    --input "$BYO_FILE" \
    --instance-dir "$INSTANCE_DIR" \
    --title "$PROJECT_NAME" \
    --auto-fix
  EFFECTIVE_TRACK="byo"
elif [ -n "$CHOSEN_TRACK" ] && [ -f "${SCRIPT_DIR}/configure-curriculum.py" ]; then
  echo "🎯 Configuring System Design track '${CHOSEN_TRACK}'..."
  python3 "${SCRIPT_DIR}/configure-curriculum.py" \
    --track "$CHOSEN_TRACK" \
    --output-dir "$INSTANCE_DIR" \
    --title "$PROJECT_NAME"
  EFFECTIVE_TRACK="$CHOSEN_TRACK"
elif [ -f "${SCRIPT_DIR}/configure-curriculum.py" ]; then
  CHOSEN_TRACK="full-mastery"
  echo "🎯 Configuring flagship track '${CHOSEN_TRACK}'..."
  python3 "${SCRIPT_DIR}/configure-curriculum.py" \
    --track "$CHOSEN_TRACK" \
    --output-dir "$INSTANCE_DIR" \
    --title "$PROJECT_NAME"
  EFFECTIVE_TRACK="$CHOSEN_TRACK"
else
  EFFECTIVE_TRACK="byoc"
fi

if [ ! -f "${INSTANCE_DIR}/CURSOR.md" ] && [ -f "${RESOURCES_DIR}/CURSOR-template.md" ]; then
  cp "${RESOURCES_DIR}/CURSOR-template.md" "${INSTANCE_DIR}/CURSOR.md"
fi

if [ ! -f "${INSTANCE_DIR}/INSTRUCTIONS.md" ]; then
  if [ -f "${RESOURCES_DIR}/INSTRUCTIONS-template.md" ]; then
    cp "${RESOURCES_DIR}/INSTRUCTIONS-template.md" "${INSTANCE_DIR}/INSTRUCTIONS.md"
  else
    printf "# Studio Custom Instructions\n\n## Global\n" > "${INSTANCE_DIR}/INSTRUCTIONS.md"
  fi
fi

if [ ! -f "${INSTANCE_DIR}/MASTERY-LOG.md" ]; then
  cat <<EOF > "${INSTANCE_DIR}/MASTERY-LOG.md"
# Mastery Log

*Project: ${PROJECT_NAME}*

> Verified mastery records appended on \`/als-complete\`.

---
EOF
fi

if [ ! -f "${INSTANCE_DIR}/pedagogy-profile.json" ]; then
  cat <<EOF > "${INSTANCE_DIR}/pedagogy-profile.json"
{
  "schemaVersion": "5.0",
  "computedBy": "als-pedagogy-analyzer",
  "lastCalibratedAt": "",
  "calibrationRationale": "Default studio baseline awaiting onboarding calibration.",
  "defaults": {
    "pedagogicalArchetype": "first-principles-mechanistic",
    "persona": "side-by-side-mentor",
    "explanationFlow": "adaptive-per-topic",
    "depthPhilosophy": "pretext-first-clarity",
    "analogyAnchorDomains": [],
    "jargonTooltipPolicy": "unpack-everything",
    "wordCountBand": [800, 1500],
    "maxParagraphWords": 120,
    "minVisualBlocks": 2,
    "defaultWidgetClass": "diagram-only",
    "widgetPolicy": "contextual-only",
    "deliveryChannel": "artifact-first-html",
    "recommendedThemeId": "${THEME_STYLE}",
    "typographyPreset": "technical-sans",
    "verificationMode": "practical-micro-task",
    "masteryLogFormat": "adr",
    "notesDensity": "compact-scannable"
  },
  "epistemicOverrides": {}
}
EOF
fi

if [ ! -f "${INSTANCE_DIR}/experience-telemetry.json" ]; then
  cat <<EOF > "${INSTANCE_DIR}/experience-telemetry.json"
{
  "schemaVersion": "5.0",
  "completedCount": 0,
  "firstTryClosureStreak": 0,
  "averageActualMinutesPerTopic": 0,
  "highlightNodeDistribution": {},
  "events": [],
  "pendingDriftFlags": []
}
EOF
fi

if [ ! -f "${INSTANCE_DIR}/revisions.json" ]; then
  cat <<EOF > "${INSTANCE_DIR}/revisions.json"
{
  "\$schemaVersion": "5.0",
  "revisions": []
}
EOF
fi

cat <<EOF > "${INSTANCE_DIR}/settings.json"
{
  "\$schemaVersion": "5.0",
  "schemaVersion": "5.0",
  "projectId": "${PROJECT_ID}",
  "projectName": "${PROJECT_NAME}",
  "track": "${EFFECTIVE_TRACK}",
  "domainPack": "${STARTER_PACK:-system-design}",
  "artifactStyle": "${THEME_STYLE}",
  "themeId": "${THEME_STYLE}",
  "typographyPreset": "technical-sans",
  "deliveryChannel": "artifact-first-html",
  "outputType": "${OUTPUT_FORMAT}",
  "autoGenerateNotes": ${AUTO_NOTES},
  "notesStructure": "${NOTES_STRUCTURE}",
  "offlineMode": true,
  "paths": {
    "instanceDir": ".learning-studio",
    "cursorDir": ".learning-studio",
    "lessonsDir": ".learning-studio/lessons",
    "notesDir": "${RESOLVED_NOTES_DIR}"
  }
}
EOF

if [ -f "${RESOURCES_DIR}/settings-template.json" ] && [ -f "${SCRIPT_DIR}/merge-settings.py" ]; then
  python3 "${SCRIPT_DIR}/merge-settings.py" \
    --current "${INSTANCE_DIR}/settings.json" \
    --template "${RESOURCES_DIR}/settings-template.json" \
    --output "${INSTANCE_DIR}/settings.json" >/dev/null 2>&1 || true
fi

if [ -f "${SCRIPT_DIR}/manage-projects.py" ]; then
  python3 "${SCRIPT_DIR}/manage-projects.py" register \
    --id "$PROJECT_ID" \
    --name "$PROJECT_NAME" \
    --path "$TARGET_DIR" \
    --track "$EFFECTIVE_TRACK" \
    --notes-dir "$RESOLVED_NOTES_DIR" \
    --notes-structure "$NOTES_STRUCTURE" \
    --set-active >/dev/null 2>&1 || true
fi

if [ -f "${SCRIPT_DIR}/git-checkpoint.py" ]; then
  python3 "${SCRIPT_DIR}/git-checkpoint.py" commit \
    --instance-dir "${INSTANCE_DIR}" \
    --type curriculum \
    --subject "initialize learning project '${PROJECT_NAME}' (${EFFECTIVE_TRACK})" >/dev/null 2>&1 || true
fi

echo ""
echo "============================================================================"
echo "  🎉 Workspace Initialized Successfully!"
echo "============================================================================"
echo "  • Project Name:   ${PROJECT_NAME} (${PROJECT_ID})"
echo "  • Workspace Path: ${TARGET_DIR}/.learning-studio"
echo "  • Track / Pack:   ${EFFECTIVE_TRACK}"
echo "  • Study Notes:    ${RESOLVED_NOTES_DIR} (${NOTES_STRUCTURE})"
echo "  • Theme:          ${THEME_STYLE}"
echo "----------------------------------------------------------------------------"
echo "  🔧 Mechanical CLI: als dashboard | als status | als projects | als export"
echo "  🧠 Agentic Chat:   /als-onboard | /als-teach | /als-complete | /als-review"
echo "============================================================================"
