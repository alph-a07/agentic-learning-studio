#!/usr/bin/env bash
# MAINTAINER-ONLY MECHANICAL QA LAUNCHER — EXCLUDED FROM RELEASE.
# Spins up an isolated local dashboard under .dev-sandbox/visual-qa/
# seeded with real compiled curricula, directives, interactive lessons,
# mastery logs, notes, and highlights across 4 domains and light/dark themes.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/scripts/launch-test-dashboard.py" "$@"
