# Agentic Learning Studio — Mock Testing & Validation Project (Maintainer QA)

Self-contained mock project for maintainer validation of `.learning-studio/` state,
legacy `curriculum.clusters[]` compatibility, highlights, notes, revisions, and lessons.

> For the **multi-project visual QA workbench** with live generated lessons across
> System Design, Rust Internals, ML Theory, and Product Strategy (plus spliced bridges,
> custom instructions, and light/dark themes), run:
>
> ```bash
> python3 scripts/launch-test-dashboard.py
> # or: ./launch-test-dashboard.sh
> ```

## Mock Data Included

- **Curriculum**: `interview-sprint` (System Design Pack, v5 metadata + `.learning-studio/`).
- **Progress & Decisions**: Verified completions, active topic cursor, highlights, study notes, `MASTERY-LOG.md`, `INSTRUCTIONS.md`, `pedagogy-profile.json`, `experience-telemetry.json`, and `revisions.json`.

## Launching Dummy Workbench

```bash
./launch-dummy-dashboard.sh
# or:
python3 bin/als dashboard --instance-dir dummy-project/.learning-studio
```

## Validating Instance Health

```bash
python3 skills/als/scripts/verify-instance.py dummy-project/.learning-studio
```
