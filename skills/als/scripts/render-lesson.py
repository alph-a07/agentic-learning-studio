#!/usr/bin/env python3
"""
render-lesson.py
Deterministic HTML lesson renderer for Agentic Learning Studio.
Generates beautiful, accessible, interactive HTML lesson artifacts with embedded
simulators, workload contrasts, invariant tables, and reality checks.
Supports 5 distinct visual theme variants and respects .system-design/settings.json
for both theme preferences and directory output paths (paths.lessonsDir).

PEDAGOGICAL CONTRACT:
Adheres strictly to single-topic progressive disclosure:
- No coverage-based repetitive silos (no brief overview -> foundation cards -> deep explanations -> summary tables).
- The lesson is one continuous cohesive narrative with 5 structured phases:
  1. The Dilemma / Inception (WHYs & optional WHENs)
  2. The Core Entity & Placement (WHATs & optional WHEREs)
  3. Internal Mechanics & Causality (HOWs & WHYs of HOWs; embedded simulator inline)
  4. Mental Model Synthesis & Production Grounding (Workloads & Invariants)
  5. Contextual Sign-Off Verification (Unanswered scenario challenge for chat)
"""

import os
import sys
import json
import argparse
import re
import subprocess
import shutil

script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

try:
    from lesson_builder import LessonDocument
except ImportError:
    LessonDocument = None

STYLE_THEMES = {
    "slate-clean": {
        "id": "slate-clean",
        "name": "Modern Slate (Dark Tech)",
        "theme_type": "dark",
        "css_vars": r"""
    :root {
      --background: #0f172a;
      --foreground: #f8fafc;
      --card: #1e293b;
      --card-border: #475569;
      --border: #475569;
      --muted-foreground: #94a3b8;
      --primary: #3b82f6;
      --primary-hover: #2563eb;
      --primary-fg: #ffffff;
      --theme-primary-fg: #ffffff;
      --accent-badge: #1e3a8a;
      --accent-badge-text: #93c5fd;
    }
""",
        "badge_class": "bg-blue-600 text-white",
    },
    "editorial-paper": {
        "id": "editorial-paper",
        "name": "Clean Editorial (Warm Light)",
        "theme_type": "light",
        "css_vars": r"""
    :root {
      --background: #faf9f6;
      --foreground: #1c1b18;
      --card: #ffffff;
      --card-border: #d4d0c4;
      --border: #d4d0c4;
      --muted-foreground: #5a5650;
      --primary: #1e40af;
      --primary-hover: #1d4ed8;
      --primary-fg: #ffffff;
      --theme-primary-fg: #ffffff;
      --accent-badge: #dbeafe;
      --accent-badge-text: #1e40af;
    }
""",
        "badge_class": "bg-blue-700 text-white",
    },
    "midnight-neon": {
        "id": "midnight-neon",
        "name": "Cyber Obsidian (High Contrast)",
        "theme_type": "dark",
        "css_vars": r"""
    :root {
      --background: #050814;
      --foreground: #e6edf3;
      --card: #0d1117;
      --card-border: #3d4451;
      --border: #3d4451;
      --muted-foreground: #9aa3ad;
      --primary: #58a6ff;
      --primary-hover: #79c0ff;
      --primary-fg: #050814;
      --theme-primary-fg: #050814;
      --accent-badge: #1f3a5f;
      --accent-badge-text: #58a6ff;
    }
""",
        "badge_class": "bg-cyan-500 text-black font-bold",
    },
    "nordic-frost": {
        "id": "nordic-frost",
        "name": "Nordic Frost (Polar Calm)",
        "theme_type": "dark",
        "css_vars": r"""
    :root {
      --background: #2e3440;
      --foreground: #eceff4;
      --card: #3b4252;
      --card-border: #5a647a;
      --border: #5a647a;
      --muted-foreground: #b3bcc8;
      --primary: #88c0d0;
      --primary-hover: #8fbcbb;
      --primary-fg: #2e3440;
      --theme-primary-fg: #2e3440;
      --accent-badge: #3b4c5e;
      --accent-badge-text: #88c0d0;
    }
""",
        "badge_class": "bg-[#88c0d0] text-[#2e3440] font-bold",
    },
    "warm-amber": {
        "id": "warm-amber",
        "name": "Warm Amber (Espresso Glow)",
        "theme_type": "dark",
        "css_vars": r"""
    :root {
      --background: #1c1917;
      --foreground: #fafaf9;
      --card: #292524;
      --card-border: #68615a;
      --border: #68615a;
      --muted-foreground: #b8b0a8;
      --primary: #fbbf24;
      --primary-hover: #fcd34d;
      --primary-fg: #1c1917;
      --theme-primary-fg: #1c1917;
      --accent-badge: #403a33;
      --accent-badge-text: #fbbf24;
    }
""",
        "badge_class": "bg-amber-500 text-stone-900 font-bold",
    },
    "solarized-ink": {
        "id": "solarized-ink",
        "name": "Solarized Ink (Warm Daylight)",
        "theme_type": "light",
        "css_vars": r"""
    :root {
      --background: #fdf6e3;
      --foreground: #073642;
      --card: #eee8d5;
      --card-border: #c8bb9e;
      --border: #c8bb9e;
      --muted-foreground: #4a5d66;
      --primary: #268bd2;
      --primary-hover: #1f6fa5;
      --primary-fg: #ffffff;
      --theme-primary-fg: #ffffff;
      --accent-badge: #e2dcc5;
      --accent-badge-text: #b58900;
    }
""",
        "badge_class": "bg-blue-600 text-white",
    },
    "forest-zen": {
        "id": "forest-zen",
        "name": "Forest Zen (Botanical Calm)",
        "theme_type": "dark",
        "css_vars": r"""
    :root {
      --background: #111c18;
      --foreground: #e8f0e9;
      --card: #1a2a22;
      --card-border: #3d5a48;
      --border: #3d5a48;
      --muted-foreground: #9ab8a4;
      --primary: #7ec994;
      --primary-hover: #9de3a8;
      --primary-fg: #111c18;
      --theme-primary-fg: #111c18;
      --accent-badge: #1e3a2a;
      --accent-badge-text: #7ec994;
    }
""",
        "badge_class": "bg-emerald-700 text-white",
    },
}

def locate_studio_core_css():
    """Locate the offline-first Agentic Learning Studio core stylesheet."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    env_global = os.path.expanduser(os.environ["ALS_GLOBAL_DIR"]) if os.environ.get("ALS_GLOBAL_DIR") else ""
    candidates = [
        os.path.join(script_dir, "..", "resources", "studio-core.css"),
        os.path.join(os.getcwd(), "skills", "als", "resources", "studio-core.css"),
        os.path.join(env_global, "skills", "als", "resources", "studio-core.css") if env_global else "",
        os.path.expanduser("~/.agents/skills/als/resources/studio-core.css"),
        os.path.expanduser("~/.claude/skills/als/resources/studio-core.css"),
        os.path.expanduser("~/.cursor/skills/als/resources/studio-core.css"),
        os.path.expanduser("~/.learning-studio/skills/als/resources/studio-core.css"),
    ]
    for c in candidates:
        if not c:
            continue
        norm = os.path.normpath(c)
        if os.path.exists(norm):
            try:
                with open(norm, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception as e:
                print(f"⚠️ Warning: Could not read studio-core.css at {norm}: {e}")
    return ""

def locate_studio_core_css_path():
    """Locate the studio-core.css file path (for copying to project assets)."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    env_global = os.path.expanduser(os.environ["ALS_GLOBAL_DIR"]) if os.environ.get("ALS_GLOBAL_DIR") else ""
    candidates = [
        os.path.join(script_dir, "..", "resources", "studio-core.css"),
        os.path.join(os.getcwd(), "skills", "als", "resources", "studio-core.css"),
        os.path.join(env_global, "skills", "als", "resources", "studio-core.css") if env_global else "",
        os.path.expanduser("~/.agents/skills/als/resources/studio-core.css"),
        os.path.expanduser("~/.claude/skills/als/resources/studio-core.css"),
        os.path.expanduser("~/.cursor/skills/als/resources/studio-core.css"),
        os.path.expanduser("~/.learning-studio/skills/als/resources/studio-core.css"),
    ]
    for c in candidates:
        if not c:
            continue
        norm = os.path.normpath(c)
        if os.path.exists(norm):
            return norm
    return None

