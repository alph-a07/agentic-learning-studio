# Design System

<!-- impeccable:design-schema 1 -->

## World

Systems Engineering Workbench & Living Architectural Console.
A high-density, first-principles technical product aesthetic engineered for systems architects and software engineers. Clean wire hairlines, deep void surfaces, and active diode telemetry replace generic AI-generated card layouts and glowing halos.

## Typography

- **Display & Body:** `Archivo` (Google Fonts, weights 400, 500, 600, 700). High-impact grotesk with geometric clarity and structural authority. Avoids the overused default sans roster.
- **Code, Coordinates & Telemetry:** `Red Hat Mono` (Google Fonts, weights 400, 500, 600). High-legibility fixed-width face designed specifically for system metrics and terminal logs.

## Palette

- `--bg-void`: `#090a0f` (Deep obsidian background)
- `--bg-surface`: `#11131c` (Primary container background)
- `--bg-raised`: `#171a26` (Secondary panels and elevated headers)
- `--bg-hover`: `#1f2333` (Hover interaction states)
- `--bg-active`: `#262b3d` (Active tab background)

- `--border-wire`: `rgba(255, 255, 255, 0.08)` (Hairline structural borders)
- `--border-subtle`: `rgba(255, 255, 255, 0.14)` (Component perimeter highlights)
- `--border-focus`: `#10b981` (Accessible focus-visible rings with 3px offset)

- `--text-primary`: `#f3f4f8` (Contrast > 16:1 on void, strict WCAG AA compliant)
- `--text-secondary`: `#a4abb8` (Contrast 7.1:1 on void)
- `--text-muted`: `#8c94a4` (Contrast 5.2:1 on void)

- `--accent-diode`: `#10b981` (High-contrast active indicator; contrast 7.8:1)
- `--accent-diode-surface`: `rgba(16, 185, 129, 0.1)` (Subtle active pill backing)
- `--accent-amber`: `#f59e0b` (Alert and warning indicators)

## Surfaces & Components

- **Themed Browser Surfaces:**
  - `::selection`: `rgba(16, 185, 129, 0.28)` with `#ffffff` text.
  - Scrollbars: 8px slim obsidian track with `#171a26` rounded thumb.
  - Focus: Offset rings (`outline-offset: 3px`) preventing clipping.
- **Elevation:** Declared strictly once via surface shade and crisp hairline wire borders. Zero-offset glowing shadows (`dark-glow`) and ghost cards (simultaneous border + large shadow) are forbidden.
- **Scaffolding:** Strict refusal of kickers/eyebrows, non-sequential numbered prefixes, and gradient text masks. Headings stand on their own typographic weight.

## Artifact Visual Styles (7 Studio Themes)

Lesson artifacts support 7 user-configurable aesthetic palettes via `settings.json` (`.learning-studio/` v5.0 or legacy `.system-design/`), rendered offline from the inlined `studio-core.css`:

1. **`slate-clean` (Modern Slate / Dark Tech):**
   - Background: `#0f172a` | Card: `#1e293b` | Border: `#334155` | Text: `#f8fafc` | Accent: `#3b82f6` (Blue 500)
   - Aesthetic: Modern developer IDE & cloud telemetry console. Default experience.

2. **`editorial-paper` (Clean Editorial / Warm Light):**
   - Background: `#fbfbfa` | Card: `#ffffff` | Border: `#e4e4e7` | Text: `#18181b` | Accent: `#2563eb` (Indigo Ink)
   - Aesthetic: Bookish, high-readability off-white paper canvas with sharp editorial contrast.

3. **`midnight-neon` (Cyber Obsidian / High Contrast):**
   - Background: `#05070c` | Card: `#0d1117` | Border: `#21262d` | Text: `#f1f5f9` | Accent: `#06b6d4` (Cyan Neon)
   - Aesthetic: Pure pitch-black obsidian with electric cyan and mint neon highlights.

4. **`nordic-frost` (Nordic Frost / Polar Calm):**
   - Background: `#2e3440` | Card: `#3b4252` | Border: `#4c566a` | Text: `#eceff4` | Accent: `#88c0d0` (Frost Teal)
   - Aesthetic: Subdued arctic cool night palette with frosty teal and snow-storm text. Zero eye strain.

5. **`warm-amber` (Warm Amber / Espresso Glow):**
   - Background: `#1c1917` | Card: `#292524` | Border: `#44403c` | Text: `#fafaf9` | Accent: `#f59e0b` (Amber Gold)
   - Aesthetic: Rich espresso and sepia tones with warm amber/copper embers for nighttime study.

6. **`solarized-ink` (Warm Daylight):**
   - Background: `#fdf6e3` | Card: `#eee8d5` | Border: `#ded5ba` | Text: `#073642` | Accent: `#268bd2` (Solarized Blue)
   - Aesthetic: Warm daylight sepia-ivory canvas for zero-glare daytime study.

7. **`forest-zen` (Botanical Calm):**
   - Background: `#111c18` | Card: `#1b2b23` | Border: `#2d4436` | Text: `#e6f2ea` | Accent: `#7fb685` (Sage)
   - Aesthetic: Deep botanical slate with sage accents for calm multi-hour reading.

Typography presets (`typographyPreset`): `technical-sans` (default grotesk + mono), `editorial-serif` (warm serif prose), `focus-readable` (60ch measure, 1.95 line-height).
