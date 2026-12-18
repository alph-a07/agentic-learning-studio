# Contributing to Agentic Learning Studio (`als`)

Thank you for your interest in contributing to **Agentic Learning Studio**! We welcome contributions that expand domain starter packs, refine offline interactive HTML widgets, improve cross-agent portability, or strengthen deterministic CLI & pedagogy verification.

---

## Guiding Invariants

1. **Pure Local State (Zero Cloud Lock-in)**:
   - Workspace state lives strictly in `.learning-studio/` (with legacy `.system-design/` read fallback).
   - Never introduce cloud database dependencies or CDN runtime scripts in compiled HTML lessons.
   - Learner notes belong 100% to the reader (`notes/`).
2. **Cursor, Curriculum & Telemetry as Living Context**:
   - `CURRICULUM.md` + `manifest.json` track verified mastery ticks and causal DAG order.
   - `CURSOR.md` tracks living focus, backward anchors, forward hooks, and running examples.
3. **Visual-First Interactive Pedagogy**:
   - Deliver lessons through offline interactive HTML widgets via `lesson_builder.py` and `render-lesson.py`.
   - Enforce Check #0 custom instructions, SVG bounds, DOM coherence, and breathability via `--audit-only`.
4. **Zero-Dependency Portability**:
   - All scripts under `skills/als/scripts/` use Python 3.10+ standard library only (no `pip install` requirements).

---

## Local Development and Verification

1. **Clone the repository**:
   ```bash
   git clone https://github.com/alph-a07/agentic-learning-studio.git
   cd agentic-learning-studio
   ```

2. **Run the verification test suites**:
   ```bash
   python3 tests/test_v5_full_product_journey.py
   python3 -m unittest discover -s tests -v
   ```

3. **Launch the maintainer-only multi-project QA dashboard**:
   ```bash
   ./launch-test-dashboard.sh --rebuild
   ```

4. **Verify workspace health**:
   ```bash
   python3 bin/als status <workspace> --verify
   ```