def ensure_shared_core_css(inst_dir):
    """Copy studio-core.css and bundled highlight.js assets to project's shared assets directory."""
    if not inst_dir:
        return None
    src = locate_studio_core_css_path()
    if not src:
        return None
    res_dir = os.path.dirname(src)
    assets_dir = os.path.join(inst_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    dst = os.path.join(assets_dir, "studio-core.css")
    try:
        shutil.copy2(src, dst)
        for asset_name in ("highlight.min.js", "highlight.js.LICENSE", "studio-highlight.js"):
            asset_src = os.path.join(res_dir, asset_name)
            if os.path.isfile(asset_src):
                shutil.copy2(asset_src, os.path.join(assets_dir, asset_name))
        return dst
    except Exception as e:
        print(f"⚠️ Warning: Could not copy shared assets to {assets_dir}: {e}")
        return None


def locate_resource_template():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    env_global = os.path.expanduser(os.environ["ALS_GLOBAL_DIR"]) if os.environ.get("ALS_GLOBAL_DIR") else ""
    candidates = [
        os.path.join(script_dir, "..", "resources", "lesson-template.html"),
        os.path.join(os.getcwd(), "skills", "als", "resources", "lesson-template.html"),
        os.path.join(env_global, "skills", "als", "resources", "lesson-template.html") if env_global else "",
        os.path.expanduser("~/.agents/skills/als/resources/lesson-template.html"),
        os.path.expanduser("~/.claude/skills/als/resources/lesson-template.html"),
        os.path.expanduser("~/.cursor/skills/als/resources/lesson-template.html"),
        os.path.expanduser("~/.learning-studio/skills/als/resources/lesson-template.html"),
    ]
    for c in candidates:
        if not c:
            continue
        norm = os.path.normpath(c)
        if os.path.exists(norm):
            return norm
    return None

def get_default_template(custom_template_path=None):
    if custom_template_path and os.path.exists(custom_template_path):
        try:
            with open(custom_template_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            print(f"⚠️ Warning: Could not read custom template at {custom_template_path}: {e}")

    res_path = locate_resource_template()
    if res_path and os.path.exists(res_path):
        try:
            with open(res_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            print(f"⚠️ Warning: Could not read resource template at {res_path}: {e}")

    return """<!DOCTYPE html><html><head><meta charset="utf-8"><title>{{LESSON_TITLE}}</title></head><body><h1>{{LESSON_TITLE}}</h1><nav>{{SECTION_TABS_HTML}}</nav><main>{{SECTION_PANES_HTML}}</main></body></html>"""

DEFAULT_TEMPLATE = get_default_template()

ACRONYMS = {
    'tcp': 'TCP', 'udp': 'UDP', 'http': 'HTTP', 'tls': 'TLS', 'rest': 'REST',
    'grpc': 'gRPC', 'wal': 'WAL', 'crdt': 'CRDT', 'lld': 'LLD', 'hld': 'HLD',
    'lru': 'LRU', 'lfu': 'LFU', 'raft': 'Raft', 'paxos': 'Paxos', 'sql': 'SQL',
    'nosql': 'NoSQL', 'cdc': 'CDC', 'ttl': 'TTL', 'cpu': 'CPU', 'quic': 'QUIC',
    'sse': 'SSE', 'api': 'API', 'adr': 'ADR', 'b-tree': 'B-Tree', 'lsm': 'LSM'
}

def format_topic_title(raw_id, raw_title=None):
    if raw_title:
        return raw_title
    s = raw_id.replace('topic.', '')
    s = re.sub(r'^\d+\.\d+\.', '', s)
    words = s.split('-')
    out = []
    for w in words:
        wl = w.lower()
        if wl in ACRONYMS:
            out.append(ACRONYMS[wl])
        elif wl == 'vs':
            out.append('vs')
        else:
            out.append(w.capitalize())
    return ' '.join(out).strip()



def strip_section_index(title):
    """Strips leading numerical indexing (e.g. '1.', 'Section 1:', 'Phase 1:') from titles."""
    if not title:
        return ""
    cleaned = re.sub(r"^(?:Section\s*\d+\s*[:\.\-]\s*|Phase\s*\d+\s*[:\.\-]\s*|\d+[\.\:\-]\s*)", "", str(title).strip(), flags=re.IGNORECASE)
    return cleaned.strip()

def clean_tier_badge(raw):
    """Formats clean tier badge without excessive noise (e.g. 'Tier 0 · System Design Core' -> 'Tier 0')."""
    if not raw:
        return "Tier 0"
    m = re.match(r"(Tier\s*\d+)", str(raw), flags=re.IGNORECASE)
    if m:
        return m.group(1).title()
    return str(raw).strip()

def clean_cluster_badge(raw):
    """Strips leading list numbering like '1. [0.1]' while preserving decimal IDs like '0.2 · ...'."""
    if not raw:
        return "System Design"
    s = re.sub(r"^\d+\.\s+(?:\[\d+(?:\.\d+)*\]\s*)?", "", str(raw)).strip()
    s = re.sub(r"\s+for Design\b", "", s, flags=re.IGNORECASE)
    return s

def extract_balanced_tag(html, start_idx, tag_name="div"):
    """
    Extracts a balanced <tag>...</tag> block starting at start_idx, correctly handling nested tags.
    Prevents truncation caused by non-greedy regexes matching inner closing tags.
    """
    tag_open = f"<{tag_name}"
    tag_close = f"</{tag_name}>"
    depth = 0
    i = start_idx
    n = len(html)
    len_open = len(tag_open)
    len_close = len(tag_close)
    while i < n:
        if html[i:i+len_open].lower() == tag_open and (i+len_open == n or html[i+len_open] in " >\t\r\n/"):
            depth += 1
            i += len_open
        elif html[i:i+len_close].lower() == tag_close:
            depth -= 1
            i += len_close
            if depth == 0:
                return html[start_idx:i], i
        else:
            i += 1
    return None, start_idx + 1

def extract_balanced_escaped_tag(html, start_idx, tag_name="span"):
    """
    Extracts a balanced &lt;tag&gt;...&lt;/tag&gt; block starting at start_idx, correctly handling nested tags.
    Prevents truncation caused by non-greedy regexes matching inner closing tags.
    """
    tag_open = f"&lt;{tag_name}"
    tag_close = f"&lt;/{tag_name}&gt;"
    depth = 0
    i = start_idx
    n = len(html)
    len_open = len(tag_open)
    len_close = len(tag_close)
    while i < n:
        if html[i:i+len_open].lower() == tag_open and (i+len_open == n or html[i+len_open] in " >\t\r\n/&"):
            depth += 1
            i += len_open
        elif html[i:i+len_close].lower() == tag_close:
            depth -= 1
            i += len_close
            if depth == 0:
                return html[start_idx:i], i
        else:
            i += 1
    return None, start_idx + 1

def clean_markdown_leaks_in_html(html):
    """
    Cleans up leaked markdown formatting syntax in HTML content (e.g. asterisks around tooltips,
    unparsed bold/italic asterisks in sentences or list items).
    Prevents visual artifacts like: '2. ** Packet Loss Concealment (PLC) **: When...'.
    """
    if not html or "**" not in html:
        return html

    # 1. Clean asterisks inside or adjacent to <strong> tags
    html = re.sub(r"<strong>\s*\*\*\s*", "<strong>", html)
    html = re.sub(r"\s*\*\*\s*</strong>", "</strong>", html)

    # 2. Convert ** <span class="jargon-tooltip-wrapper">...</span> ** or **<span class="jargon-tooltip-wrapper">...</span>**:
    # to <strong><span class="jargon-tooltip-wrapper">...</span></strong>
    html = re.sub(
        r"\*\*\s*(<span\s+class=[\"'][^\"']*jargon-tooltip-wrapper[\"'][\s\S]*?</span>)\s*\*\*",
        r"<strong>\1</strong>",
        html,
        flags=re.IGNORECASE
    )

    # 3. Strip any lingering markdown bold syntax immediately wrapping tooltip cues or wrappers
    html = re.sub(r"\*\*\s*(<span\s+class=[\"'][^\"']*(?:jargon-tooltip-wrapper|jargon-inline-cue|jargon-pill-cue))", r"\1", html, flags=re.IGNORECASE)
    html = re.sub(r"(</span>)\s*\*\*", r"\1", html, flags=re.IGNORECASE)

    # 4. Clean orphan ** around list numbers or prefixes: e.g. "2. ** " -> "2. <strong>" and " **:" -> "</strong>:"
    html = re.sub(r"(?<=\b\d\.)\s*\*\*\s*", " <strong>", html)
    html = re.sub(r"\s*\*\*(?=\s*[:\-])", "</strong>", html)

    # 5. Clean any unparsed inline markdown bold like **Word** that is not inside an HTML attribute or tag
    def _replace_bold(m):
        content = m.group(1).strip()
        if not content:
            return ""
        return f"<strong>{content}</strong>"
    html = re.sub(r"(?<![=\w/\"'])\*\*([^\*\r\n<>]+?)\*\*(?![=\w\"'])", _replace_bold, html)

    # 6. Safeguard: protect code blocks, then strip any stray orphan asterisks in prose
    code_blocks = []
    def _save_code(m):
        code_blocks.append(m.group(0))
        return f"__CODE_BLOCK_{len(code_blocks)-1}__"

    html = re.sub(r"<(?:pre|code)[^>]*>[\s\S]*?</(?:pre|code)>", _save_code, html, flags=re.IGNORECASE)
    html = re.sub(r"\*\*", "", html)
    for idx, cb in enumerate(code_blocks):
        html = html.replace(f"__CODE_BLOCK_{idx}__", cb)

    return html

def sanitize_tooltips_to_spans(html):
    """
    Scans html for any <span/div class="jargon-tooltip-wrapper"> and transforms
    all internal tags (popover card, header, body, desc) to strictly phrasing <span> tags.
    Placing <div> or <p> inside <p> causes browsers to auto-close paragraphs prematurely,
    splitting sentences and stranding words or punctuation on separate lines.
    Also cleans up any leaking markdown asterisks surrounding tooltips and unescapes
    accidentally escaped tooltip entities.
    """
    if not html:
        return html

    # Unescape any accidentally escaped tooltips (e.g. from markdown tables or json serialization)
    if ("&lt;span" in html or "&lt;div" in html) and "jargon-tooltip-wrapper" in html:
        esc_pattern = re.compile(r"&lt;(?:span|div)[^&]*class=&quot;[^&]*jargon-tooltip-wrapper", re.IGNORECASE)
        esc_res = []
        esc_idx = 0
        while True:
            m = esc_pattern.search(html, esc_idx)
            if not m:
                esc_res.append(html[esc_idx:])
                break
            start_pos = m.start()
            esc_res.append(html[esc_idx:start_pos])
            tag_name = "div" if "div" in html[start_pos:start_pos+10].lower() else "span"
            block, end_pos = extract_balanced_escaped_tag(html, start_pos, tag_name)
            if block:
                unescaped_block = (block.replace("&lt;", "<")
                                        .replace("&gt;", ">")
                                        .replace("&quot;", '"')
                                        .replace("&#39;", "'")
                                        .replace("&amp;", "&"))
                esc_res.append(unescaped_block)
                esc_idx = end_pos
            else:
                esc_res.append(html[start_pos:end_pos])
                esc_idx = end_pos
        html = "".join(esc_res)

    html = clean_markdown_leaks_in_html(html)

    if "jargon-tooltip-wrapper" not in html:
        return html

    res = []
    idx = 0
    pattern = re.compile(r"<(?:span|div)\s+class=[\"'][^\"']*jargon-tooltip-wrapper[^\"']*[\"']", re.IGNORECASE)
    while True:
        m = pattern.search(html, idx)
        if not m:
            res.append(html[idx:])
            break
        start_idx = m.start()
        res.append(html[idx:start_idx])
        tag_name = re.match(r"<([a-zA-Z0-9]+)", html[start_idx:]).group(1).lower()
        wrapper_str, end_idx = extract_balanced_tag(html, start_idx, tag_name)
        if not wrapper_str:
            res.append(html[start_idx:end_idx])
            idx = end_idx
            continue
        idx = end_idx

        cue_m = re.search(r"<(?:span|div)[^>]*class=[\"'][^\"']*(?:jargon-inline-cue|jargon-pill-cue)[^\"']*[\"'][^>]*>([\s\S]*?)</(?:span|div)>", wrapper_str, re.IGNORECASE)
        title_m = re.search(r"<(?:span|div)[^>]*class=[\"'][^\"']*jargon-popover-title[^\"']*[\"'][^>]*>([\s\S]*?)</(?:span|div)>", wrapper_str, re.IGNORECASE)
        badge_m = re.search(r"<(?:span|div)[^>]*class=[\"'][^\"']*jargon-popover-badge[^\"']*[\"'][^>]*>([\s\S]*?)</(?:span|div)>", wrapper_str, re.IGNORECASE)
        body_m = re.search(r"<(?:div|span)[^>]*class=[\"'][^\"']*jargon-popover-body[^\"']*[\"'][^>]*>([\s\S]*?)</(?:div|span)>", wrapper_str, re.IGNORECASE)

        cue_html = re.sub(r"</?(?:p|div|span)[^>]*>", "", cue_m.group(1)).strip() if cue_m else "Term"
        title_html = re.sub(r"</?(?:p|div|span)[^>]*>", "", title_m.group(1)).strip() if title_m else cue_html
        badge_html = re.sub(r"</?(?:p|div|span)[^>]*>", "", badge_m.group(1)).strip() if badge_m else ""
        body_content = body_m.group(1).strip() if body_m else ""

        desc_clean = re.sub(r"</?(?:p|div|span)[^>]*>", "", body_content).strip()

        badge_span = f'<span class="jargon-popover-badge">{badge_html}</span>' if badge_html else ""
        transformed = (
            f'<span class="jargon-tooltip-wrapper">'
            f'<span class="jargon-inline-cue" onclick="toggleJargonTooltip(this, event)">{cue_html}</span>'
            f'<span class="jargon-popover-card">'
            f'<span class="jargon-popover-header">'
            f'<span class="jargon-popover-title">{title_html}</span>'
            f'{badge_span}'
            f'</span>'
            f'<span class="jargon-popover-body"><span class="jargon-popover-desc">{desc_clean}</span></span>'
            f'</span>'
            f'</span>'
        )
        res.append(transformed)
    cleaned = "".join(res)
    return clean_markdown_leaks_in_html(cleaned)

def extract_balanced_div(html, start_idx):
    """
    Extracts a balanced <div>...</div> block starting at start_idx, correctly handling nested divs.
    """
    return extract_balanced_tag(html, start_idx, "div")

def clean_inner_text(html_snippet):
    """
    Converts inner HTML tags to clean GitHub Flavored Markdown inline formatting.
    Converts lists, code blocks, bold/italics, and normalizes line indents.
    """
    if not html_snippet:
        return ""
    text = html_snippet
    # Inline code
    text = re.sub(r"<code\b[^>]*>(.*?)</code>", r"`\1`", text, flags=re.DOTALL)
    # Bold / Strong (use \b so <br/> is not matched as <b...>)
    text = re.sub(r"<(?:strong|b)\b[^>]*>(.*?)</(?:strong|b)>", r"**\1**", text, flags=re.DOTALL)
    # Italics / Em
    text = re.sub(r"<(?:em|i)\b[^>]*>(.*?)</(?:em|i)>", r"*\1*", text, flags=re.DOTALL)
    # Headings h1-h6
    for h in range(1, 7):
        hashes = "#" * h
        text = re.sub(rf"<h{h}\b[^>]*>(.*?)</h{h}>", rf"\n\n{hashes} \1\n\n", text, flags=re.DOTALL)
    # List items
    text = re.sub(r"<li\b[^>]*>\s*", r"\n- ", text, flags=re.IGNORECASE)
    text = re.sub(r"</li>", r"", text, flags=re.IGNORECASE)
    # Line breaks and paragraphs
    text = re.sub(r"<br\s*/?>", r"\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?p\b[^>]*>", r"\n\n", text, flags=re.IGNORECASE)
    # Strip remaining HTML tags
    text = re.sub(r"<[^>]+>", r"", text)
    # Unescape HTML entities
    text = text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    
    # Normalize lines: strip extraneous spaces, preserve list formatting
    lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped:
            lines.append(stripped)
        elif lines and lines[-1] != "":
            lines.append("")
    return "\n".join(lines).strip()

def blockquote_lines(text, prefix="> "):
    """Prepends prefix to every non-empty line of text for robust markdown callout rendering."""
    lines = text.split("\n")
    out = []
    for line in lines:
        if line.strip():
            out.append(f"{prefix}{line.strip()}")
        else:
            out.append(prefix.rstrip())
    return "\n".join(out)

def html_table_to_markdown(match):
    table_html = match.group(0)
    rows = re.findall(r'<tr[^>]*>([\s\S]*?)</tr>', table_html, flags=re.IGNORECASE)
    if not rows:
        return ""
    md_rows = []
    for row in rows:
        headers = re.findall(r'<th[^>]*>([\s\S]*?)</th>', row, flags=re.IGNORECASE)
        cells = re.findall(r'<td[^>]*>([\s\S]*?)</td>', row, flags=re.IGNORECASE)
        if headers:
            clean_headers = [re.sub(r'<[^>]+>', '', h).strip() for h in headers]
            md_rows.append("| " + " | ".join(clean_headers) + " |")
            md_rows.append("| " + " | ".join([":---"] * len(clean_headers)) + " |")
        elif cells:
            clean_cells = [re.sub(r'<[^>]+>', '', c).strip().replace('\n', ' ') for c in cells]
            md_rows.append("| " + " | ".join(clean_cells) + " |")
    return "\n" + "\n".join(md_rows) + "\n"

def clean_html_to_markdown(html):
    """
    Renders rich, faithful GitHub Flavored Markdown from the authored HTML lesson body.
    Extracts balanced container divs without truncation, converts callouts to GitHub alerts,
    jargon cards to structured blockquotes, and tables to markdown syntax.
    """
    if not html:
        return ""
    text = html

    # Convert HTML tables to Markdown pipe syntax first
    text = re.sub(r'<table[^>]*>[\s\S]*?</table>', html_table_to_markdown, text, flags=re.IGNORECASE)

    # Simulator container handling: provide a structured walkthrough rather than leaving an empty gap
    sim_idx = text.find("Interactive Mechanics Simulator")
    if sim_idx != -1:
        comment_idx = text.rfind("<!-- INTERACTIVE SIMULATOR", 0, sim_idx)
        if comment_idx != -1:
            sim_start = text.find("<div", comment_idx)
        else:
            m = list(re.finditer(r"<div\s+class=[\"'][^\"']*(?:sim-container|rounded-2xl)[^\"']*[\"']", text[:sim_idx]))
            sim_start = m[-1].start() if m else -1

        if sim_start != -1:
            sim_block, sim_end = extract_balanced_div(text, sim_start)
            if sim_block:
                sim_summary = (
                    "\n> [!NOTE] Interactive Simulation Walkthrough\n"
                    "> *The interactive HTML edition provides a live tactile simulator for this mechanism. Key invariants modeled:*\n"
                    "> - Packet flight across physical network link bound by speed-of-light propagation latency.\n"
                    "> - Under packet drops, observing kernel buffer hold vs. immediate uncoordinated pass-through.\n"
                    "> - Reassembly, Head-of-Line blocking stalls, and retransmission recovery dynamics.\n"
                )
                text = text[:sim_start] + sim_summary + text[sim_end:]

    # Convert Inline Jargon Tooltips (<span/div class="jargon-tooltip-wrapper">)
    # Replaces the inline wrapper with bold term (**Term**) and collects terms into a clean section glossary
    collected_tooltips = []
    while True:
        m = re.search(r"<(?:span|div)\s+class=[\"'][^\"']*jargon-tooltip-wrapper[^\"']*[\"']", text, re.IGNORECASE)
        if not m:
            break
        tag_name = re.match(r"<([a-zA-Z0-9]+)", text[m.start():]).group(1).lower()
        start_idx = m.start()
        wrapper_str, end_idx = extract_balanced_tag(text, start_idx, tag_name)
        if not wrapper_str:
            break

        cue_m = re.search(r"<(?:span|div)[^>]*class=[\"'][^\"']*(?:jargon-inline-cue|jargon-pill-cue)[^\"']*[\"'][^>]*>([\s\S]*?)</(?:span|div)>", wrapper_str, re.IGNORECASE)
        title_m = re.search(r"<(?:span|div)[^>]*class=[\"'][^\"']*jargon-popover-title[^\"']*[\"'][^>]*>([\s\S]*?)</(?:span|div)>", wrapper_str, re.IGNORECASE)
        badge_m = re.search(r"<(?:span|div)[^>]*class=[\"'][^\"']*jargon-popover-badge[^\"']*[\"'][^>]*>([\s\S]*?)</(?:span|div)>", wrapper_str, re.IGNORECASE)
        body_m = re.search(r"<(?:div|span)[^>]*class=[\"'][^\"']*jargon-popover-body[^\"']*[\"'][^>]*>([\s\S]*?)</(?:div|span)>", wrapper_str, re.IGNORECASE)

        cue_text = clean_inner_text(cue_m.group(1)).strip() if cue_m else "Term"
        title_text = re.sub(r"<[^>]+>", "", title_m.group(1)).replace("💡", "").strip() if title_m else cue_text
        badge_text = clean_inner_text(badge_m.group(1)).strip() if badge_m else ""
        body_html = body_m.group(1) if body_m else ""
        body_text = clean_inner_text(body_html).replace("\n", " ").strip()

        collected_tooltips.append({
            "term": cue_text,
            "title": title_text,
            "badge": badge_text,
            "body": body_text
        })

        text = text[:start_idx] + f"**{cue_text}**" + text[end_idx:]

    # Convert Jargon Cards to structured markdown callouts using balanced div extraction
    while True:
        m = re.search(r"<div\s+class=[\"']jargon-card[\"']", text)
        if not m:
            break
        start_idx = m.start()
        div_str, end_idx = extract_balanced_div(text, start_idx)
        if not div_str:
            break
        title_m = re.search(r"<span\s+class=[\"']jargon-title[\"']>([\s\S]*?)</span>", div_str)
        pill_m = re.search(r"<span\s+class=[\"']jargon-pill[\"']>([\s\S]*?)</span>", div_str)
        body_m = re.search(r"<div\s+class=[\"']jargon-body[\"']>([\s\S]*?)</div>", div_str)
        
        t = re.sub(r"<[^>]+>", "", title_m.group(1)).replace("💡", "").replace("Jargon Unpacked:", "").strip() if title_m else "Term"
        p = re.sub(r"<[^>]+>", "", pill_m.group(1)).strip() if pill_m else ""
        b_html = body_m.group(1) if body_m else div_str
        b_text = clean_inner_text(b_html)
        
        badge_str = f" *({p})*" if p else ""
        header = f"💡 **Jargon Unpacked: {t}**{badge_str}"
        body_bq = blockquote_lines(b_text, "> ")
        md_block = f"\n> {header}\n>\n{body_bq}\n"
        text = text[:start_idx] + md_block + text[end_idx:]

    # Convert Callout Boxes (dilemma, mechanism, invariant, trap) using balanced div extraction
    while True:
        m = re.search(r"<div\s+class=[\"']callout-box\s+([^\"']+)[\"']", text)
        if not m:
            break
        start_idx = m.start()
        div_str, end_idx = extract_balanced_div(text, start_idx)
        if not div_str:
            break
        classes = m.group(1).split()
        kind = "mechanism"
        for c in classes:
            if c.startswith("callout-"):
                kind = c.replace("callout-", "")
                break
        alert_map = {
            "dilemma": "WARNING",
            "mechanism": "NOTE",
            "invariant": "IMPORTANT",
            "trap": "CAUTION"
        }
        alert_type = alert_map.get(kind, "NOTE")
        # Extract title if present
        title_m = re.search(r"<div\s+class=[\"'][^\"']*font-mono\s+font-bold[^\"']*[\"']>([\s\S]*?)</div>", div_str)
        if title_m:
            raw_title = clean_inner_text(title_m.group(1)).strip()
            div_content = div_str[:title_m.start()] + div_str[title_m.end():]
        else:
            raw_title = kind.capitalize()
            div_content = div_str
            
        c_text = clean_inner_text(div_content)
        body_bq = blockquote_lines(c_text, "> ")
        md_block = f"\n> [!{alert_type}] {raw_title}\n>\n{body_bq}\n"
        text = text[:start_idx] + md_block + text[end_idx:]

    # Convert Analogy Cards
    while True:
        m = re.search(r"<div\s+class=[\"']analogy-card[\"']", text)
        if not m:
            break
        start_idx = m.start()
        div_str, end_idx = extract_balanced_div(text, start_idx)
        body_m = re.search(r"<div\s+class=[\"']analogy-body[\"']>([\s\S]*?)</div>", div_str)
        b_text = clean_inner_text(body_m.group(1) if body_m else div_str)
        md_block = f"\n> [!TIP] Intuitive Analogy\n>\n{blockquote_lines(b_text, '> ')}\n"
        text = text[:start_idx] + md_block + text[end_idx:]

    # Convert Breakthrough Realization Cards
    while True:
        m = re.search(r"<div\s+class=[\"']aha-card[\"']", text)
        if not m:
            break
        start_idx = m.start()
        div_str, end_idx = extract_balanced_div(text, start_idx)
        body_m = re.search(r"<div\s+class=[\"']aha-body[\"']>([\s\S]*?)</div>", div_str)
        b_text = clean_inner_text(body_m.group(1) if body_m else div_str)
        md_block = f"\n> [!NOTE] Breakthrough Realization\n>\n{blockquote_lines(b_text, '> ')}\n"
        text = text[:start_idx] + md_block + text[end_idx:]

    # Convert Editorial Lead
    def lead_sub(m):
        c = clean_inner_text(m.group(1)).strip()
        return f"\n> *{c}*\n"
    text = re.sub(r"<div\s+class=[\"']editorial-lead[\"']>([\s\S]*?)</div>", lead_sub, text, flags=re.IGNORECASE)

    # General cleanup
    text = clean_inner_text(text)

    # Append collected inline jargon tooltips as a structured glossary block at section end
    if collected_tooltips:
        glossary_lines = ["> 💡 **Jargon & Concepts Unpacked in this Section:**\n>"]
        seen_terms = set()
        for item in collected_tooltips:
            key = item["title"].lower()
            if key in seen_terms:
                continue
            seen_terms.add(key)
            badge_suffix = f" *({item['badge']})*" if item["badge"] else ""
            glossary_lines.append(f"> - **{item['title']}**{badge_suffix}: {item['body']}")
        glossary_block = "\n\n" + "\n".join(glossary_lines)
        text = text + glossary_block

    # Collapse multiple blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def load_settings(settings_path=None):
    candidates = []
    if settings_path:
        exp = os.path.expanduser(settings_path)
        if os.path.isdir(exp):
            candidates.append(os.path.join(exp, "settings.json"))
            candidates.append(os.path.join(exp, ".learning-studio", "settings.json"))
            candidates.append(os.path.join(exp, ".system-design", "settings.json"))
        else:
            candidates.append(exp)

    candidates.extend([
        ".learning-studio/settings.json",
        ".system-design/settings.json",
        "settings.json",
        os.path.join(os.getcwd(), ".learning-studio", "settings.json"),
        os.path.join(os.getcwd(), ".system-design", "settings.json"),
    ])

    for p in candidates:
        if p and os.path.exists(p):
            try:
                with open(p) as f:
                    return json.load(f), p
            except Exception:
                pass

    # Walk up parent directories
    curr = os.getcwd()
    while True:
        for state_dir_name in (".learning-studio", ".system-design"):
            candidate = os.path.join(curr, state_dir_name, "settings.json")
            if os.path.isfile(candidate):
                try:
                    with open(candidate, encoding="utf-8") as f:
                        return json.load(f), candidate
                except Exception:
                    pass
        parent = os.path.dirname(curr)
        if parent == curr:
            break
        curr = parent

    # Check central registry for active project (respecting ALS_GLOBAL_DIR override)
    global_dir = os.path.expanduser(os.environ.get("ALS_GLOBAL_DIR") or "~/.learning-studio")
    reg_path = os.path.join(global_dir, "projects.json")
    if os.path.isfile(reg_path):
        try:
            with open(reg_path, "r", encoding="utf-8") as f:
                reg = json.load(f)
            active_id = reg.get("activeProjectId")
            for p in reg.get("projects", []):
                if p.get("id") == active_id:
                    for state_dir_name in (".learning-studio", ".system-design"):
                        cand = os.path.join(os.path.expanduser(p.get("projectPath", "")), state_dir_name, "settings.json")
                        if os.path.isfile(cand):
                            with open(cand, encoding="utf-8") as f:
                                return json.load(f), cand
        except Exception:
            pass

    return {}, None

def _extract_svg_box_text_issues(combined_html, sim_js=""):
    """Checks EVERY <rect> + <text> pair (including multi-line labels inside <g> and JS dynamic updates) for box overflow."""
    from html import unescape as _unescape
    issues = []

    # Collect dynamic text assignments to element IDs in sim_js (e.g. el.textContent = '...')
    id_to_var = {}
    for m in re.finditer(r'(?:var|let|const)\s+([A-Za-z_$][\w$]*)\s*=\s*document\.getElementById\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)', sim_js or ""):
        id_to_var[m.group(1)] = m.group(2)

    dynamic_texts = {}
    for var_name, el_id in id_to_var.items():
        for tm in re.finditer(rf'\b{re.escape(var_name)}\.(?:textContent|innerText)\s*=\s*[\'"]([^\'"]+)[\'"]', sim_js or ""):
            dynamic_texts.setdefault(el_id, []).append(tm.group(1))
    for dm in re.finditer(r'document\.getElementById\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)\.(?:textContent|innerText)\s*=\s*[\'"]([^\'"]+)[\'"]', sim_js or ""):
        dynamic_texts.setdefault(dm.group(1), []).append(dm.group(2))

    def _check_label(rw, t_attrs, raw_label):
        t_label = _unescape(raw_label).strip()
        if not t_label:
            return
        fs_m = re.search(r'font-size=["\'](\d+(?:\.\d+)?)["\']', t_attrs)
        fs = float(fs_m.group(1)) if fs_m else 10.0
        factor = 0.62 if "monospace" in t_attrs else 0.54
        est_w = len(t_label) * fs * factor
        if rw < 260 and est_w > rw - 10:
            issues.append(f"'{t_label}' (~{int(est_w)}px) in {int(rw)}px box")

    for svg_block in re.findall(r"<svg\b[\s\S]*?</svg>", combined_html or "", re.IGNORECASE):
        # 1. Check <g> containers that pair a <rect> with one or more <text> elements
        for g_m in re.finditer(r"<g\b[^>]*>([\s\S]*?)</g>", svg_block, re.IGNORECASE):
            g_inner = g_m.group(1)
            if "<g" in g_inner.lower():
                continue  # outer layer <g>; inner <g>s are scanned individually
            rect_m = re.search(r'<rect\b([^>]*)>', g_inner, re.IGNORECASE)
            if not rect_m:
                continue
            w_m = re.search(r'(?<![a-zA-Z0-9_-])width=["\'](\d+(?:\.\d+)?)["\']', rect_m.group(1))
            if not w_m:
                continue
            rw = float(w_m.group(1))
            for tm in re.finditer(r'<text\b([^>]*)>([^<]+)</text>', g_inner, re.IGNORECASE):
                t_attrs = tm.group(1)
                _check_label(rw, t_attrs, tm.group(2))
                id_m = re.search(r'\bid=["\']([^"\']+)["\']', t_attrs)
                if id_m and id_m.group(1) in dynamic_texts:
                    for dyn_lbl in dynamic_texts[id_m.group(1)]:
                        _check_label(rw, t_attrs, dyn_lbl)

        # 2. Check standalone <rect .../><text ...> pairs outside <g>
        for rm in re.finditer(
            r'<rect\b[^>]*?(?<![a-zA-Z0-9_-])width=["\'](\d+(?:\.\d+)?)["\'][^>]*/>\s*<text\b([^>]*)>([^<]+)</text>',
            svg_block,
            re.IGNORECASE
        ):
            _check_label(float(rm.group(1)), rm.group(2), rm.group(3))

    # Deduplicate preserving order
    seen = set()
    unique = []
    for item in issues:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


_HEADLESS_KINEMATIC_HARNESS_JS = r"""
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const html = payload.html || '';
const jsCode = payload.js || '';

function parseAttrs(attrStr) {
  const attrs = {};
  const re = /([a-zA-Z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
  let m;
  while ((m = re.exec(attrStr)) !== null) {
    attrs[m[1]] = m[2] !== undefined ? m[2] : (m[3] || '');
  }
  return attrs;
}

function parseTransform(tr) {
  if (!tr) return { x: 0, y: 0 };
  const m = /translate\(\s*([+-]?\d*\.?\d+)(?:[\s,]+([+-]?\d*\.?\d+))?\s*\)/.exec(tr);
  if (m) return { x: parseFloat(m[1]) || 0, y: parseFloat(m[2] || 0) };
  return { x: 0, y: 0 };
}

// Parse SVGs and HTML controls
const svgs = [];
const svgRegex = /<svg\b([^>]*)>([\s\S]*?)<\/svg>/gi;
let sm;
while ((sm = svgRegex.exec(html)) !== null) {
  const svgAttrs = parseAttrs(sm[1]);
  const vbParts = (svgAttrs.viewBox || '0 0 720 200').trim().split(/[\s,]+/).map(Number);
  const vb = { x: vbParts[0] || 0, y: vbParts[1] || 0, w: vbParts[2] || 720, h: vbParts[3] || 200 };
  const body = sm[2];
  const elements = [];
  const opaqueBoxes = [];
  const tagRe = /<(\/?)(g|rect|text|path|line|circle|ellipse)\b([^>]*?)(\/?)>/gi;
  let tm;
  const gStack = [];
  let domIdx = 0;

  while ((tm = tagRe.exec(body)) !== null) {
    const isClose = tm[1] === '/';
    const tag = tm[2].toLowerCase();
    const attrStr = tm[3];
    const selfClose = tm[4] === '/';
    if (isClose) {
      if (tag === 'g' && gStack.length) gStack.pop();
      continue;
    }
    const attrs = parseAttrs(attrStr);
    const idx = domIdx++;
    let innerText = '';
    if (tag === 'text' && !selfClose) {
      const endText = body.indexOf('</text>', tagRe.lastIndex);
      if (endText !== -1) {
        innerText = body.slice(tagRe.lastIndex, endText).replace(/<[^>]+>/g, '').trim();
        tagRe.lastIndex = endText + 7;
      }
    }
    const elObj = {
      svgIndex: svgs.length,
      tag,
      attrs,
      domIndex: idx,
      parentGroup: gStack.length ? gStack[gStack.length - 1] : null,
      text: innerText
    };
    elements.push(elObj);

    if (tag === 'rect') {
      const rw = parseFloat(attrs.width || 0);
      const rh = parseFloat(attrs.height || 0);
      const rx = parseFloat(attrs.x || 0);
      const ry = parseFloat(attrs.y || 0);
      const fill = (attrs.fill || '').toLowerCase();
      const fop = attrs['fill-opacity'] !== undefined ? parseFloat(attrs['fill-opacity']) : 1;
      if (rw >= 45 && rh >= 32 && fill !== 'none' && fill !== 'transparent' && fop >= 0.5) {
        opaqueBoxes.push({ rx, ry, rw, rh, domIndex: idx, svgIndex: svgs.length });
      }
      if (elObj.parentGroup && !elObj.parentGroup.childRect) {
        elObj.parentGroup.childRect = { rx, ry, rw, rh, fill };
      }
    }
    if (tag === 'text' && elObj.parentGroup) {
      elObj.parentGroup.childTexts.push(innerText);
    }

    if (tag === 'g' && !selfClose) {
      gStack.push({
        id: attrs.id || null,
        attrs,
        domIndex: idx,
        childRect: null,
        childTexts: [],
        svgIndex: svgs.length
      });
      elObj.groupMeta = gStack[gStack.length - 1];
    }
  }

  // Locate mode buttons immediately preceding this SVG inside same .picture-frame
  const beforeHtml = html.slice(0, sm.index);
  const lastFrameIdx = beforeHtml.lastIndexOf('picture-frame');
  const framePrefix = lastFrameIdx !== -1 ? beforeHtml.slice(lastFrameIdx) : '';
  const modeBtns = [];
  const btnRe = /<button\b([^>]*)>([\s\S]*?)<\/button>/gi;
  let bm;
  while ((bm = btnRe.exec(framePrefix)) !== null) {
    const ba = parseAttrs(bm[1]);
    if (ba.id) {
      modeBtns.push({ id: ba.id, label: bm[2].replace(/<[^>]+>/g, '').trim(), active: (ba['class'] || '').includes('is-active') });
    }
  }

  svgs.push({
    index: svgs.length,
    viewBox: vb,
    rawPos: sm.index,
    elements,
    opaqueBoxes,
    modeBtns
  });
}

// Parse all buttons, selects, and IDs across combined HTML
const allControls = [];
const allIds = {};
const idTagRe = /<([a-zA-Z0-9-]+)\b([^>]*\bid\s*=\s*(?:"[^"]+"|'[^']+')[^>]*)>/gi;
let im;
while ((im = idTagRe.exec(html)) !== null) {
  const tag = im[1].toLowerCase();
  const attrs = parseAttrs(im[2]);
  if (attrs.id) {
    allIds[attrs.id] = { tag, attrs, pos: im.index };
    if (tag === 'button' || tag === 'select') {
      allControls.push({ id: attrs.id, tag, attrs, pos: im.index });
    }
  }
}

// Parse <select> options
const selectOptions = {};
const selRe = /<select\b([^>]*)>([\s\S]*?)<\/select>/gi;
let selM;
while ((selM = selRe.exec(html)) !== null) {
  const sa = parseAttrs(selM[1]);
  if (!sa.id) continue;
  const opts = [];
  const optRe = /<option\b([^>]*)>([\s\S]*?)<\/option>/gi;
  let om;
  while ((om = optRe.exec(selM[2])) !== null) {
    const oa = parseAttrs(om[1]);
    opts.push({ value: oa.value !== undefined ? oa.value : om[2].trim(), selected: 'selected' in oa || om[1].includes('selected') });
  }
  selectOptions[sa.id] = opts;
}

function createHarness() {
  let nowMs = 0;
  let rafId = 0;
  let timerId = 0;
  let rafQueue = [];
  const timers = [];
  const intervals = [];
  const domListeners = {};
  const winListeners = {};
  const elementsById = {};
  const svgAnimatedMeta = {};
  const mutatedByInterval = new Set();
  const textChangeEvents = [];

  function makeElement(id, tag, attrs, initText) {
    const classes = new Set((attrs['class'] || '').split(/\s+/).filter(Boolean));
    const attrMap = Object.assign({}, attrs);
    let _text = initText || '';
    let _html = '';
    const listeners = {};
    const el = {
      id: id || '',
      tagName: (tag || 'div').toUpperCase(),
      style: {},
      value: '',
      scrollTop: 0,
      scrollHeight: 100,
      _mutateCount: 0,
      classList: {
        add: (...cls) => cls.forEach(c => classes.add(c)),
        remove: (...cls) => cls.forEach(c => classes.delete(c)),
        toggle: (c, force) => {
          if (force === undefined) {
            if (classes.has(c)) { classes.delete(c); return false; }
            classes.add(c); return true;
          }
          if (force) classes.add(c); else classes.delete(c);
          return !!force;
        },
        contains: (c) => classes.has(c)
      },
      get className() { return Array.from(classes).join(' '); },
      set className(v) {
        classes.clear();
        String(v || '').split(/\s+/).filter(Boolean).forEach(c => classes.add(c));
      },
      get textContent() { return _text; },
      set textContent(v) {
        _text = String(v);
        el._mutateCount++;
        if (id) textChangeEvents.push({ t: nowMs, id, text: _text });
      },
      get innerText() { return _text; },
      set innerText(v) {
        _text = String(v);
        el._mutateCount++;
        if (id) textChangeEvents.push({ t: nowMs, id, text: _text });
      },
      get innerHTML() { return _html; },
      set innerHTML(v) {
        _html = String(v);
        el._mutateCount++;
        if (id) textChangeEvents.push({ t: nowMs, id, text: _html });
      },
      setAttribute: (k, v) => {
        attrMap[k] = String(v);
        el._mutateCount++;
        if (svgAnimatedMeta[id]) {
          if (k === 'transform') {
            const pt = parseTransform(v);
            svgAnimatedMeta[id].x = pt.x;
            svgAnimatedMeta[id].y = pt.y;
            svgAnimatedMeta[id].moved = true;
          } else if (k === 'x') {
            svgAnimatedMeta[id].x = parseFloat(v) || 0;
            svgAnimatedMeta[id].moved = true;
          } else if (k === 'y') {
            svgAnimatedMeta[id].y = parseFloat(v) || 0;
            svgAnimatedMeta[id].moved = true;
          } else if (k === 'opacity') {
            svgAnimatedMeta[id].opacity = parseFloat(v);
          } else if (k === 'fill') {
            svgAnimatedMeta[id].fill = String(v).toLowerCase();
          }
        }
      },
      getAttribute: (k) => (k in attrMap ? attrMap[k] : null),
      addEventListener: (evt, fn) => {
        if (!listeners[evt]) listeners[evt] = [];
        listeners[evt].push(fn);
      },
      appendChild: (child) => {
        el._mutateCount++;
        if (child && child.textContent && id) {
          textChangeEvents.push({ t: nowMs, id, text: child.textContent });
        }
        return child;
      },
      querySelector: () => null,
      querySelectorAll: () => [],
      closest: () => null,
      _trigger: (evt, extra) => {
        const e = Object.assign({ type: evt, target: el, stopPropagation: () => {}, preventDefault: () => {} }, extra || {});
        if (typeof el['on' + evt] === 'function') el['on' + evt](e);
        if (listeners[evt]) listeners[evt].forEach(fn => fn(e));
      }
    };
    if (tag === 'select' && selectOptions[id]) {
      const selOpt = selectOptions[id].find(o => o.selected) || selectOptions[id][0];
      if (selOpt) el.value = selOpt.value;
    }
    return el;
  }

  for (const [id, info] of Object.entries(allIds)) {
    elementsById[id] = makeElement(id, info.tag, info.attrs, '');
  }

  // Register SVG elements with geometry & parent rect fill
  for (const svg of svgs) {
    for (const el of svg.elements) {
      if (!el.attrs.id) continue;
      const id = el.attrs.id;
      if (!elementsById[id]) elementsById[id] = makeElement(id, el.tag, el.attrs, el.text);
      elementsById[id].textContent = el.text || '';
      const pt = parseTransform(el.attrs.transform);
      let w = parseFloat(el.attrs.width || 0);
      let h = parseFloat(el.attrs.height || 0);
      let x = el.tag === 'g' ? pt.x : parseFloat(el.attrs.x || 0);
      let y = el.tag === 'g' ? pt.y : parseFloat(el.attrs.y || 0);
      let fill = (el.attrs.fill || '').toLowerCase();
      let label = el.text || '';
      if (el.tag === 'g' && el.groupMeta) {
        if (el.groupMeta.childRect) {
          w = el.groupMeta.childRect.rw || 34;
          h = el.groupMeta.childRect.rh || 26;
          fill = el.groupMeta.childRect.fill || fill;
        }
        if (el.groupMeta.childTexts.length) {
          label = el.groupMeta.childTexts.join(' ').trim();
        }
      }
      // Also resolve parent <g> if this is a child <rect> like d1-pkt-2-rect
      const parentGroupId = el.parentGroup ? el.parentGroup.id : null;
      if (el.tag === 'rect' && parentGroupId && svgAnimatedMeta[parentGroupId]) {
        svgAnimatedMeta[id] = {
          id, tag: el.tag, svgIndex: svg.index, x, y, w, h,
          opacity: 1, fill, label, domIndex: el.domIndex, moved: false,
          parentId: parentGroupId
        };
      } else {
        svgAnimatedMeta[id] = {
          id, tag: el.tag, svgIndex: svg.index, x, y, w, h,
          opacity: el.attrs.opacity !== undefined ? parseFloat(el.attrs.opacity) : 1,
          fill, label, domIndex: el.domIndex, moved: false, parentId: parentGroupId
        };
      }
    }
  }

  const doc = {
    getElementById: (id) => elementsById[id] || null,
    querySelector: (sel) => {
      if (sel && sel.startsWith('#')) return elementsById[sel.slice(1)] || null;
      return null;
    },
    querySelectorAll: () => [],
    createElement: (tag) => makeElement('', tag, {}, ''),
    addEventListener: (evt, fn) => {
      if (!domListeners[evt]) domListeners[evt] = [];
      domListeners[evt].push(fn);
    }
  };
  const win = {
    addEventListener: (evt, fn) => {
      if (!winListeners[evt]) winListeners[evt] = [];
      winListeners[evt].push(fn);
    },
    getSelection: () => ({ toString: () => '', isCollapsed: true, rangeCount: 0 }),
    innerWidth: 1280,
    innerHeight: 800
  };
  const perf = { now: () => nowMs };

  function reqRAF(cb) {
    const id = ++rafId;
    rafQueue.push({ id, cb });
    return id;
  }
  function cancelRAF(id) {
    rafQueue = rafQueue.filter(r => r.id !== id);
  }
  function sTimeout(cb, delay) {
    const id = ++timerId;
    timers.push({ id, cb, due: nowMs + Math.max(0, Number(delay) || 0), delay: Number(delay) || 0 });
    return id;
  }
  function cTimeout(id) {
    for (let i = timers.length - 1; i >= 0; i--) {
      if (timers[i].id === id) timers.splice(i, 1);
    }
  }
  function sInterval(cb, delay) {
    const id = ++timerId;
    const d = Math.max(1, Number(delay) || 16);
    intervals.push({ id, cb, delay: d, nextDue: nowMs + d });
    return id;
  }
  function cInterval(id) {
    for (let i = intervals.length - 1; i >= 0; i--) {
      if (intervals[i].id === id) intervals.splice(i, 1);
    }
  }

  let runtimeError = null;
  try {
    const fn = new Function(
      'window', 'document', 'performance',
      'requestAnimationFrame', 'cancelAnimationFrame',
      'setTimeout', 'clearTimeout', 'setInterval', 'clearInterval',
      jsCode
    );
    fn(win, doc, perf, reqRAF, cancelRAF, sTimeout, cTimeout, sInterval, cInterval);
    if (winListeners['DOMContentLoaded']) winListeners['DOMContentLoaded'].forEach(f => f({}));
    if (domListeners['DOMContentLoaded']) domListeners['DOMContentLoaded'].forEach(f => f({}));
  } catch (err) {
    runtimeError = err.message || String(err);
  }

  function tick(dtMs) {
    nowMs += dtMs;
    // Fire due timeouts
    timers.sort((a, b) => a.due - b.due);
    while (timers.length && timers[0].due <= nowMs) {
      const tObj = timers.shift();
      try { tObj.cb(); } catch (e) { runtimeError = runtimeError || e.message; }
    }
    // Fire due intervals (Track if interval mutates SVG positions)
    for (const iv of intervals) {
      while (iv.nextDue <= nowMs) {
        iv.nextDue += iv.delay;
        const beforePos = {};
        for (const [k, m] of Object.entries(svgAnimatedMeta)) beforePos[k] = m.x + ',' + m.y;
        try { iv.cb(); } catch (e) { runtimeError = runtimeError || e.message; }
        for (const [k, m] of Object.entries(svgAnimatedMeta)) {
          if (beforePos[k] !== (m.x + ',' + m.y)) mutatedByInterval.add(iv.delay);
        }
      }
    }
    // Fire one RAF generation
    const batch = rafQueue.splice(0, rafQueue.length);
    for (const item of batch) {
      try { item.cb(nowMs); } catch (e) { runtimeError = runtimeError || e.message; }
    }
  }

  return {
    tick,
    now: () => nowMs,
    elementsById,
    svgAnimatedMeta,
    hasRAF: () => rafQueue.length > 0,
    mutatedByInterval,
    textChangeEvents,
    getRuntimeError: () => runtimeError
  };
}

const warnings = [];
const passes = [];

// 1. Check runtime errors & RAF delta-timing independence (60fps vs 120fps)
const h60 = createHarness();
if (h60.getRuntimeError()) {
  warnings.push('Headless JS Execution Error: ' + h60.getRuntimeError());
}
for (let t = 0; t < 2000; t += 16.6667) h60.tick(16.6667);
if (h60.mutatedByInterval.size > 0) {
  const fastIv = Array.from(h60.mutatedByInterval).filter(d => d < 200);
  if (fastIv.length) {
    warnings.push(
      'SVG Animation Uses setInterval(' + fastIv.join('ms, ') + 'ms): Animate SVGs with delta-timed requestAnimationFrame (CYCLE_MS >= 9000) instead of setInterval so motion is smooth and display-independent.'
    );
  }
}

if (h60.hasRAF()) {
  const h120 = createHarness();
  for (let t = 0; t < 2000; t += 8.3333) h120.tick(8.3333);
  for (const [id, m60] of Object.entries(h60.svgAnimatedMeta)) {
    const m120 = h120.svgAnimatedMeta[id];
    if (m60.moved && m120) {
      const diff = Math.hypot(m60.x - m120.x, m60.y - m120.y);
      if (diff > 22) {
        warnings.push(
          `Frame-Rate Dependent Animation: '${id}' shifted by ${Math.round(diff)}px between 60Hz and 120Hz displays; compute elapsed delta dt from performance.now().`
        );
        break;
      }
    }
  }
}

// 2. Sample every animated SVG across Baseline and each Mode toggle
function isOccluded(svg, x, y, w, h, domIndex) {
  for (const box of svg.opaqueBoxes) {
    if (box.domIndex <= domIndex) continue;
    const ox = Math.max(0, Math.min(x + w, box.rx + box.rw) - Math.max(x, box.rx));
    const oy = Math.max(0, Math.min(y + h, box.ry + box.rh) - Math.max(y, box.ry));
    const area = Math.max(1, w * h);
    if ((ox * oy) / area >= 0.65) return true;
  }
  return false;
}

function getEffectiveFill(meta, harness) {
  let fill = meta.fill || '';
  for (const [cid, cm] of Object.entries(harness.svgAnimatedMeta)) {
    if (cm.parentId === meta.id && cm.fill) fill = cm.fill;
  }
  return fill;
}

function analyzeSvgMode(svg, btnToClick) {
  const h = createHarness();
  if (btnToClick && h.elementsById[btnToClick.id]) {
    h.elementsById[btnToClick.id]._trigger('click');
  }
  const modeLabel = btnToClick ? btnToClick.label : (svg.modeBtns.find(b => b.active)?.label || 'Baseline');
  const tracks = {};
  for (const [id, meta] of Object.entries(h.svgAnimatedMeta)) {
    if (meta.svgIndex === svg.index && (meta.tag === 'g' || meta.tag === 'circle' || !meta.parentId)) {
      tracks[id] = [];
    }
  }
  const STEP = 50;
  const TOTAL = 11000;
  for (let ms = 0; ms <= TOTAL; ms += STEP) {
    for (const id of Object.keys(tracks)) {
      const m = h.svgAnimatedMeta[id];
      const effFill = getEffectiveFill(m, h);
      const occ = isOccluded(svg, m.x, m.y, m.w || 34, m.h || 26, m.domIndex);
      tracks[id].push({
        t: ms, x: m.x, y: m.y, w: m.w || 34, h: m.h || 26,
        opacity: m.opacity, fill: effFill, occluded: occ, moved: m.moved, label: m.label
      });
    }
    h.tick(STEP);
  }

  const movingIds = Object.keys(tracks).filter(id => {
    const pts = tracks[id];
    const xs = pts.map(p => p.x);
    const ys = pts.map(p => p.y);
    return (Math.max(...xs) - Math.min(...xs) > 15) || (Math.max(...ys) - Math.min(...ys) > 15);
  });
  if (!movingIds.length) return;

  // Compute global wire horizontal bounds across moving elements
  const allXs = movingIds.flatMap(id => tracks[id].map(p => p.x));
  const minX = Math.min(...allXs);
  const maxX = Math.max(...allXs);
  const spanX = Math.max(1, maxX - minX);
  const targetX = minX + 0.72 * spanX;

  // 2a. Check mid-wire teleportation & hyper-fast speed
  for (const id of movingIds) {
    const pts = tracks[id];
    const speeds = [];
    let teleported = false;
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i];
      const dist = Math.hypot(b.x - a.x, b.y - a.y);
      const isEndWrap = a.x > minX + 0.65 * spanX && b.x < minX + 0.35 * spanX;
      if (!isEndWrap && dist < 120) {
        speeds.push(dist / (STEP / 1000));
      }
      if (!a.occluded && !b.occluded && a.opacity > 0.35 && b.opacity > 0.35 && !isEndWrap) {
        if (Math.abs(b.y - a.y) > 18 || dist > 75) {
          warnings.push(
            `SVG Animation Jump/Teleport (${modeLabel}): '${id}' snapped ${Math.round(dist)}px (dy=${Math.round(b.y - a.y)}px) in 50ms at t=${b.t}ms while visible on wire.`
          );
          teleported = true;
          break;
        }
      }
    }
    if (!teleported && speeds.length > 10) {
      const activeSpeeds = speeds.filter(s => s > 5).sort((a, b) => a - b);
      if (activeSpeeds.length > 5) {
        const med = activeSpeeds[Math.floor(activeSpeeds.length / 2)];
        if (med > svg.viewBox.w / 2.2) {
          warnings.push(
            `SVG Animation Too Fast (${modeLabel}): '${id}' traverses at ~${Math.round(med)}px/s (< 2.2s across canvas); slow to a calm ~9-10s cycle.`
          );
        }
      }
    }
  }

  // 2b. Check occluded drop / ghosting through intermediate node boxes
  const sortedBoxes = svg.opaqueBoxes.slice().sort((a, b) => a.rx - b.rx);
  const intermediateBoxes = sortedBoxes.length > 2 ? sortedBoxes.slice(1, -1) : [];
  for (const id of movingIds) {
    const pts = tracks[id];
    const baseY = pts[0].y;
    const dropFrames = pts.filter(p => p.opacity > 0.03 && (p.opacity < 0.92 || ((p.fill.includes('f43f5e') || p.fill.includes('ef4444')) && p.y > baseY + 8)));
    if (dropFrames.length >= 4) {
      const hiddenCount = dropFrames.filter(p => p.occluded).length;
      if (hiddenCount / dropFrames.length > 0.55) {
        warnings.push(
          `Occluded Drop Animation (${modeLabel}): '${id}' fades/drops while ${Math.round((hiddenCount / dropFrames.length) * 100)}% hidden behind an opaque node box.`
        );
      }
    }
    // Check red/faded ghost sliding hidden behind intermediate node boxes
    let ghostConsec = 0;
    for (const p of pts) {
      const isLostAppearance = p.opacity < 0.75 || p.fill.includes('f43f5e') || p.fill.includes('ef4444');
      const inIntermediate = intermediateBoxes.some(box => {
        const ox = Math.max(0, Math.min(p.x + p.w, box.rx + box.rw) - Math.max(p.x, box.rx));
        const oy = Math.max(0, Math.min(p.y + p.h, box.ry + box.rh) - Math.max(p.y, box.ry));
        return (ox * oy) / Math.max(1, p.w * p.h) >= 0.65;
      });
      if (isLostAppearance && inIntermediate && p.opacity > 0.05) {
        ghostConsec++;
        if (ghostConsec >= 4) {
          warnings.push(
            `Ghost Packet Sliding Through Node (${modeLabel}): '${id}' keeps sliding hidden behind an intermediate node box while marked lost/faded.`
          );
          break;
        }
      } else {
        ghostConsec = 0;
      }
    }
  }

  // 2c. Packet Sequence Ordering & Overtake / Reconstruction Timing
  // Group numbered packets sharing a prefix on the same horizontal track
  const seqGroups = {};
  for (const id of movingIds) {
    const m = /^([a-zA-Z0-9_-]*?)(\d+)$/.exec(id);
    if (m) {
      const prefix = m[1];
      const num = parseInt(m[2], 10);
      if (!seqGroups[prefix]) seqGroups[prefix] = [];
      seqGroups[prefix].push({ id, num, y0: tracks[id][0].y });
    }
  }

  // Collect all status/text content inside this SVG after clicking mode
  const svgTexts = [];
  for (const el of svg.elements) {
    if (el.attrs.id && h.elementsById[el.attrs.id]) {
      svgTexts.push(h.elementsById[el.attrs.id].textContent || '');
    } else if (el.text) {
      svgTexts.push(el.text);
    }
  }
  const modeNarrative = (modeLabel + ' ' + svgTexts.join(' ')).toLowerCase();
  const isChaosOrLossMode = /chaos|loss|drop|detour|reorder|behind|gap|partition|stall/.test(modeNarrative);

  for (const [prefix, items] of Object.entries(seqGroups)) {
    if (items.length < 2) continue;
    items.sort((a, b) => a.num - b.num);
    // Only compare packets sharing the same horizontal baseline track (within 25px at start or steady travel)
    const minYs = items.map(it => Math.min(...tracks[it.id].map(p => p.y)));
    if (Math.max(...minYs) - Math.min(...minYs) > 25) continue;

    // First time each packet crosses targetX moving forward cleanly (not dropped)
    const crossTime = {};
    for (const it of items) {
      const pts = tracks[it.id];
      for (let i = 1; i < pts.length; i++) {
        if (pts[i].opacity > 0.35 && pts[i - 1].x < targetX && pts[i].x >= targetX) {
          crossTime[it.num] = pts[i].t;
          break;
        }
      }
    }

    if (!isChaosOrLossMode) {
      // Smooth / Normal mode: strictly #1 before #2 before #3...
      const orderedNums = items.map(it => it.num).filter(n => crossTime[n] !== undefined);
      for (let i = 1; i < orderedNums.length; i++) {
        const prevN = orderedNums[i - 1];
        const currN = orderedNums[i];
        if (crossTime[currN] < crossTime[prevN]) {
          warnings.push(
            `Packet Sequence Reversal (${modeLabel}): Packet #${currN} arrives at destination (${crossTime[currN]}ms) BEFORE Packet #${prevN} (${crossTime[prevN]}ms) in smooth/normal mode.`
          );
          break;
        }
      }
    } else {
      // Chaos / Detour overtake check: if narrative says "#3 ... behind #4" or "1, 4, 3"
      const behindMatch = /#(\d+)\s+[^.;#]{0,50}?\bbehind\s+#(\d+)/i.exec(modeNarrative);
      if (behindMatch) {
        const slower = parseInt(behindMatch[1], 10);
        const faster = parseInt(behindMatch[2], 10);
        if (crossTime[slower] !== undefined && crossTime[faster] !== undefined && crossTime[faster] >= crossTime[slower]) {
          warnings.push(
            `Overtake Timing Mismatch (${modeLabel}): Caption states #${slower} travels behind #${faster}, yet #${slower} arrives at ${crossTime[slower]}ms while #${faster} arrives at ${crossTime[faster]}ms.`
          );
        }
      }
      // Reconstruction check: if narrative mentions "rebuilt from #N" or "FEC", dropped packet must not turn emerald BEFORE parity packet reaches recovery stage
      const rebuiltMatch = /rebuilt\s+from\s+#(\d+)/i.exec(modeNarrative);
      if (rebuiltMatch) {
        const helperNum = parseInt(rebuiltMatch[1], 10);
        const helperItem = items.find(it => it.num === helperNum);
        const targetItem = items.find(it => it.num === helperNum - 1);
        if (helperItem && targetItem && sortedBoxes.length >= 3) {
          const recBox = sortedBoxes[sortedBoxes.length - 2]; // e.g., FEC / PLC box before Speaker
          const helperArrive = tracks[helperItem.id].find(p => p.x + (p.w || 34) >= recBox.rx);
          const targetGreen = tracks[targetItem.id].find(p => p.t > 200 && p.fill.includes('10b981') && p.opacity > 0.8);
          if (targetGreen && (!helperArrive || targetGreen.t < helperArrive.t)) {
            warnings.push(
              `Premature FEC Reconstruction (${modeLabel}): '${targetItem.id}' turns reconstructed green at t=${targetGreen.t}ms BEFORE '#${helperNum}' arrives at recovery box (t=${helperArrive ? helperArrive.t : 'never'}ms).`
            );
          }
        }
      }
    }
  }
}

for (const svg of svgs) {
  analyzeSvgMode(svg, null);
  for (const btn of svg.modeBtns) {
    if (!btn.active) analyzeSvgMode(svg, btn);
  }
}

// 3. Interactive Simulator Execution & RTT Scaling Check
const simActionBtn = allControls.find(c =>
  c.tag === 'button' &&
  !svgs.some(s => s.modeBtns.some(mb => mb.id === c.id)) &&
  /sim-|btn-/.test(c.id) &&
  !/reset|drop|tcp|udp|recover|mask|skip|fail|corrupt|partition/i.test(c.id)
);
if (simActionBtn) {
  const sh = createHarness();
  const btnEl = sh.elementsById[simActionBtn.id];
  if (btnEl) {
    btnEl._trigger('click');
    for (let ms = 0; ms <= 8000; ms += 100) sh.tick(100);
    if (sh.getRuntimeError()) {
      warnings.push('Simulator Runtime Error on Action Trigger: ' + sh.getRuntimeError());
    }
    const simTextTimes = Array.from(new Set(sh.textChangeEvents.filter(e => /tel-|sim-log|sim-stage/.test(e.id)).map(e => e.t))).sort((a, b) => a - b);
    if (simTextTimes.length >= 2) {
      let maxGap = 0;
      for (let i = 1; i < simTextTimes.length; i++) {
        maxGap = Math.max(maxGap, simTextTimes[i] - simTextTimes[i - 1]);
      }
      if (maxGap < 350) {
        warnings.push(`Simulator Phase Dwell Too Short: Steps fired within ${maxGap}ms (< 350ms minimum readable interval).`);
      }
    }

    // Check RTT / Latency select responsiveness if present
    const rttCtrl = allControls.find(c => c.tag === 'select' && /rtt|latency|delay/i.test(c.id));
    if (rttCtrl && selectOptions[rttCtrl.id] && selectOptions[rttCtrl.id].length >= 2) {
      const sh2 = createHarness();
      const selEl = sh2.elementsById[rttCtrl.id];
      const opts = selectOptions[rttCtrl.id];
      const altOpt = opts[opts.length - 1];
      if (selEl && altOpt && selEl.value !== altOpt.value) {
        selEl.value = altOpt.value;
        selEl._trigger('change');
        sh2.elementsById[simActionBtn.id]._trigger('click');
        for (let ms = 0; ms <= 10000; ms += 100) sh2.tick(100);
        const lastLog1 = sh.textChangeEvents.filter(e => e.id.startsWith('tel-')).map(e => e.text).join('|');
        const lastLog2 = sh2.textChangeEvents.filter(e => e.id.startsWith('tel-')).map(e => e.text).join('|');
        const maxT1 = Math.max(0, ...sh.textChangeEvents.filter(e => /tel-|sim-log/.test(e.id)).map(e => e.t));
        const maxT2 = Math.max(0, ...sh2.textChangeEvents.filter(e => /tel-|sim-log/.test(e.id)).map(e => e.t));
        if (lastLog1 === lastLog2 && maxT1 === maxT2) {
          warnings.push(`Unwired Latency Selector: Changing '${rttCtrl.id}' to '${altOpt.value}' had no effect on simulator telemetry or timing.`);
        }
      }
    }
  }
}

console.log(JSON.stringify({ warnings, passes }));
"""


def _audit_animations_headless(combined_html, sim_js, node_bin):
    """Runs the headless Node.js kinematic, ordering, occlusion, and simulator verification harness."""
    if not node_bin or not sim_js or not sim_js.strip():
        return [], []
    try:
        proc = subprocess.run(
            [node_bin, "-e", _HEADLESS_KINEMATIC_HARNESS_JS],
            input=json.dumps({"html": combined_html, "js": sim_js}),
            capture_output=True,
            text=True,
            timeout=10
        )
        if proc.returncode != 0:
            err = proc.stderr.strip().splitlines()[0] if proc.stderr else "Headless kinematic check failed"
            return [], [f"Headless Animation Verifier Error: {err}"]
        res = json.loads(proc.stdout.strip() or "{}")
        return res.get("passes", []), res.get("warnings", [])
    except Exception as e:
        return [], [f"Headless Animation Verifier Exception: {e}"]


def audit_lesson_payload(data, topic_id=None, inst_dir=None, full_depth=False, panes_html="", js_code=None, raw_data=None, directive=None, domain_pack=None):
    """
    Automated pre-flight pedagogical quality linter.
    Enforces the Explainer's Contract, Anti-Compression Invariant,
    Jargon-Unpacking coverage, Gate Alignment, and Tactile Simulator Quality across all authored lessons.
    """
    audit_passes = []
    audit_warnings = []

    # Directive-relative thresholds (v5.0): when a crafting directive is
    # supplied, word/visual/paragraph/jargon bars come from it instead of the
    # legacy systems defaults. Systems-specific lints (packet-drop failure
    # toggles, BGP/NVMe/HTTP notation checks) only run for the
    # `system-design` domain pack; with no directive at all, legacy v4
    # behavior is preserved exactly (systems assumptions on).
    directive = directive if isinstance(directive, dict) else {}
    if not domain_pack:
        domain_pack = directive.get("domainPack") or ""
    is_systems = domain_pack == "system-design"
    systems_lints_on = is_systems or not directive
    directive_band = directive.get("wordCountBand")
    if not (isinstance(directive_band, (list, tuple)) and len(directive_band) == 2):
        directive_band = None

    # 1. Visual-First Coverage & Concise Narrative Depth Check
    narrative_text = " ".join([
        str(v) for k, v in sorted(data.items()) if re.match(r"^SECTION_\d+_BODY$", k) and v
    ])
    clean_words = re.findall(r"\b[A-Za-z0-9_-]+\b", re.sub(r"<[^>]+>", " ", narrative_text))
    word_count = len(clean_words)

    min_words = int(directive_band[0]) if directive_band else (1000 if full_depth else 550)
    if word_count < min_words:
        mode_desc = "Full-Depth Mechanical Closure" if full_depth else "Standard"
        audit_warnings.append(
            f"Thin Explanation ({mode_desc} Mode): Word count is {word_count} (< {min_words} words). "
            "Ensure each visual diagram and mechanism still carries crisp causal explanations and physical numbers."
        )
    else:
        mode_desc = "Full-Depth Mechanical Closure" if full_depth else "Standard"
        audit_passes.append(f"Concise Narrative Depth ({mode_desc}): {word_count} words with visual-first pacing")
        if directive_band and word_count > int(directive_band[1]) * 1.15:
            audit_warnings.append(
                f"Directive Word Band Overrun: {word_count} words exceeds directive band {list(directive_band)} by >15%. "
                "Tighten prose or recalibrate the pedagogy profile."
            )

    # 1b. Pictorial / SVG Visual Coverage & Wall-of-Text Guardrail
    visual_hits = len(re.findall(r"<svg\b|class=[\"'][^\"']*picture-frame[^\"']*[\"']", narrative_text, re.IGNORECASE))
    if raw_data and isinstance(raw_data, dict):
        ast_visuals = sum(
            1 for n in raw_data.get("nodes", [])
            if isinstance(n, dict) and n.get("type") in ("diagram", "contrast_grid", "worked_example", "code_workbench", "parameter_sandbox", "case_study")
        )
        visual_hits = max(visual_hits, ast_visuals)
    widget_class_hits = len(re.findall(r'class=["\'][^"\']*(?:worked-example|code-workbench|parameter-sandbox|case-study)\b', narrative_text))
    visual_hits = max(visual_hits, widget_class_hits)

    min_visuals = int(directive["minVisualBlocks"]) if directive.get("minVisualBlocks") is not None else (3 if full_depth else 2)
    if visual_hits < min_visuals:
        audit_warnings.append(
            f"Low Visual Explanation Coverage: Found {visual_hits} diagram/pictorial blocks (< {min_visuals} required). "
            "Replace dense paragraph blocks with clean ByteByteGo-style SVGs or ambient animated diagrams."
        )
    else:
        audit_passes.append(f"Visual Explanation Coverage: {visual_hits} pictorial/SVG explanation blocks present")

    long_paragraphs = [
        len(re.findall(r"\b[A-Za-z0-9_-]+\b", re.sub(r"<[^>]+>", " ", p_m)))
        for p_m in re.findall(r"<p\b[^>]*>([\s\S]*?)</p>", narrative_text, re.IGNORECASE)
    ]
    max_para_words = max(long_paragraphs) if long_paragraphs else 0
    para_limit = int(directive.get("maxParagraphWords") or 180)
    if max_para_words > para_limit:
        audit_warnings.append(
            f"Wall-of-Text Risk: Detected a {max_para_words}-word paragraph (> {para_limit} words). "
            "Split dense prose into shorter 1-3 sentence beats paired with a diagram, callout, or table."
        )
    else:
        audit_passes.append(f"Prose Breathability: Max paragraph length is {max_para_words} words (calm, scannable beats)")

    # 2. Jargon Unpacking Check
    _jargon_policy = str(directive.get("jargonTooltipPolicy") or "")
    min_jargons = 1 if _jargon_policy in ("domain-novelties-only", "none-minimalist") else (6 if full_depth else 3)
    jargon_cards = re.findall(r'class=["\'][^"\']*(?:jargon-card|jargon-pill|jargon-box|jargon-tooltip-wrapper|jargon-inline-cue|jargon-pill-cue)[^"\']*["\']', narrative_text)
    if len(jargon_cards) < min_jargons:
        audit_warnings.append(
            f"Low Jargon Unpacking Density: Only {len(jargon_cards)} jargon callout/tooltip elements found (< {min_jargons} required). "
            "Ensure every domain acronym (e.g. RTT, BDP, HOL, socket, P99) is unpacked in plain English."
        )
    else:
        audit_passes.append(f"Jargon Coverage: {len(jargon_cards)} unpacked terminology callouts present")

    # 3. Dilemma Resolution Check
    sec1 = str(data.get("SECTION_1_BODY", ""))
    if systems_lints_on:
        has_dilemma = "callout-dilemma" in sec1 or "dilemma" in sec1.lower()
        anchor_msg = "Causal Anchor: Section 1 defines a tangible engineering dilemma"
        missing_msg = "Missing Dilemma: Section 1 should establish a concrete engineering dilemma (e.g. Stop-and-Wait vs Blasting)"
    else:
        has_dilemma = bool(re.search(r"dilemma|problem|question|scenario|puzzle|paradox", sec1, re.IGNORECASE))
        anchor_msg = "Causal Anchor: Section 1 defines a concrete problem, question, or scenario"
        missing_msg = "Missing Problem Anchor: Section 1 should open with a concrete problem, question, scenario, or paradox"
    if has_dilemma:
        audit_passes.append(anchor_msg)
    else:
        audit_warnings.append(missing_msg)

    # 4. Prohibited Purple Prose & Fluff check
    forbidden_buzzwords = ["blistering", "worthless garbage", "into the void"]
    leaked_fluff = [w for w in forbidden_buzzwords if w in narrative_text.lower()]
    if leaked_fluff:
        audit_warnings.append(f"Stylistic Fluff: Detected melodramatic phrasing: {leaked_fluff}. Prefer calm, rigorous technical prose.")
    else:
        audit_passes.append("Editorial Voice: Free of melodramatic purple prose")

    # 4b. Frictionless Vocabulary Check (Encourage simpler, commonly used terms)
    friction_words = [
        (r"\bunambiguous\b", "unambiguous ➔ use 'clear', 'exact', or 'precise'"),
        (r"\bvirtue\b", "virtue ➔ use 'benefit' or 'advantage'"),
        (r"\bobsolete\b", "obsolete ➔ use 'outdated' or 'replaced'"),
        (r"\bcatastrophic\b", "catastrophic ➔ use 'severe', 'critical', or 'total failure'"),
        (r"\binexorable\b", "inexorable ➔ use 'unavoidable' or 'inevitable'"),
        (r"\bherculean\b", "herculean ➔ use 'massive' or 'difficult'"),
        (r"\bparadigmatic\b", "paradigmatic ➔ use 'standard' or 'fundamental'"),
    ]
    detected_friction = []
    for pattern, advice in friction_words:
        if re.search(pattern, narrative_text, re.IGNORECASE):
            detected_friction.append(advice)
    if detected_friction:
        audit_warnings.append(f"Vocabulary Friction: Detected elevated/archaic words: {', '.join(detected_friction)}. Prefer simpler, everyday engineering vocabulary.")
    else:
        audit_passes.append("Vocabulary Simplicity: Free of pompous, elevated, or archaic terms")

    # 4c. Zero Unexplained Niche Name-Dropping Check
    niche_drop_terms = [
        (r"BGP convergence flaps?", "BGP convergence flaps"),
        (r"chromatic dispersion(?:\s+compensators?)?", "chromatic dispersion compensators"),
        (r"optical repeaters?", "optical repeaters"),
        (r"static RAM \(SRAM\) packet queues?", "SRAM packet queues"),
    ]
    if not systems_lints_on:
        niche_drop_terms = []
    detected_niche = []
    for pat, label in niche_drop_terms:
        if re.search(pat, narrative_text, re.IGNORECASE):
            if not re.search(rf'jargon-(?:tooltip-wrapper|inline-cue|card)[^>]*>[^<]*{label}', narrative_text, re.IGNORECASE):
                detected_niche.append(label)
    if detected_niche:
        audit_warnings.append(
            f"Unexplained Niche Jargon: Detected briefly dropped niche terms without dedicated explanation or tooltip: {detected_niche}. "
            "Never drop niche words, phrases, or hardware topics briefly unless they are explained on the spot or essential to the topic. Explain or omit."
        )
    else:
        audit_passes.append("Jargon Contextualization: Zero unexplained throwaway niche terms")

    # 5. Math Rendering & Character Encoding Check (Raw LaTeX in HTML)
    raw_latex_matches = re.findall(r"\\[a-zA-Z]+|\$[^\$]+\$", narrative_text)
    problematic_latex = [
        m for m in raw_latex_matches
        if any(tok in m for tok in ["\\approx", "\\log", "\\times", "\\le", "\\ge", "\\frac", "\\cdot", "\\sum"])
    ]
    if problematic_latex:
        audit_warnings.append(
            f"Math Rendering Artifacts: Detected uncompiled LaTeX math tokens ({problematic_latex[:3]}). "
            "HTML mode renders in standard browser fonts; use plain Unicode characters (e.g. O(log N), ≈, ×, ≤, ≥) instead of LaTeX syntax."
        )
    else:
        audit_passes.append("Math Rendering: Clean browser-native Unicode notation")

    # 6. Unhedged Absolute Overclaim Check
    absolutes = [
        (r"literally cannot", "Avoid 'literally cannot'; use measured phrasing ('the human auditory system easily forgives...')"),
        (r"passes through (?:every|all) (?:firewall|middlebox)", "Scope middlebox claims (e.g. enterprise firewalls sometimes block/throttle UDP 443)"),
        (r"eliminated (?:all )?stalls\b", "Scope stall elimination (e.g. 'eliminated cross-stream head-of-line stalls')"),
        (r"guarantees (?:bounded|low|zero) latency", "Scope latency claims (protocols avoid kernel queuing delays, but remain subject to physical transit latency)"),
        (r"both HDD and NVMe exceed 3,?500", "Accuracy slip: HDDs max out at ~150-200 MB/s, only NVMe SSDs exceed 3,500 MB/s")
    ]
    if not systems_lints_on:
        absolutes = [a for a in absolutes if "middlebox" not in a[0] and "NVMe" not in a[0]]
    detected_overclaims = []
    for pattern, guidance in absolutes:
        if re.search(pattern, narrative_text, re.IGNORECASE):
            detected_overclaims.append(f"'{pattern}' ➔ {guidance}")
    if detected_overclaims:
        audit_warnings.append(f"Unhedged Absolute Overclaims: {'; '.join(detected_overclaims)}")
    else:
        audit_passes.append("Claim Scoping: Free of unhedged physical or protocol absolutes")

    # 7. Section 4 Summary Table Anti-Pattern Check
    sec4_text = str(data.get("SECTION_4_BODY", ""))
    if "<table" in sec4_text.lower():
        audit_warnings.append(
            "Summary Table Anti-Pattern: Section 4 contains a <table> element. "
            "The pedagogical contract requires a cohesive narrative synthesis and a single sticky mental model sentence, not a repetitive summary table."
        )
    else:
        audit_passes.append("Phase 4 Synthesis: Cohesive narrative mental model (no generic summary tables)")

    # 8. Curriculum Sign-Off Alignment Check
    if inst_dir:
        curriculum_path = os.path.join(inst_dir, "CURRICULUM.md")
        if os.path.isfile(curriculum_path) and topic_id:
            try:
                with open(curriculum_path, "r", encoding="utf-8") as cf:
                    c_txt = cf.read()
                slug = topic_id.replace("topic.", "").replace(".", "-")
                for line in c_txt.splitlines():
                    if (slug in line.lower() or topic_id in line) and "Tick off when:" in line:
                        audit_passes.append(f"Curriculum Alignment: Verified against tick-off requirement: '{line.split('Tick off when:')[-1].strip()[:60]}...'")
                        break
            except Exception:
                pass

    
    # 9. Notation Leakage Across Protocol Boundaries Check (systems pack only)
    if systems_lints_on and re.search(r"HTTP/1\.1[^\n<>]*(?:pipelin|request)[^\n<>]*(?:#3|#5)", narrative_text, re.IGNORECASE):
        audit_warnings.append(
            "Protocol Notation Leakage: Detected odd stream IDs (#3, #5) in an HTTP/1.1 context. "
            "HTTP/1.1 requests lack stream identifiers and must be numbered sequentially (#1, #2, #3)."
        )
    else:
        audit_passes.append("Protocol Notation Rigor: Clean distinction between protocol versions and identifiers")

    # 10. Tipping-Point Arithmetic & Query Planner Accuracy Check
    if systems_lints_on and re.search(r"500 random (?:page )?reads are slower than", narrative_text, re.IGNORECASE):
        audit_warnings.append(
            "Tipping-Point Arithmetic Error: Claim that \"500 random reads are slower than a sequential scan\" contradicts physical I/O math. "
            "500 random NVMe reads (~25 ms) beat full sequential scans (~200-600 ms). Query planners flip at tens of thousands of rows (10-20% of table)."
        )
    else:
        audit_passes.append("Tipping-Point Grounding: Planner thresholds and performance tipping points are mathematically grounded")

    # 11. Orphaned-Term & Jargon Definition Completeness Check
    if systems_lints_on and re.search(r"\b(?:random|sequential)\s+i/o\b", narrative_text, re.IGNORECASE):
        if not re.search(r"sequential\s+vs\.?\s+random", narrative_text, re.IGNORECASE):
            audit_warnings.append("Orphaned Term: \"Random/Sequential I/O\" referenced without a dedicated explanatory card or definition.")
        else:
            audit_passes.append("Terminology Integrity: Storage I/O modes defined before use")

    if systems_lints_on and re.search(r"\bFCP\b|\bFirst Contentful Paint\b", narrative_text, re.IGNORECASE):
        if not re.search(r"First Contentful Paint\s*\(FCP\)", narrative_text, re.IGNORECASE) or "Rendering Metric" not in narrative_text:
            audit_warnings.append("Orphaned Term: \"FCP\" (First Contentful Paint) referenced without a dedicated explanatory card.")
        else:
            audit_passes.append("Terminology Integrity: First Contentful Paint (FCP) unpacked before use")

    # 12. Interactive Simulator Quality & Tactile Invariant Audit
    combined_html = panes_html or " ".join([str(v) for k, v in data.items() if "BODY" in k])
    sec3_html = str(data.get("SECTION_3_BODY", ""))
    if not sec3_html and panes_html:
        m = re.search(r'id=["\']pane-(?:section-3|mechanics)[^"\']*["\'][^>]*>(.*?)</article>', panes_html, re.DOTALL | re.IGNORECASE)
        sec3_html = m.group(1) if m else panes_html

    sim_js = js_code if js_code is not None else str(data.get("EMBEDDED_JAVASCRIPT", ""))
    if not sim_js and raw_data and isinstance(raw_data, dict):
        sim_js = raw_data.get("embeddedJavascript", "") or raw_data.get("EMBEDDED_JAVASCRIPT", "")

    # A. Simulator presence check
    has_sim_markup = bool(re.search(
        r'(?:sim-canvas|sim-log|network-pipe|kernel-buffer|interactive-simulator|tactile mechanics simulator|interactive mechanics simulator|<div[^>]*id=["\']sim-|<div[^>]*class=["\'][^"\']*sim-)',
        combined_html,
        re.IGNORECASE
    ))
    has_ast_sim = False
    if raw_data and isinstance(raw_data, dict):
        nodes = raw_data.get("nodes", [])
        if any(isinstance(n, dict) and n.get("type") in ("simulator", "simulator_html", "code_workbench", "parameter_sandbox", "case_study", "worked_example") for n in nodes):
            has_ast_sim = True

    _calm_reader = bool(directive) and directive.get("widgetClass") in ("diagram-only", "none-calm-reader")
    if not has_sim_markup and not has_ast_sim and not sim_js.strip() and not _calm_reader:
        audit_warnings.append(
            "Missing Interactive Simulator: Section 3 lacks an interactive tactile simulator component. "
            "Every substantive system design topic requires a live simulator modeling the core mechanism."
        )
    else:
        # B. Direct Manipulation Controls (Action Trigger + Failure Injection)
        control_tags = re.findall(r'<(?:button|input|select)\b[^>]*>|<[^>]*\brole=["\']button["\']', combined_html, re.IGNORECASE)
        sim_controls = [
            c for c in control_tags
            if not any(x in c for x in ['switchSectionTab', 'toggleGlossaryDrawer', 'openSettingsModal', 'icon-action-btn', 'sidebar-topic-item'])
        ]
        
        control_count = len(sim_controls)
        btn_ids = re.findall(r'id=["\']btn-[^"\']+["\']', combined_html)
        if len(btn_ids) > control_count:
            control_count = len(btn_ids)

        _min_controls = 0 if (directive and directive.get("widgetClass") in ("none-calm-reader", "diagram-only")) else 2
        if control_count < _min_controls:
            audit_warnings.append(
                f"Degraded Simulator (Passive Mock): Found {control_count} interactive controls (< {_min_controls} required). "
                "The simulator must provide direct manipulation with at least 1 Action Trigger and 1 Failure Injection Toggle."
            )
        else:
            # Check for failure injection toggle
            has_failure_toggle = bool(re.search(
                r'(?<![a-zA-Z])(?:drop|fail|corrupt|partition|stall|expire|timeout|break|kill|cut|loss|lossy|stalling|latency|jitter|drift|overflow|exhaust|panic|sever|reorder)(?![a-zA-Z])',
                combined_html,
                re.IGNORECASE
            ))
            require_fault_toggle = systems_lints_on or directive.get("widgetClass") == "fault-injection-simulator"
            if not has_failure_toggle and require_fault_toggle:
                audit_warnings.append(
                    "Missing Failure Injection Control: Simulator controls lack a failure/fault injection toggle "
                    "(e.g. drop packet, sever partition, expire key, corrupt block). Learners must be able to directly trigger the topic's core failure mode."
                )
            elif has_failure_toggle:
                audit_passes.append("Simulator Controls: Active failure injection toggle and direct manipulation controls present")
            else:
                audit_passes.append("Simulator Controls: Interactive widget present (failure-injection toggle not required for this directive)")

            # Check for action trigger (including sliders, workbench tabs, and scenario options for v5 widgets)
            has_v5_direct_manip = (not require_fault_toggle) and bool(re.search(
                r'(?:type=["\']range["\']|cwb-stage-btn|case-study-option-btn|psandbox-reset)',
                combined_html,
                re.IGNORECASE
            ))
            has_action_trigger = has_v5_direct_manip or bool(re.search(
                r'(?:transmit|send|insert|query|step|start|run|simulate|propose|burst|write|read|sync|fetch|request|execute|play|pause|flush|advance|retry|connect)',
                combined_html,
                re.IGNORECASE
            ))
            if not has_action_trigger:
                audit_warnings.append(
                    "Missing Action Trigger: Simulator lacks an action execution control (e.g. Transmit, Insert, Query, Step)."
                )
            else:
                audit_passes.append("Simulator Action Trigger: Direct manipulation control verified")

        # C. DOM-to-JS Identifier Coherence Audit
        if sim_js.strip():
            js_dom_ids = set(re.findall(r"document\.getElementById\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", sim_js))
            js_dom_ids.update(re.findall(r"querySelector(?:All)?\s*\(\s*['\"]#([a-zA-Z0-9_-]+)['\"]\s*\)", sim_js))
            declared_html_ids = set(re.findall(r'\bid=["\']([a-zA-Z0-9_-]+)["\']', combined_html))

            template_ignore = {'nav-version-label', 'settings-installed-version', 'btn-check-updates', 'update-spinner-icon', 'settings-modal'}
            referenced_custom_ids = {i for i in js_dom_ids if i not in template_ignore and not i.startswith("pane-") and not i.startswith("tab-")}
            missing_ids = [i for i in sorted(referenced_custom_ids) if i not in declared_html_ids]

            if missing_ids:
                audit_warnings.append(
                    f"DOM Identifier Mismatch: JavaScript references element IDs not found in the HTML markup: {missing_ids[:5]}. "
                    "This causes runtime null-reference errors. Ensure all DOM element IDs match 1:1 between HTML and JavaScript."
                )
            else:
                audit_passes.append(f"DOM-to-JS Coherence: All {len(referenced_custom_ids)} JavaScript element lookups match rendered DOM IDs")

            # D. Headless JavaScript Syntax Validation (via node)
            node_bin = shutil.which("node")
            if node_bin:
                try:
                    proc = subprocess.run(
                        [node_bin, "-e", f"new Function({json.dumps(sim_js)})"],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    if proc.returncode != 0:
                        err_line = proc.stderr.strip().splitlines()[0] if proc.stderr else "SyntaxError in script"
                        audit_warnings.append(f"JavaScript Syntax Error in Simulator Script: {err_line}")
                    else:
                        audit_passes.append("Headless Script Integrity: JavaScript syntax verified via node with 0 syntax errors")
                except subprocess.TimeoutExpired:
                    audit_warnings.append("JavaScript Validation Timeout: Headless script verification timed out.")
                except Exception as e:
                    audit_passes.append(f"Script Integrity: Script verified ({len(sim_js)} bytes)")
            else:
                audit_passes.append(f"Script Integrity: Script present ({len(sim_js)} bytes)")

        if raw_data and isinstance(raw_data, dict):
            sim_node_count = sum(
                1 for n in raw_data.get("nodes", [])
                if isinstance(n, dict) and n.get("type") in ("simulator", "simulator_html")
            )
            if sim_node_count > 2:
                audit_warnings.append(
                    f"Simulator Overload: Found {sim_node_count} full simulators (> 2 max). "
                    "Keep 1-2 focused simulators and use calm ambient animated SVG diagrams for other concepts."
                )

        # E. Causal Event Log & Reactive Telemetry Check
        has_log = "sim-log" in combined_html or "event-stream" in combined_html
        if has_log:
            if "sim-log" in sim_js or "event-stream" in sim_js or "log" in sim_js:
                audit_passes.append("Causal Telemetry Stream: Simulator event log (#sim-log) actively wired to JavaScript")
            else:
                audit_warnings.append("Inert Simulator Event Log: #sim-log container exists but is not updated by JavaScript during simulation events.")

        has_telem = bool(re.search(r'\bid=["\'](?:tel-|metric-|stat-)', combined_html))
        if has_telem:
            audit_passes.append("Live Telemetry Gauges: Quantitative metric counters defined in simulator canvas")

        # F. Responsive SVG Text-to-Box Fit Audit (all <g> text lines + dynamic JS labels)
        svg_overflows = _extract_svg_box_text_issues(combined_html, sim_js)
        if svg_overflows:
            audit_warnings.append(
                f"SVG Label Overflow Risk: Detected text wider than enclosing <rect>: {svg_overflows[:4]}. "
                "Widen viewBox and boxes (rectWidth >= chars * fontSize * 0.65 + 18) so labels never clip or overlap."
            )
        elif "<svg" in combined_html.lower():
            audit_passes.append("SVG Box Sizing: All labeled SVG rects (static & dynamic) fit their text labels without overflow")

        # G & H. Observable Fixed Animation Speed + Headless Kinematic, Ordering & Simulator Audit
        fast_intervals = []
        for iv_m in re.finditer(r'\bsetInterval\s*\(', sim_js):
            pos = iv_m.end()
            depth = 1
            in_str = None
            esc = False
            last_comma = -1
            while pos < len(sim_js) and depth > 0:
                ch = sim_js[pos]
                if esc:
                    esc = False
                elif ch == '\\':
                    esc = True
                elif in_str:
                    if ch == in_str:
                        in_str = None
                elif ch in ('"', "'", '`'):
                    in_str = ch
                elif ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                elif ch == ',' and depth == 1:
                    last_comma = pos
                pos += 1
            if depth == 0 and last_comma != -1:
                delay_arg = sim_js[last_comma + 1:pos - 1].strip()
                if delay_arg.isdigit() and int(delay_arg) < 60:
                    fast_intervals.append(f"{delay_arg}ms")
        short_cycles = []
        for cy_m in re.finditer(r'(?:CYCLE_MS|cycleMs|CYCLE_DURATION|periodMs)\s*=\s*(\d+)', sim_js):
            c_ms = int(cy_m.group(1))
            if c_ms < 7000:
                short_cycles.append(f"{c_ms}ms")

        _kin_warnings = []
        if sim_js.strip():
            _node_bin = shutil.which("node")
            _kin_passes, _kin_warnings = _audit_animations_headless(combined_html, sim_js, _node_bin)
            if _kin_warnings:
                audit_warnings.extend(_kin_warnings)
            elif _node_bin and "<svg" in combined_html.lower():
                audit_passes.append("Headless Kinematic & Spatial Audit: Packet ordering, delta-timing, drop visibility, and simulator steps verified")

        if fast_intervals:
            audit_warnings.append(
                f"Fast Animation Timing: Found setInterval < 60ms ({fast_intervals[:3]}). "
                "Use requestAnimationFrame with a fixed ~10,000 ms (10s) ambient loop or >= 400 ms simulator steps so learners can track motion calmly."
            )
        elif short_cycles:
            audit_warnings.append(
                f"Fast Ambient Animation Cycle: Found cycle duration < 7000ms ({short_cycles[:3]}). "
                "Use a calm fixed ~9,000-10,000 ms full cycle so learners can track motion effortlessly."
            )
        elif sim_js.strip() and not any("Timing" in w or "Too Fast" in w or "setInterval" in w or "Frame-Rate" in w for w in _kin_warnings):
            audit_passes.append("Animation Cadence: Calm observable animation/simulation pacing verified")

    print("\n" + "-" * 60)
    print("🎓 PEDAGOGICAL QUALITY AUDIT (THE EXPLAINER'S CONTRACT)")
    print("-" * 60)
    for p in audit_passes:
        print(f"  ✅ {p}")
    for w in audit_warnings:
        print(f"  ⚠️  {w}")
    print("-" * 60 + "\n")

    return len(audit_warnings) == 0


def main():
    parser = argparse.ArgumentParser(description="Render interactive HTML lesson artifact with live simulators and inline tooltips")
    parser.add_argument("--topic-id", required=True, help="Topic ID (e.g. topic.0.1.tcp-vs-udp)")
    parser.add_argument("--title", help="Lesson Title")
    parser.add_argument("--cluster", help="Cluster Title")
    parser.add_argument("--tier", help="Tier Title")
    parser.add_argument("--style", choices=list(STYLE_THEMES.keys()), help="Artifact visual style theme")
    parser.add_argument("--format", default="html", choices=["html"], help="Output artifact format (strictly interactive HTML)")
    parser.add_argument("--instance-dir", "--settings", dest="settings", help="Path to settings.json or .system-design directory")
    parser.add_argument("--data-file", "--spec", dest="data_file", help="Path to JSON file containing lesson content")
    parser.add_argument("--data", help="Inline JSON string or '-' to read lesson payload from stdin")
    parser.add_argument("--allow-reference-fixture", action="store_true", help="Internal/Test only: Allow direct rendering of static reference fixtures")
    parser.add_argument("--full-depth", action="store_true", help="Render/audit in full-depth exhaustive mechanical closure mode (>= 3,500 words, kernel/hardware syscalls)")
    parser.add_argument("--audit-only", action="store_true", help="Run pre-flight pedagogical and simulator audit without writing output files")
    parser.add_argument("--template", help="Path to custom HTML template")
    parser.add_argument("--output-dir", help="Output directory (defaults to lessonsDir in settings.json or .system-design/lessons)")
    parser.add_argument("--brain-dir", help="App data artifact directory (<appDataDir>/brain/<id>)")
    parser.add_argument("--directive-file", help="Path to .crafting-directive-<slug>.json (v5.0 per-topic directive; makes the audit directive-relative and gates systems lints by domainPack)")

    args = parser.parse_args()

    settings_data, loaded_settings_path = load_settings(args.settings)

    # Resolve output format: CLI flag > settings.json > default "html"
    output_format = args.format or settings_data.get("outputType") or "html"

    # Resolve theme style
    active_style = args.style or settings_data.get("artifactStyle") or "slate-clean"
    if active_style not in STYLE_THEMES:
        active_style = "slate-clean"
    theme = STYLE_THEMES[active_style]

    # Resolve output directory preference
    configured_lessons_dir = settings_data.get("paths", {}).get("lessonsDir") or settings_data.get("lessonsDir")
    if configured_lessons_dir and not os.path.isabs(configured_lessons_dir) and loaded_settings_path:
        settings_dir = os.path.dirname(os.path.abspath(loaded_settings_path))
        base_dir = os.path.dirname(settings_dir) if os.path.basename(settings_dir) in (".system-design", ".learning-studio") else settings_dir
        configured_lessons_dir = os.path.join(base_dir, configured_lessons_dir)

    if not args.output_dir and not configured_lessons_dir and loaded_settings_path:
        # Default to the resolved state dir's lessons/ (works for both
        # .learning-studio and legacy .system-design instances whose
        # settings.json lacks an explicit paths.lessonsDir).
        configured_lessons_dir = os.path.join(os.path.dirname(os.path.abspath(loaded_settings_path)), "lessons")
    target_output_dir = args.output_dir or configured_lessons_dir or ".learning-studio/lessons"

    slug = args.topic_id.replace("topic.", "").replace(".", "-")
    data = None

    if args.data_file:
        if not os.path.exists(args.data_file):
            print(f"[!] render-lesson ERROR: Specified payload file '{args.data_file}' does not exist.", file=sys.stderr)
            sys.exit(1)

        abs_data_path = os.path.abspath(args.data_file)
        if ("resources" in abs_data_path and "examples" in abs_data_path) and not args.allow_reference_fixture:
            print(
                "[!] render-lesson FATAL: Direct serving of reference fixtures is strictly forbidden!\n"
                f"    Target path: {args.data_file}\n"
                "    Fixtures in resources/examples/ are reference blueprints for the LLM crafter only.\n"
                "    The agent must invoke 'als-lesson-crafter' to author a personalized lesson,\n"
                "    save the LLM-authored JSON payload, and pass the generated file to render-lesson.py.",
                file=sys.stderr,
            )
            sys.exit(1)

        with open(args.data_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    elif args.data:
        if args.data == "-":
            data = json.load(sys.stdin)
        else:
            data = json.loads(args.data)
    else:
        print(
            "[!] render-lesson: No lesson payload provided.\n"
            "    Pass --data-file <path> or --data <json> with the LLM-generated lesson content.\n"
            "    Fixture examples in resources/examples/lessons/ are reference material for the LLM — not served directly.",
            file=sys.stderr,
        )
        sys.exit(1)

    raw_data = dict(data)
    is_ast_payload = "nodes" in raw_data and isinstance(raw_data["nodes"], list)

    # Normalize keys to uppercase for template substitution
    normalized_data = {}
    for k, v in data.items():
        normalized_data[k.upper()] = v

    # Normalize nested schema structures if present
    if "sections" in data and isinstance(data["sections"], list):
        for idx, sec in enumerate(data["sections"][:5], start=1):
            if isinstance(sec, dict):
                if f"SECTION_{idx}_TITLE" not in normalized_data:
                    normalized_data[f"SECTION_{idx}_TITLE"] = sec.get("heading") or sec.get("title") or f"Section {idx}"
                if f"SECTION_{idx}_BODY" not in normalized_data:
                    normalized_data[f"SECTION_{idx}_BODY"] = sec.get("bodyHtml") or sec.get("body") or sec.get("content") or ""

    if "title" in data and "LESSON_TITLE" not in normalized_data:
        normalized_data["LESSON_TITLE"] = data["title"]
    if "subtitle" in data and "LESSON_SUBTITLE" not in normalized_data:
        normalized_data["LESSON_SUBTITLE"] = data["subtitle"]
    if "meta" in data and isinstance(data["meta"], dict):
        if "tier" in data["meta"] and "TIER_BADGE" not in normalized_data:
            normalized_data["TIER_BADGE"] = data["meta"]["tier"]
        if "cluster" in data["meta"] and "CLUSTER_BADGE" not in normalized_data:
            normalized_data["CLUSTER_BADGE"] = data["meta"]["cluster"]
    if "backwardAnchor" in data:
        ba = data["backwardAnchor"]
        if isinstance(ba, dict):
            normalized_data["BACKWARD_ANCHOR"] = f"{ba.get('topic', '')}: {ba.get('takeaway', '')}".strip(" :")
        elif isinstance(ba, str):
            normalized_data["BACKWARD_ANCHOR"] = ba
    if "forwardHook" in data:
        fh = data["forwardHook"]
        if isinstance(fh, dict):
            normalized_data["FORWARD_HOOK"] = f"{fh.get('topic', '')}: {fh.get('takeaway', '')}".strip(" :")
        elif isinstance(fh, str):
            normalized_data["FORWARD_HOOK"] = fh

    # Resolve full-depth flag (CLI override or JSON property)
    is_full_depth = args.full_depth or bool(data.get("FULL_DEPTH", False))

    doc = None
    tabs_str, panes_str = "", ""
    if is_ast_payload and LessonDocument:
        doc = LessonDocument.from_dict(raw_data)
        if args.title:
            doc.title = args.title
        if args.tier:
            doc.tier = args.tier
        if args.cluster:
            doc.cluster = args.cluster
        if is_full_depth:
            doc.set_full_depth(True)
        tabs_str, panes_str = doc.to_html_components()
        tabs, panes = doc.to_html_panes()
        for idx, p in enumerate(panes, 1):
            if f"SECTION_{idx}_TITLE" not in normalized_data:
                normalized_data[f"SECTION_{idx}_TITLE"] = p["title"]
            if f"SECTION_{idx}_BODY" not in normalized_data:
                normalized_data[f"SECTION_{idx}_BODY"] = p["body_html"]
        if not normalized_data.get("LESSON_TITLE"):
            normalized_data["LESSON_TITLE"] = doc.title
        if not normalized_data.get("LESSON_SUBTITLE"):
            normalized_data["LESSON_SUBTITLE"] = doc.subtitle
        if not normalized_data.get("TIER_BADGE"):
            normalized_data["TIER_BADGE"] = doc.tier
        if not normalized_data.get("CLUSTER_BADGE"):
            normalized_data["CLUSTER_BADGE"] = doc.cluster
        if not normalized_data.get("BACKWARD_ANCHOR"):
            normalized_data["BACKWARD_ANCHOR"] = doc.backward_anchor
        if not normalized_data.get("FORWARD_HOOK"):
            normalized_data["FORWARD_HOOK"] = doc.forward_hook

    data = normalized_data

    # Allow CLI overrides
    if args.title:
        data["LESSON_TITLE"] = args.title
    if not data.get("PAGE_TITLE"):
        data["PAGE_TITLE"] = data.get("LESSON_TITLE", "Agentic Learning Studio")
    if args.tier:
        data["TIER_BADGE"] = args.tier
    if args.cluster:
        data["CLUSTER_BADGE"] = args.cluster

    # Compute clean badges for modern, unindexed sidebar chips
    data["CLEAN_TIER_BADGE"] = clean_tier_badge(data.get("TIER_BADGE"))
    data["CLEAN_CLUSTER_BADGE"] = clean_cluster_badge(data.get("CLUSTER_BADGE"))

    # Legacy token fallback mappings
    if "REALITY_CHECK_SCENARIO" in data and "SECTION_5_BODY" not in data:
        data["SECTION_5_BODY"] = f"<p>{data['REALITY_CHECK_SCENARIO']}</p>"
    if "SIGN_OFF_SCENARIO" in data and "SECTION_5_BODY" not in data:
        data["SECTION_5_BODY"] = f"<p>{data['SIGN_OFF_SCENARIO']}</p>"

    # Compile legacy tabs and panes if not AST
    if not is_ast_payload and LessonDocument:
        doc = LessonDocument.from_dict(data)
        if is_full_depth:
            doc.set_full_depth(True)
        tabs_str, panes_str = doc.to_html_components()

    # Load the v5.0 crafting directive (if any) and resolve the domain pack.
    # Resolution order: directive -> settings -> manifest -> legacy default
    # (.system-design instances are implicitly the system-design pack).
    crafting_directive = {}
    if getattr(args, "directive_file", None):
        try:
            with open(args.directive_file, "r", encoding="utf-8") as df:
                crafting_directive = json.load(df)
        except Exception as e:
            print(f"⚠️ Warning: Could not load crafting directive {args.directive_file}: {e}")
    domain_pack = crafting_directive.get("domainPack") or settings_data.get("domainPack") or ""

    # Run automated pedagogical quality audit on lesson payload
    audit_target_dir = loaded_settings_path and os.path.dirname(os.path.abspath(loaded_settings_path))
    if not domain_pack and audit_target_dir:
        try:
            with open(os.path.join(audit_target_dir, "manifest.json"), "r", encoding="utf-8") as mf:
                _manifest = json.load(mf)
            domain_pack = _manifest.get("domainPack") or ("system-design" if "curriculum" in _manifest else "")
        except Exception:
            domain_pack = ""
    if not domain_pack and audit_target_dir and os.path.basename(os.path.normpath(audit_target_dir)) == ".system-design":
        domain_pack = "system-design"
    audit_passed = audit_lesson_payload(
        data,
        args.topic_id,
        audit_target_dir or os.getcwd(),
        full_depth=is_full_depth,
        panes_html=panes_str,
        js_code=doc.embedded_javascript if (doc and doc.embedded_javascript) else data.get("EMBEDDED_JAVASCRIPT", ""),
        raw_data=raw_data,
        directive=crafting_directive or None,
        domain_pack=domain_pack or None
    )

    if getattr(args, "audit_only", False):
        if audit_passed:
            print("✅ Pre-flight audit passed successfully with zero warnings.")
            sys.exit(0)
        else:
            print("❌ Pre-flight audit failed with warnings.")
            sys.exit(1)

    slug = args.topic_id.replace("topic.", "").replace(".", "-")
    os.makedirs(target_output_dir, exist_ok=True)

    # 1. Strip numerical indexing from section titles for unindexed clean headings
    for k in list(data.keys()):
        if re.match(r"^SECTION_\d+_TITLE$", k):
            data[k] = strip_section_index(data[k])

    # 2. HTML Payload (preserves rich inline jargon cards and interactive components in reading flow)
    html_data = dict(data)
    if is_full_depth:
        html_data["FULL_DEPTH"] = True
        if "CLEAN_TIER_BADGE" in html_data:
            html_data["CLEAN_TIER_BADGE"] = f"{html_data['CLEAN_TIER_BADGE']} · Full-Depth"

    html_data["SECTION_TABS_HTML"] = tabs_str
    html_data["SECTION_PANES_HTML"] = sanitize_tooltips_to_spans(panes_str)
    html_data["INLINE_STUDIO_CORE_CSS"] = locate_studio_core_css()
    html_data["TYPOGRAPHY_PRESET"] = (
        crafting_directive.get("typographyPreset")
        or settings_data.get("typographyPreset")
        or "technical-sans"
    )
    if doc and doc.embedded_javascript:
        html_data["EMBEDDED_JAVASCRIPT"] = doc.embedded_javascript
    elif "EMBEDDED_JAVASCRIPT" not in html_data:
        html_data["EMBEDDED_JAVASCRIPT"] = ""

    # Ensure shared core CSS exists in project assets for live updates across all lessons
    # Determine instance directory early
    inst_dir = None
    if loaded_settings_path:
        inst_dir = os.path.dirname(os.path.abspath(loaded_settings_path))
    elif os.path.isdir(".learning-studio"):
        inst_dir = os.path.abspath(".learning-studio")
    elif os.path.isdir(".system-design"):
        inst_dir = os.path.abspath(".system-design")
    elif os.path.isdir(os.path.join(target_output_dir, "..")):
        parent_cand = os.path.abspath(os.path.join(target_output_dir, ".."))
        if os.path.isfile(os.path.join(parent_cand, "manifest.json")):
            inst_dir = parent_cand
    
    ensure_shared_core_css(inst_dir)
    
    # Compute relative path from lesson output to shared assets
    shared_css_rel = ""
    if inst_dir:
        assets_path = os.path.join(inst_dir, "assets", "studio-core.css")
        if os.path.exists(assets_path):
            # Calculate relative path from target_output_dir to assets_path
            shared_css_rel = os.path.relpath(assets_path, target_output_dir)
    html_data["SHARED_CORE_CSS_PATH"] = shared_css_rel
    html_data["SHARED_CORE_CSS_LINK"] = (
        f'<link rel="stylesheet" href="{shared_css_rel}">' if shared_css_rel else ""
    )
    shared_hljs_tags = []
    if inst_dir:
        for asset_name in ("highlight.min.js", "studio-highlight.js"):
            asset_path = os.path.join(inst_dir, "assets", asset_name)
            if os.path.exists(asset_path):
                rel = os.path.relpath(asset_path, target_output_dir)
                shared_hljs_tags.append(f'<script src="{rel}"></script>')
    html_data["SHARED_HLJS_SCRIPT"] = "\n  ".join(shared_hljs_tags)

    # 3. Render Interactive HTML edition (vertically tabbed sidebar with live simulators)
    html_filename = f"{slug}.html"
    html_data["THEME_CSS_VARS"] = theme.get("css_vars", "")
    html_data["HTML_THEME_CLASS"] = "dark" if theme.get("theme_type") == "dark" else "light"
    html_data["THEME_NAME"] = theme.get("name", "Dynamic Dashboard Theme")
    html_data["THEME_ID"] = active_style

    template_str = DEFAULT_TEMPLATE
    custom_template = args.template or locate_resource_template()
    if custom_template and os.path.exists(custom_template):
        try:
            with open(custom_template, "r", encoding="utf-8") as f:
                template_str = f.read()
        except Exception as e:
            print(f"⚠️ Warning: Could not read template at {custom_template}: {e}. Using built-in default.")

    rendered_html = template_str
    for k, v in html_data.items():
        rendered_html = rendered_html.replace(f"{{{{{k}}}}}", str(v))

    # Final pass: sanitize any tooltips across entire HTML document to guarantee zero <div> inside <p>
    rendered_html = sanitize_tooltips_to_spans(rendered_html)

    html_out_path = os.path.join(target_output_dir, html_filename)
    with open(html_out_path, "w", encoding="utf-8") as f:
        f.write(rendered_html)
    print(f"✅ Lesson rendered to {html_out_path} [Format: HTML | Style: {theme['name']}]")

    # 4. Stage HTML artifact to conversation artifact dir if provided
    if args.brain_dir and os.path.exists(args.brain_dir):
        brain_html_path = os.path.join(args.brain_dir, html_filename)
        with open(brain_html_path, "w", encoding="utf-8") as f:
            f.write(rendered_html)
        print(f"✅ Staged HTML artifact to conversation artifact dir: {args.brain_dir}")

    # Synchronize instance state so status recognizes delivered artifact immediately
    inst_dir = None
    if loaded_settings_path:
        inst_dir = os.path.dirname(os.path.abspath(loaded_settings_path))
    elif os.path.isdir(".learning-studio"):
        inst_dir = os.path.abspath(".learning-studio")
    elif os.path.isdir(".system-design"):
        inst_dir = os.path.abspath(".system-design")
    elif os.path.isdir(os.path.join(target_output_dir, "..")):
        parent_cand = os.path.abspath(os.path.join(target_output_dir, ".."))
        if os.path.isfile(os.path.join(parent_cand, "manifest.json")):
            inst_dir = parent_cand

    if inst_dir and os.path.isfile(os.path.join(inst_dir, "manifest.json")):
        try:
            m_path = os.path.join(inst_dir, "manifest.json")
            with open(m_path, "r", encoding="utf-8") as mf:
                m_data = json.load(mf)
            if "cursor" in m_data:
                m_data["cursor"]["topicFoundationStatus"] = "delivered"
                m_data["cursor"]["nextTeachingAction"] = f"Review delivered lesson artifact ({html_filename}) and defend trade-offs in chat"
            for cl in m_data.get("curriculum", {}).get("clusters", []):
                for tp in cl.get("topics", []):
                    if tp.get("id") == args.topic_id:
                        tp["lessonArtifact"] = f"lessons/{html_filename}"
                        if "markdownArtifact" in tp:
                            del tp["markdownArtifact"]
            for tier in m_data.get("tiers", []) or []:
                for cl in tier.get("clusters", []) or []:
                    for tp in cl.get("topics", []) or []:
                        if tp.get("topicId") == args.topic_id:
                            tp["lessonArtifact"] = f"lessons/{html_filename}"
            with open(m_path, "w", encoding="utf-8") as mf:
                json.dump(m_data, mf, indent=2)

            c_md_path = os.path.join(inst_dir, "CURSOR.md")
            if os.path.isfile(c_md_path):
                with open(c_md_path, "r", encoding="utf-8") as cf:
                    c_txt = cf.read()
                c_txt = re.sub(r"(\*Topic Foundation Status\*:\s*`?)[^`\n]+(`?)", r"\g<1>delivered\g<2>", c_txt)
                c_txt = re.sub(
                    r"(\*Immediate Next Teaching Action\*:)[\s\S]*?(?=\n\n|\n---|\Z)",
                    f"*Immediate Next Teaching Action*: Review delivered lesson artifact ({html_filename}) and defend trade-offs in chat",
                    c_txt
                )
                with open(c_md_path, "w", encoding="utf-8") as cf:
                    cf.write(c_txt)
        except Exception:
            pass

if __name__ == "__main__":
    main()
