#!/usr/bin/env python3
"""Render animated SVG profile cards for GitHub README into cards/.

Features:
- Pure <img>-compatible SVG: inline <style> with CSS keyframes, SMIL <animate>
  / <animateTransform> elements, and fonts subset via pyftsubset embedded as
  base64 WOFF data URIs.
- Staggered top-to-bottom entrance choreography across the full README stack.
- Full prefers-reduced-motion support (disables all CSS and SMIL animations).
- STATIC=1 environment mode (or --static) that renders the crisp final frame
  with no animations for instant screenshotting before pushing.
- Optional portrait support (auto-embeds assets/portrait.jpg if present or
  downloads your GitHub avatar automatically; omit with NO_PORTRAIT=1).
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import subprocess
import tempfile
import textwrap
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "contributions.json"
FONTS_DIR = ROOT / "assets" / "fonts"
PORTRAIT_DEFAULT = ROOT / "assets" / "portrait.jpg"
CARDS_DIR = ROOT / "cards"

# ---------------------------------------------------------------------------
# Brand Palette & Profile Configuration
# ---------------------------------------------------------------------------
THEME = {
    "bg_top": "#24163A",
    "bg_bottom": "#150D22",
    "bg_panel": "#2A1B42",
    "bg_chip": "#31204C",
    "border": "#422D66",
    "border_hi": "#6E43B3",
    "brand": "#A960FF",
    "accent": "#FF64DA",
    "lavender": "#D7B8FF",
    "text": "#FAF7FF",
    "text_soft": "#C9BBE3",
    "text_muted": "#8F7CA9",
    "grid_line": "#352352",
    "levels": [
        "#291B40",
        "#4E2B7E",
        "#7B3EC2",
        "#A960FF",
        "#FF64DA",
    ],
}

PROFILE = {
    "name": "Yağmur Betül Tuğcu",
    "handle": "@yagmurhnm",
    "eyebrow": "UNIVERSITY OF LONDON · BSc COMPUTER SCIENCE",
    "tagline": "CS student exploring UI & UX design, front-end craft, and AI-powered tools.",
    "focus_tags": ["UI & UX Design", "C / C++ & Python", "Front-End & AI"],
    "monogram": "YB",
}

TILES = [
    {
        "filename": "tile_linkedin.svg",
        "title": "LinkedIn",
        "subtitle": "Yağmur Betül Tuğcu",
        "tag": "CONNECT & EXPERIENCE",
        "url": "https://www.linkedin.com/in/ya%C4%9Fmur-bet%C3%BCl-t-90a4651a4/",
        "accent": "#FF64DA",
        "icon": "linkedin",
        "delay": 0.50,
    },
    {
        "filename": "tile_orcid.svg",
        "title": "ORCID",
        "subtitle": "Academic Profile",
        "tag": "0009-0009-9299-2687",
        "url": "https://orcid.org/0009-0009-9299-2687",
        "accent": "#A960FF",
        "icon": "orcid",
        "delay": 0.65,
    },
    {
        "filename": "tile_repos.svg",
        "title": "Repositories",
        "subtitle": "16 Public Projects",
        "tag": "C++ · PYTHON · UI / UX",
        "url": "https://github.com/yagmurhnm?tab=repositories",
        "accent": "#C78DFF",
        "icon": "repos",
        "delay": 0.80,
    },
]

FEATURED_REPOS = [
    {
        "filename": "repo_obbys.svg",
        "name": "obbys",
        "url": "https://github.com/yagmurhnm/obbys",
        "category": "GRADUATION PROJECT",
        "description": (
            "Web platform for FASHION_2022 — a browser interface for an AI model that "
            "learns from historic clothing designs to generate original garments."
        ),
        "language": "CSS / HTML",
        "lang_color": "#A960FF",
        "stars": 1,
        "tags": ["UI / UX", "AI Fashion", "Web App"],
        "accent": "#FF64DA",
        "delay": 1.55,
    },
    {
        "filename": "repo_helpdesk.svg",
        "name": "HelpDesk_YBT",
        "url": "https://github.com/yagmurhnm/HelpDesk_YBT",
        "category": "LOW-CODE WORKFLOW",
        "description": (
            "Microsoft Power Platform Developer (MB-900 / MB-910) help desk solution "
            "combining custom UI theming with automated Microsoft Flow routing."
        ),
        "language": "Power Platform",
        "lang_color": "#D27BFF",
        "stars": 1,
        "tags": ["Power Apps", "Microsoft Flow", "UI Theme"],
        "accent": "#A960FF",
        "delay": 1.75,
    },
    {
        "filename": "repo_simple_browser.svg",
        "name": "simple-browser-sample",
        "url": "https://github.com/yagmurhnm/simple-browser-sample",
        "category": "DESKTOP SYSTEMS",
        "description": (
            "Lightweight web browser prototype written in C++, exploring desktop "
            "navigation controls, UI components, and systems programming."
        ),
        "language": "C++",
        "lang_color": "#F34B7D",
        "stars": 0,
        "tags": ["C++", "Browser UI", "Desktop"],
        "accent": "#FF64DA",
        "delay": 1.95,
    },
    {
        "filename": "repo_intravenous_rate.svg",
        "name": "INTRAVENOUS-RATE-ASSISTANT",
        "url": "https://github.com/yagmurhnm/INTRAVENOUS-RATE-ASSISTANT",
        "category": "DOMAIN CALCULATOR",
        "description": (
            "Clinical dosage and chemistry millilitre-rate assistant designed to "
            "compute intravenous infusion rates accurately and quickly."
        ),
        "language": "C",
        "lang_color": "#8E77FF",
        "stars": 0,
        "tags": ["Clinical Math", "Infusion Rates", "CLI"],
        "accent": "#A960FF",
        "delay": 2.15,
    },
]

FONT_SPECS = {
    "Display": ("SpaceGrotesk-Bold.ttf", "700"),
    "Body": ("PlusJakartaSans-Regular.ttf", "400"),
    "BodySemi": ("PlusJakartaSans-SemiBold.ttf", "600"),
    "Mono": ("JetBrainsMono-Medium.ttf", "500"),
}

FONT_URLS = {
    "SpaceGrotesk-Bold.ttf": "https://fonts.gstatic.com/s/spacegrotesk/v22/V8mQoQDjQSkFtoMM3T6r8E7mF71Q-gOoraIAEj4PVksj.ttf",
    "PlusJakartaSans-Regular.ttf": "https://fonts.gstatic.com/s/plusjakartasans/v12/LDIbaomQNQcsA88c7O9yZ4KMCoOg4IA6-91aHEjcWuA_qU7NSg.ttf",
    "PlusJakartaSans-SemiBold.ttf": "https://fonts.gstatic.com/s/plusjakartasans/v12/LDIbaomQNQcsA88c7O9yZ4KMCoOg4IA6-91aHEjcWuA_d0nNSg.ttf",
    "JetBrainsMono-Medium.ttf": "https://fonts.gstatic.com/s/jetbrainsmono/v24/tDbY2o-flEEny0FZhsfKu5WU4zr3E_BX0PnT8RD8-qxjPQ.ttf",
}

AVATAR_URL = "https://avatars.githubusercontent.com/yagmurhnm?s=256"

_FONT_CACHE: dict[tuple[str, str], str] = {}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "yagmurhnm-profile-cards/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        dest.write_bytes(resp.read())


def subset_font_woff_b64(font_filename: str, chars: str) -> str:
    """Subset a TTF font to the exact characters used and return base64 WOFF."""
    unique_chars = "".join(sorted(set(chars + " ")))
    key = (font_filename, unique_chars)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    src_path = FONTS_DIR / font_filename
    if not src_path.exists():
        url = FONT_URLS.get(font_filename)
        if not url:
            raise FileNotFoundError(f"Font file missing: {src_path}")
        download_file(url, src_path)

    with tempfile.NamedTemporaryFile(suffix=".woff", delete=False) as tmp:
        out_path = Path(tmp.name)

    try:
        cmd = [
            "pyftsubset",
            str(src_path),
            f"--text={unique_chars}",
            "--flavor=woff",
            "--layout-features=*",
            "--no-hinting",
            "--desubroutinize",
            f"--output-file={out_path}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        encoded = base64.b64encode(out_path.read_bytes()).decode("ascii")
    finally:
        if out_path.exists():
            out_path.unlink()

    _FONT_CACHE[key] = encoded
    return encoded


def build_font_faces(card_text: str, families: list[str]) -> str:
    """Generate @font-face rules with base64 WOFF data URIs for the card."""
    rules: list[str] = []
    for key in families:
        filename, weight = FONT_SPECS[key]
        family_name = "Body" if key in ("Body", "BodySemi") else key
        b64 = subset_font_woff_b64(filename, card_text)
        rules.append(
            f"@font-face {{\n"
            f"  font-family: '{family_name}';\n"
            f"  font-style: normal;\n"
            f"  font-weight: {weight};\n"
            f"  src: url(data:font/woff;base64,{b64}) format('woff');\n"
            f"}}"
        )
    return "\n".join(rules)


def base_css(font_css: str, static: bool, extra_css: str = "") -> str:
    """Common inline CSS for every SVG card, including reduced-motion rules."""
    if not static:
        motion_css = """
@keyframes fadeUp {
  0% { opacity: 0; transform: translateY(10px); }
  100% { opacity: 1; transform: translateY(0); }
}
@keyframes fadeIn {
  0% { opacity: 0; }
  100% { opacity: 1; }
}
@keyframes scaleInX {
  0% { opacity: 0; transform: scaleX(0); }
  100% { opacity: 1; transform: scaleX(1); }
}
@keyframes scaleInY {
  0% { opacity: 0; transform: scaleY(0); }
  100% { opacity: 1; transform: scaleY(1); }
}
@keyframes popIn {
  0% { opacity: 0; transform: scale(0.92); }
  100% { opacity: 1; transform: scale(1); }
}
.anim-up {
  opacity: 0;
  animation: fadeUp 0.55s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}
.anim-fade {
  opacity: 0;
  animation: fadeIn 0.5s ease-out forwards;
}
.anim-grow-x {
  opacity: 0;
  animation: scaleInX 0.65s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}
.anim-grow-y {
  opacity: 0;
  animation: scaleInY 0.65s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}
.anim-pop {
  opacity: 0;
  animation: popIn 0.55s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}
.reduced-motion-only {
  display: none;
}
@media (prefers-reduced-motion: reduce) {
  .anim-up,
  .anim-fade,
  .anim-grow-x,
  .anim-grow-y,
  .anim-pop {
    animation: none !important;
    opacity: 1 !important;
    transform: none !important;
  }
  .motion-only {
    display: none !important;
  }
  .reduced-motion-only {
    display: inline !important;
  }
}
"""
    else:
        motion_css = """
.anim-up,
.anim-fade,
.anim-grow-x,
.anim-grow-y,
.anim-pop {
  opacity: 1;
}
.motion-only {
  display: none;
}
.reduced-motion-only {
  display: inline;
}
"""

    return f"""{font_css}
.f-display {{ font-family: 'Display', system-ui, -apple-system, sans-serif; font-weight: 700; }}
.f-body {{ font-family: 'Body', system-ui, -apple-system, sans-serif; font-weight: 400; }}
.f-semi {{ font-family: 'Body', system-ui, -apple-system, sans-serif; font-weight: 600; }}
.f-mono {{ font-family: 'Mono', ui-monospace, SFMono-Regular, monospace; font-weight: 500; }}
{motion_css}
{extra_css}
"""


def anim_attrs(cls: str, delay: float, static: bool, duration: float | None = None) -> str:
    if static:
        return ""
    dur = f"animation-duration:{duration:.2f}s;" if duration is not None else ""
    return f'class="{cls}" style="animation-delay:{delay:.2f}s;{dur}"'


def fmt_date(iso: str) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%b %-d, %Y")


def fmt_short_date(iso: str) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%b %-d")


def svg_shell(width: int, height: int, title: str, defs: str, style: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">\n'
        f"  <title>{esc(title)}</title>\n"
        f"  <defs>\n{defs}\n  </defs>\n"
        f"  <style><![CDATA[\n{style}\n  ]]></style>\n"
        f"{body}\n"
        f"</svg>\n"
    )


def card_frame_defs(prefix: str, accent_end: str = THEME["accent"]) -> str:
    return f"""    <linearGradient id="{prefix}-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{THEME['bg_top']}"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}"/>
    </linearGradient>
    <linearGradient id="{prefix}-border" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{THEME['border_hi']}" stop-opacity="0.85"/>
      <stop offset="55%" stop-color="{THEME['border']}" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="{accent_end}" stop-opacity="0.45"/>
    </linearGradient>
    <linearGradient id="{prefix}-accent" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{THEME['brand']}"/>
      <stop offset="100%" stop-color="{accent_end}"/>
    </linearGradient>"""


def load_portrait_data_uri(portrait_path: Path | None) -> str | None:
    if portrait_path is None:
        return None
    if not portrait_path.exists() and portrait_path == PORTRAIT_DEFAULT:
        try:
            download_file(AVATAR_URL, portrait_path)
        except Exception:
            return None
    if not portrait_path.exists():
        return None
    raw_bytes = portrait_path.read_bytes()
    mime = "image/png" if raw_bytes.startswith(b"\x89PNG") else "image/jpeg"
    raw = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime};base64,{raw}"


# ---------------------------------------------------------------------------
# 1. Hero Card
# ---------------------------------------------------------------------------
def render_hero(static: bool, portrait_path: Path | None) -> str:
    w, h = 840, 214
    d0 = 0.05
    portrait_uri = load_portrait_data_uri(portrait_path)

    all_text = " ".join(
        [
            PROFILE["eyebrow"],
            PROFILE["name"],
            PROFILE["handle"],
            PROFILE["tagline"],
            *PROFILE["focus_tags"],
            PROFILE["monogram"],
        ]
    )
    font_css = build_font_faces(all_text, ["Display", "Body", "BodySemi", "Mono"])
    style = base_css(font_css, static)

    defs = (
        card_frame_defs("hero")
        + f"""
    <radialGradient id="hero-glow" cx="85%" cy="35%" r="55%">
      <stop offset="0%" stop-color="{THEME['brand']}" stop-opacity="0.24"/>
      <stop offset="60%" stop-color="{THEME['accent']}" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="hero-glow-left" cx="12%" cy="15%" r="45%">
      <stop offset="0%" stop-color="{THEME['accent']}" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="hero-card-clip">
      <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20"/>
    </clipPath>
    <clipPath id="portrait-clip">
      <circle cx="0" cy="0" r="64"/>
    </clipPath>"""
    )

    dots = []
    for row in range(6):
        for col in range(8):
            cx = 602 + col * 28
            cy = 28 + row * 30
            dots.append(f'<circle cx="{cx}" cy="{cy}" r="1.35" fill="{THEME["lavender"]}" opacity="0.13"/>')
    dot_grid = "\n    ".join(dots)

    smil_dot = ""
    if not static:
        smil_dot = f"""
      <g class="motion-only">
        <circle cx="50" cy="41" r="4" fill="{THEME['accent']}" opacity="0.75">
          <animate attributeName="r" values="4;8.5;4" dur="2.6s" begin="{d0 + 0.35:.2f}s" repeatCount="indefinite"/>
          <animate attributeName="opacity" values="0.75;0;0.75" dur="2.6s" begin="{d0 + 0.35:.2f}s" repeatCount="indefinite"/>
        </circle>
      </g>"""

    chips_svg = []
    chip_x = 38
    for idx, label in enumerate(PROFILE["focus_tags"]):
        cw = max(116, len(label) * 7.6 + 28)
        chips_svg.append(
            f'  <g transform="translate({chip_x}, 154)">\n'
            f'    <g {anim_attrs("anim-up", d0 + 0.32 + idx * 0.07, static)}>\n'
            f'      <rect x="0" y="0" width="{cw:.0f}" height="28" rx="14" '
            f'fill="{THEME["bg_chip"]}" stroke="{THEME["border"]}" stroke-width="1"/>\n'
            f'      <circle cx="13" cy="14" r="3" fill="{THEME["accent"] if idx % 2 else THEME["brand"]}"/>\n'
            f'      <text x="23" y="18" class="f-mono" font-size="10.8" fill="{THEME["text_soft"]}">{esc(label)}</text>\n'
            f"    </g>\n"
            f"  </g>"
        )
        chip_x += int(cw) + 10

    if portrait_uri:
        if not static:
            orbit_anim = f"""
      <g class="motion-only">
        <circle cx="0" cy="0" r="74" fill="none" stroke="url(#hero-accent)" stroke-width="1.5"
                stroke-dasharray="14 9 4 9" opacity="0.8">
          <animateTransform attributeName="transform" type="rotate" from="0 0 0" to="360 0 0"
                            dur="26s" begin="{d0 + 0.25:.2f}s" repeatCount="indefinite"/>
        </circle>
      </g>
      <circle class="reduced-motion-only" cx="0" cy="0" r="74" fill="none" stroke="url(#hero-accent)"
              stroke-width="1.5" stroke-dasharray="14 9 4 9" opacity="0.65"/>"""
        else:
            orbit_anim = (
                '      <circle cx="0" cy="0" r="74" fill="none" stroke="url(#hero-accent)" '
                'stroke-width="1.5" stroke-dasharray="14 9 4 9" opacity="0.65"/>'
            )

        right_visual = f"""  <g transform="translate(724, 107)">
    <g {anim_attrs("anim-pop", d0 + 0.20, static)}>
      <circle cx="0" cy="0" r="78" fill="{THEME['brand']}" opacity="0.12"/>
{orbit_anim}
      <circle cx="0" cy="0" r="67" fill="{THEME['bg_panel']}" stroke="url(#hero-accent)" stroke-width="2.5"/>
      <image href="{portrait_uri}" x="-64" y="-64" width="128" height="128"
             preserveAspectRatio="xMidYMid slice" clip-path="url(#portrait-clip)"/>
    </g>
  </g>"""
    else:
        right_visual = f"""  <g transform="translate(724, 107)">
    <g {anim_attrs("anim-pop", d0 + 0.20, static)}>
      <circle cx="0" cy="0" r="64" fill="{THEME['bg_panel']}" stroke="url(#hero-accent)" stroke-width="2"/>
      <circle cx="0" cy="0" r="52" fill="none" stroke="{THEME['border_hi']}" stroke-width="1" stroke-dasharray="5 5"/>
      <text x="0" y="13" text-anchor="middle" class="f-display" font-size="36" fill="{THEME['lavender']}">{esc(PROFILE['monogram'])}</text>
    </g>
  </g>"""

    body = f"""  <g clip-path="url(#hero-card-clip)">
    <rect x="0" y="0" width="{w}" height="{h}" rx="20" fill="url(#hero-bg)"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#hero-glow)"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#hero-glow-left)"/>
    {dot_grid}
  </g>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20" fill="none" stroke="url(#hero-border)" stroke-width="1.25"/>

  <g {anim_attrs("anim-up", d0, static)}>
    <rect x="38" y="28" width="354" height="26" rx="13" fill="{THEME['bg_panel']}" stroke="{THEME['border']}" stroke-width="1"/>
    {smil_dot}
    <circle cx="50" cy="41" r="3.6" fill="{THEME['accent']}"/>
    <text x="63" y="45" class="f-mono" font-size="10.2" letter-spacing="0.9" fill="{THEME['lavender']}">{esc(PROFILE['eyebrow'])}</text>
  </g>

  <g {anim_attrs("anim-up", d0 + 0.10, static)}>
    <text x="38" y="96" class="f-display" font-size="37" letter-spacing="-0.6" fill="{THEME['text']}">{esc(PROFILE['name'])}</text>
    <text x="415" y="94" class="f-mono" font-size="14" fill="{THEME['accent']}">{esc(PROFILE['handle'])}</text>
  </g>

  <g transform="translate(38, 108)">
    <g {anim_attrs("anim-grow-x", d0 + 0.18, static)}>
      <rect x="0" y="0" width="124" height="3.5" rx="1.75" fill="url(#hero-accent)"/>
    </g>
  </g>

  <g {anim_attrs("anim-up", d0 + 0.24, static)}>
    <text x="38" y="136" class="f-body" font-size="15" fill="{THEME['text_soft']}">{esc(PROFILE['tagline'])}</text>
  </g>

{chr(10).join(chips_svg)}

{right_visual}"""

    return svg_shell(w, h, f"{PROFILE['name']} — GitHub Profile Hero", defs, style, body)


# ---------------------------------------------------------------------------
# 2. Three Linked Tiles
# ---------------------------------------------------------------------------
def tile_icon_svg(icon_name: str, accent: str) -> str:
    if icon_name == "linkedin":
        return f"""    <rect x="0" y="0" width="34" height="34" rx="10" fill="{THEME['bg_chip']}" stroke="{accent}" stroke-opacity="0.45" stroke-width="1"/>
    <circle cx="11.5" cy="11.2" r="1.8" fill="{accent}"/>
    <rect x="9.9" y="14.8" width="3.2" height="9.4" rx="1" fill="{accent}"/>
    <path d="M16 14.8h3v1.4c.6-.9 1.6-1.6 3.1-1.6 2.3 0 3.7 1.5 3.7 4.2v5.4h-3.2v-4.8c0-1.3-.6-2.1-1.7-2.1-1.1 0-1.8.8-1.8 2.1v4.8H16v-9.4z" fill="{accent}"/>"""
    if icon_name == "orcid":
        return f"""    <rect x="0" y="0" width="34" height="34" rx="10" fill="{THEME['bg_chip']}" stroke="{accent}" stroke-opacity="0.45" stroke-width="1"/>
    <circle cx="17" cy="17" r="9.5" fill="none" stroke="{accent}" stroke-width="1.8"/>
    <circle cx="13.5" cy="13.2" r="1.2" fill="{accent}"/>
    <rect x="12.6" y="15.6" width="1.8" height="6.2" rx="0.8" fill="{accent}"/>
    <path d="M16.6 15.6h2.8c2.2 0 3.6 1.3 3.6 3.1s-1.4 3.1-3.6 3.1h-2.8v-6.2zm1.8 1.5v3.2h1c1.2 0 1.8-.6 1.8-1.6s-.6-1.6-1.8-1.6h-1z" fill="{accent}"/>"""
    return f"""    <rect x="0" y="0" width="34" height="34" rx="10" fill="{THEME['bg_chip']}" stroke="{accent}" stroke-opacity="0.45" stroke-width="1"/>
    <path d="M11 10.5h12a1.5 1.5 0 0 1 1.5 1.5v10.5a1.5 1.5 0 0 1-1.5 1.5H11a1.5 1.5 0 0 1-1.5-1.5V12a1.5 1.5 0 0 1 1.5-1.5z" fill="none" stroke="{accent}" stroke-width="1.6"/>
    <path d="M14.5 15l-2 2.2 2 2.2M19.5 15l2 2.2-2 2.2M17.8 14.3l-1.6 5.8" fill="none" stroke="{accent}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>"""


def render_tile(tile: dict[str, Any], static: bool) -> str:
    w, h = 272, 118
    d = float(tile["delay"])
    accent = tile["accent"]
    prefix = f"tile-{tile['icon']}"

    all_text = " ".join([tile["title"], tile["subtitle"], tile["tag"]])
    font_css = build_font_faces(all_text, ["Display", "Body", "Mono"])
    style = base_css(font_css, static)

    defs = (
        card_frame_defs(prefix, accent)
        + f"""
    <radialGradient id="{prefix}-glow" cx="100%" cy="0%" r="80%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="{prefix}-clip">
      <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16"/>
    </clipPath>"""
    )

    smil_shimmer = ""
    if not static:
        smil_shimmer = f"""  <g class="motion-only" clip-path="url(#{prefix}-clip)">
    <rect x="-80" y="{h - 3}" width="72" height="3" rx="1.5" fill="{THEME['text']}" opacity="0.55">
      <animate attributeName="x" values="-80;{w + 20}" dur="3.4s" begin="{d + 0.65:.2f}s" repeatCount="indefinite"/>
    </rect>
  </g>"""

    body = f"""  <g {anim_attrs("anim-up", d, static)}>
    <g clip-path="url(#{prefix}-clip)">
      <rect x="0" y="0" width="{w}" height="{h}" rx="16" fill="url(#{prefix}-bg)"/>
      <rect x="0" y="0" width="{w}" height="{h}" fill="url(#{prefix}-glow)"/>
      <g transform="translate(0, {h - 3})">
        <g {anim_attrs("anim-grow-x", d + 0.16, static)}>
          <rect x="0" y="0" width="{w}" height="3" fill="url(#{prefix}-accent)"/>
        </g>
      </g>
    </g>
    <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="none" stroke="url(#{prefix}-border)" stroke-width="1.2"/>

    <g transform="translate(18, 16)">
{tile_icon_svg(tile['icon'], accent)}
    </g>

    <g transform="translate(240, 22)" opacity="0.75">
      <path d="M2 10L10 2M4 2h6v6" fill="none" stroke="{accent}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    </g>

    <text x="18" y="72" class="f-display" font-size="18.5" fill="{THEME['text']}">{esc(tile['title'])}</text>
    <text x="18" y="90" class="f-body" font-size="12" fill="{THEME['text_soft']}">{esc(tile['subtitle'])}</text>
    <text x="18" y="106" class="f-mono" font-size="9.2" letter-spacing="0.8" fill="{accent}">{esc(tile['tag'])}</text>
  </g>
{smil_shimmer}"""

    return svg_shell(w, h, f"{tile['title']} — {tile['subtitle']}", defs, style, body)


# ---------------------------------------------------------------------------
# 3. Monthly Contributions Chart
# ---------------------------------------------------------------------------
def render_monthly_chart(data: dict[str, Any], static: bool) -> str:
    w, h = 840, 326
    d0 = 0.95
    stats = data["stats"]
    months = data["months"]
    total = data["total_contributions"]

    longest = stats["longest_streak"]
    current = stats["current_streak"]
    active_days = stats["active_days"]
    total_days = max(1, stats["total_days"])
    active_pct = (active_days / total_days) * 100.0
    busiest_count = stats["busiest_day"]["count"]
    busiest_date = fmt_date(stats["busiest_day"]["date"]) if stats["busiest_day"]["date"] else "—"
    streak_range = stats.get("longest_streak_range") or []
    streak_sub = (
        f"Current: {current}d · {fmt_short_date(streak_range[0])}–{fmt_short_date(streak_range[1])}"
        if len(streak_range) == 2
        else f"Current streak: {current}d"
    )
    peak_month = max(months, key=lambda m: m["count"]) if months else {"label": "—", "year": "", "count": 0}
    max_val = max((m["count"] for m in months), default=1) or 1

    kpis = [
        ("LONGEST STREAK", f"{longest} days", streak_sub, THEME["accent"]),
        ("ACTIVE DAYS", f"{active_days} / {total_days}", f"{active_pct:.1f}% · {stats['average_per_active_day']}/active day", THEME["brand"]),
        ("BUSIEST DAY", f"{busiest_count} commits", busiest_date, THEME["accent"]),
        ("PEAK MONTH", f"{peak_month['count']} commits", f"{peak_month['label']} {peak_month['year']}", THEME["lavender"]),
    ]

    all_text = " ".join(
        [
            "ACTIVITY OVERVIEW · LAST 12 MONTHS",
            "Contributions per Month",
            f"{total} total",
            *[f"{k[0]} {k[1]} {k[2]}" for k in kpis],
            *[f"{m['label']} {m['count']}" for m in months],
            f"0 {max_val // 2} {max_val}",
        ]
    )
    font_css = build_font_faces(all_text, ["Display", "Body", "BodySemi", "Mono"])
    style = base_css(font_css, static)

    defs = (
        card_frame_defs("chart")
        + f"""
    <linearGradient id="bar-normal" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{THEME['brand']}"/>
      <stop offset="100%" stop-color="#582C96"/>
    </linearGradient>
    <linearGradient id="bar-peak" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{THEME['accent']}"/>
      <stop offset="100%" stop-color="{THEME['brand']}"/>
    </linearGradient>
    <radialGradient id="chart-glow" cx="72%" cy="95%" r="55%">
      <stop offset="0%" stop-color="{THEME['brand']}" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="chart-clip">
      <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20"/>
    </clipPath>"""
    )

    kpi_svg = []
    kpi_w = 183
    kpi_gap = 12
    kpi_x0 = 36
    for idx, (label, val, sub, color) in enumerate(kpis):
        kx = kpi_x0 + idx * (kpi_w + kpi_gap)
        kpi_svg.append(
            f'  <g transform="translate({kx}, 74)">\n'
            f'    <g {anim_attrs("anim-up", d0 + 0.08 + idx * 0.06, static)}>\n'
            f'      <rect x="0" y="0" width="{kpi_w}" height="64" rx="12" fill="{THEME["bg_panel"]}" stroke="{THEME["border"]}" stroke-width="1"/>\n'
            f'      <rect x="12" y="11" width="3" height="12" rx="1.5" fill="{color}"/>\n'
            f'      <text x="21" y="21" class="f-mono" font-size="9.3" letter-spacing="0.8" fill="{THEME["text_muted"]}">{esc(label)}</text>\n'
            f'      <text x="12" y="42" class="f-display" font-size="18" fill="{THEME["text"]}">{esc(val)}</text>\n'
            f'      <text x="12" y="56" class="f-body" font-size="10.2" fill="{THEME["text_soft"]}">{esc(sub)}</text>\n'
            f"    </g>\n"
            f"  </g>"
        )

    chart_left = 54
    chart_right = 804
    chart_top = 172
    chart_bottom = 286
    chart_h = chart_bottom - chart_top
    bar_slot = (chart_right - chart_left) / max(1, len(months))
    bar_w = 34

    grid_svg = []
    mid_val = round(max_val / 2)
    for frac, tick_lbl in [(0.0, "0"), (0.5, str(mid_val)), (1.0, str(max_val))]:
        gy = chart_bottom - frac * chart_h
        dash = ' stroke-dasharray="3 5"' if frac > 0 else ""
        grid_svg.append(
            f'  <line x1="{chart_left}" y1="{gy:.1f}" x2="{chart_right}" y2="{gy:.1f}" '
            f'stroke="{THEME["grid_line"]}" stroke-width="1"{dash}/>\n'
            f'  <text x="{chart_left - 10}" y="{gy + 3.5:.1f}" text-anchor="end" class="f-mono" '
            f'font-size="9.5" fill="{THEME["text_muted"]}">{tick_lbl}</text>'
        )

    bars_svg = []
    for idx, m in enumerate(months):
        count = m["count"]
        is_peak = count == max_val and count > 0
        cx = chart_left + idx * bar_slot + bar_slot / 2
        bx = cx - bar_w / 2
        bh = max(4.0, (count / max_val) * chart_h) if count > 0 else 4.0
        fill = "url(#bar-peak)" if is_peak else ("url(#bar-normal)" if count > 0 else "#34224F")
        bar_delay = d0 + 0.22 + idx * 0.045

        peak_halo = ""
        if is_peak and not static:
            peak_halo = (
                f'      <rect class="motion-only" x="0" y="{-bh:.1f}" width="{bar_w}" height="4" rx="2" fill="{THEME["text"]}" opacity="0.65">\n'
                f'        <animate attributeName="opacity" values="0.25;0.85;0.25" dur="2.2s" begin="{bar_delay + 0.55:.2f}s" repeatCount="indefinite"/>\n'
                f"      </rect>\n"
            )

        val_color = THEME["accent"] if is_peak else (THEME["text_soft"] if count > 0 else THEME["text_muted"])
        lbl_color = THEME["text"] if is_peak else THEME["text_muted"]

        bars_svg.append(
            f'  <g transform="translate({bx:.1f}, {chart_bottom:.1f})">\n'
            f'    <g {anim_attrs("anim-grow-y", bar_delay, static, duration=0.58)}>\n'
            f'      <rect x="0" y="{-bh:.1f}" width="{bar_w}" height="{bh:.1f}" rx="6" fill="{fill}"/>\n'
            f"{peak_halo}"
            f"    </g>\n"
            f"  </g>\n"
            f'  <g {anim_attrs("anim-fade", bar_delay + 0.24, static)}>\n'
            f'    <text x="{cx:.1f}" y="{chart_bottom - bh - 7:.1f}" text-anchor="middle" class="f-mono" font-size="10.2" fill="{val_color}">{count}</text>\n'
            f"  </g>\n"
            f'  <text x="{cx:.1f}" y="{chart_bottom + 18:.1f}" text-anchor="middle" class="f-mono" font-size="10.5" fill="{lbl_color}">{esc(m["label"])}</text>'
        )

    body = f"""  <g {anim_attrs("anim-fade", d0 - 0.05, static, duration=0.45)}>
    <g clip-path="url(#chart-clip)">
      <rect x="0" y="0" width="{w}" height="{h}" rx="20" fill="url(#chart-bg)"/>
      <rect x="0" y="0" width="{w}" height="{h}" fill="url(#chart-glow)"/>
    </g>
    <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20" fill="none" stroke="url(#chart-border)" stroke-width="1.25"/>
  </g>

  <g {anim_attrs("anim-up", d0, static)}>
    <text x="36" y="32" class="f-mono" font-size="10" letter-spacing="1.1" fill="{THEME['brand']}">ACTIVITY OVERVIEW · LAST 12 MONTHS</text>
    <text x="36" y="56" class="f-display" font-size="21.5" fill="{THEME['text']}">Contributions per Month</text>
    <rect x="698" y="28" width="106" height="28" rx="14" fill="{THEME['bg_chip']}" stroke="{THEME['accent']}" stroke-opacity="0.5" stroke-width="1"/>
    <text x="751" y="46" text-anchor="middle" class="f-mono" font-size="11.5" fill="{THEME['accent']}">{total} total</text>
  </g>

{chr(10).join(kpi_svg)}

  <g {anim_attrs("anim-fade", d0 + 0.16, static)}>
{chr(10).join(grid_svg)}
  </g>

{chr(10).join(bars_svg)}"""

    return svg_shell(w, h, "Monthly Contributions, Streak, Active Days and Busiest Day", defs, style, body)


# ---------------------------------------------------------------------------
# 4. Featured Repository Card
# ---------------------------------------------------------------------------
def render_repo_card(repo: dict[str, Any], index: int, static: bool) -> str:
    w, h = 840, 138
    d = float(repo["delay"])
    accent = repo["accent"]
    prefix = f"repo-{index}"

    desc_lines = textwrap.wrap(repo["description"], width=86)[:2]
    star_text = str(repo["stars"]) if repo["stars"] > 0 else ""

    all_text = " ".join(
        [
            repo["category"],
            repo["name"],
            *desc_lines,
            repo["language"],
            star_text,
            *repo["tags"],
            "VIEW REPO",
        ]
    )
    font_css = build_font_faces(all_text, ["Display", "Body", "BodySemi", "Mono"])
    style = base_css(font_css, static)

    defs = (
        card_frame_defs(prefix, accent)
        + f"""
    <linearGradient id="{prefix}-stripe" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{THEME['brand']}"/>
      <stop offset="100%" stop-color="{accent}"/>
    </linearGradient>
    <radialGradient id="{prefix}-glow" cx="92%" cy="20%" r="48%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="{prefix}-clip">
      <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18"/>
    </clipPath>"""
    )

    desc_svg = [
        f'    <text x="36" y="{68 + li * 19}" class="f-body" font-size="13.2" fill="{THEME["text_soft"]}">{esc(line)}</text>'
        for li, line in enumerate(desc_lines)
    ]

    chips_svg = []
    cx = 36
    for tag in repo["tags"]:
        tw = max(72, len(tag) * 7.2 + 22)
        chips_svg.append(
            f'    <rect x="{cx}" y="102" width="{tw:.0f}" height="22" rx="11" '
            f'fill="{THEME["bg_chip"]}" stroke="{THEME["border"]}" stroke-width="1"/>\n'
            f'    <text x="{cx + tw / 2:.1f}" y="116.5" text-anchor="middle" class="f-mono" '
            f'font-size="9.8" fill="{THEME["lavender"]}">{esc(tag)}</text>'
        )
        cx += int(tw) + 8

    lang_w = max(50, len(repo["language"]) * 7.2 + 34)
    meta_right = 806
    lang_x = meta_right - int(lang_w)
    meta_svg = [
        f'    <rect x="{lang_x}" y="20" width="{lang_w:.0f}" height="24" rx="12" '
        f'fill="{THEME["bg_panel"]}" stroke="{THEME["border"]}" stroke-width="1"/>',
        f'    <circle cx="{lang_x + 13}" cy="32" r="4" fill="{repo["lang_color"]}"/>',
        f'    <text x="{lang_x + 23}" y="36" class="f-mono" font-size="10.4" fill="{THEME["text"]}">{esc(repo["language"])}</text>',
    ]

    if repo["stars"] > 0:
        sw = 52
        sx = lang_x - sw - 8
        meta_svg.extend(
            [
                f'    <rect x="{sx}" y="20" width="{sw}" height="24" rx="12" '
                f'fill="{THEME["bg_panel"]}" stroke="{THEME["border"]}" stroke-width="1"/>',
                f'    <path d="M{sx + 16} 26.2l1.6 3.3 3.6.5-2.6 2.5.6 3.6-3.2-1.7-3.2 1.7.6-3.6-2.6-2.5 3.6-.5z" fill="{THEME["accent"]}"/>',
                f'    <text x="{sx + 30}" y="36" class="f-mono" font-size="10.5" fill="{THEME["text"]}">{repo["stars"]}</text>',
            ]
        )

    smil_pulse = ""
    if not static:
        smil_pulse = f"""    <g class="motion-only">
      <circle cx="716" cy="113" r="3" fill="{accent}" opacity="0.85">
        <animate attributeName="opacity" values="0.3;1;0.3" dur="2.4s" begin="{d + 0.4:.2f}s" repeatCount="indefinite"/>
      </circle>
    </g>"""

    body = f"""  <g {anim_attrs("anim-up", d, static)}>
    <g clip-path="url(#{prefix}-clip)">
      <rect x="0" y="0" width="{w}" height="{h}" rx="18" fill="url(#{prefix}-bg)"/>
      <rect x="0" y="0" width="{w}" height="{h}" fill="url(#{prefix}-glow)"/>
      <g transform="translate(14, 18)">
        <g {anim_attrs("anim-grow-y", d + 0.14, static)}>
          <rect x="0" y="0" width="4" height="{h - 36}" rx="2" fill="url(#{prefix}-stripe)"/>
        </g>
      </g>
    </g>
    <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="none" stroke="url(#{prefix}-border)" stroke-width="1.2"/>

    <text x="36" y="29" class="f-mono" font-size="9.4" letter-spacing="1.0" fill="{accent}">{esc(repo['category'])}</text>
    <text x="36" y="50" class="f-display" font-size="19.5" fill="{THEME['text']}">{esc(repo['name'])}</text>

{chr(10).join(meta_svg)}
{chr(10).join(desc_svg)}
{chr(10).join(chips_svg)}

{smil_pulse}
    <circle class="reduced-motion-only" cx="716" cy="113" r="3" fill="{accent}" opacity="0.85"/>
    <text x="726" y="116.5" class="f-mono" font-size="10.2" letter-spacing="0.7" fill="{THEME['text_soft']}">VIEW REPO</text>
    <path d="M796 116l6-6M797 110h5v5" fill="none" stroke="{accent}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  </g>"""

    return svg_shell(w, h, f"Featured Repository: {repo['name']}", defs, style, body)


# ---------------------------------------------------------------------------
# 5. Contribution Graph in Brand Colour
# ---------------------------------------------------------------------------
def render_contribution_graph(data: dict[str, Any], static: bool) -> str:
    w, h = 840, 224
    d0 = 2.35
    weeks = data["weeks"]
    total = data["total_contributions"]
    dr = data["date_range"]
    range_label = f"{fmt_date(dr['start'])} – {fmt_date(dr['end'])}"
    footer_right = "Updated daily via GitHub Actions"
    title_line = f"{total} contributions in the last year"

    month_labels: list[tuple[int, str]] = []
    last_month = ""
    last_x = -999.0
    grid_x0 = 46.0
    grid_y0 = 84.0
    cell = 11.4
    gap = 3.1
    step = cell + gap

    for wi, week in enumerate(weeks):
        if not week:
            continue
        ref_day = week[-1]["date"]
        ref_dt = datetime.strptime(ref_day, "%Y-%m-%d")
        ym = ref_day[:7]
        if ym != last_month:
            mx = grid_x0 + wi * step
            if mx - last_x >= 32:
                month_labels.append((wi, ref_dt.strftime("%b")))
                last_x = mx
            last_month = ym

    all_text = " ".join(
        [
            "CONTRIBUTION CALENDAR · BRAND PALETTE",
            title_line,
            "Less More Mon Wed Fri",
            *[lbl for _, lbl in month_labels],
            range_label,
            footer_right,
        ]
    )
    font_css = build_font_faces(all_text, ["Display", "Body", "Mono"])
    style = base_css(font_css, static)

    defs = (
        card_frame_defs("graph")
        + f"""
    <radialGradient id="graph-glow" cx="50%" cy="100%" r="60%">
      <stop offset="0%" stop-color="{THEME['brand']}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{THEME['bg_bottom']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="graph-clip">
      <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20"/>
    </clipPath>"""
    )

    months_svg = [
        f'    <text x="{grid_x0 + wi * step:.1f}" y="{grid_y0 - 9:.1f}" class="f-mono" font-size="9.6" fill="{THEME["text_muted"]}">{esc(lbl)}</text>'
        for wi, lbl in month_labels
    ]

    weekdays_svg = []
    for row_idx, day_lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        wy = grid_y0 + row_idx * step + 9.2
        weekdays_svg.append(
            f'    <text x="{grid_x0 - 9:.1f}" y="{wy:.1f}" text-anchor="end" class="f-mono" font-size="9.2" fill="{THEME["text_muted"]}">{day_lbl}</text>'
        )

    weeks_svg = []
    for wi, week in enumerate(weeks):
        wx = grid_x0 + wi * step
        w_delay = d0 + 0.12 + wi * 0.016
        rects = []
        for day in week:
            row = int(day["weekday"])
            lvl = max(0, min(4, int(day["level"])))
            cy = row * step
            fill = THEME["levels"][lvl]
            stroke = ' stroke="#382557" stroke-width="0.6"' if lvl == 0 else ""

            if lvl == 4 and not static:
                rects.append(
                    f'      <g class="motion-only">\n'
                    f'        <rect x="0" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.6" fill="{fill}">\n'
                    f'          <animate attributeName="fill-opacity" values="1;0.58;1" dur="2.8s" '
                    f'begin="{w_delay + 0.65 + (row * 0.17):.2f}s" repeatCount="indefinite"/>\n'
                    f"        </rect>\n"
                    f"      </g>\n"
                    f'      <rect class="reduced-motion-only" x="0" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.6" fill="{fill}"/>'
                )
            else:
                rects.append(
                    f'      <rect x="0" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.6" fill="{fill}"{stroke}/>'
                )

        weeks_svg.append(
            f'  <g transform="translate({wx:.1f}, {grid_y0:.1f})">\n'
            f'    <g {anim_attrs("anim-fade", w_delay, static, duration=0.38)}>\n'
            + "\n".join(rects)
            + "\n    </g>\n  </g>"
        )

    legend_x = 648
    legend_cells = []
    for i, col in enumerate(THEME["levels"]):
        lx = legend_x + 36 + i * 15
        stroke = ' stroke="#382557" stroke-width="0.6"' if i == 0 else ""
        legend_cells.append(
            f'    <rect x="{lx}" y="35" width="11" height="11" rx="2.5" fill="{col}"{stroke}/>'
        )

    body = f"""  <g {anim_attrs("anim-fade", d0 - 0.05, static, duration=0.45)}>
    <g clip-path="url(#graph-clip)">
      <rect x="0" y="0" width="{w}" height="{h}" rx="20" fill="url(#graph-bg)"/>
      <rect x="0" y="0" width="{w}" height="{h}" fill="url(#graph-glow)"/>
    </g>
    <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20" fill="none" stroke="url(#graph-border)" stroke-width="1.25"/>
  </g>

  <g {anim_attrs("anim-up", d0, static)}>
    <text x="36" y="31" class="f-mono" font-size="10" letter-spacing="1.1" fill="{THEME['brand']}">CONTRIBUTION CALENDAR · BRAND PALETTE</text>
    <text x="36" y="54" class="f-display" font-size="20" fill="{THEME['text']}">{esc(title_line)}</text>
    <text x="{legend_x + 28}" y="44" text-anchor="end" class="f-mono" font-size="9.5" fill="{THEME['text_muted']}">Less</text>
{chr(10).join(legend_cells)}
    <text x="{legend_x + 118}" y="44" class="f-mono" font-size="9.5" fill="{THEME['text_muted']}">More</text>
  </g>

  <g {anim_attrs("anim-fade", d0 + 0.10, static)}>
{chr(10).join(months_svg)}
{chr(10).join(weekdays_svg)}
  </g>

{chr(10).join(weeks_svg)}

  <g {anim_attrs("anim-fade", d0 + 0.35, static)}>
    <text x="46" y="{h - 18}" class="f-mono" font-size="9.6" fill="{THEME['text_muted']}">{esc(range_label)}</text>
    <text x="{w - 30}" y="{h - 18}" text-anchor="end" class="f-mono" font-size="9.6" fill="{THEME['text_muted']}">{esc(footer_right)}</text>
  </g>"""

    return svg_shell(w, h, f"GitHub Contribution Graph — {title_line}", defs, style, body)


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render animated SVG profile cards into cards/.")
    parser.add_argument(
        "--static",
        action="store_true",
        default=os.environ.get("STATIC", "0").strip().lower() in ("1", "true", "yes"),
        help="Render final static frame with no animations (same as STATIC=1).",
    )
    parser.add_argument(
        "--no-portrait",
        action="store_true",
        default=os.environ.get("NO_PORTRAIT", "0").strip().lower() in ("1", "true", "yes"),
        help="Render the hero card without the optional portrait.",
    )
    parser.add_argument(
        "--portrait",
        type=Path,
        default=Path(os.environ.get("PORTRAIT_PATH", str(PORTRAIT_DEFAULT))),
        help="Optional portrait image path (JPEG or PNG).",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DATA_PATH,
        help="Path to contributions JSON file.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=CARDS_DIR,
        help="Output directory for generated SVG cards.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.data.exists():
        raise FileNotFoundError(
            f"Contribution data not found at {args.data}. Run scripts/fetch_contributions.py first."
        )

    data = json.loads(args.data.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    portrait_path = None if args.no_portrait else args.portrait

    outputs: list[tuple[str, str]] = [
        ("hero.svg", render_hero(args.static, portrait_path)),
    ]
    for tile in TILES:
        outputs.append((tile["filename"], render_tile(tile, args.static)))
    outputs.append(("monthly_contributions.svg", render_monthly_chart(data, args.static)))
    for idx, repo in enumerate(FEATURED_REPOS):
        outputs.append((repo["filename"], render_repo_card(repo, idx, args.static)))
    outputs.append(("contribution_graph.svg", render_contribution_graph(data, args.static)))

    mode = "STATIC=1 (final frame)" if args.static else "animated"
    for filename, svg_content in outputs:
        target = args.out / filename
        target.write_text(svg_content, encoding="utf-8")
        display_path = target.relative_to(ROOT) if target.is_relative_to(ROOT) else target
        print(f"  wrote {display_path} ({len(svg_content.encode('utf-8')) / 1024:.1f} KB)")

    display_out = args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out
    print(f"Rendered {len(outputs)} SVG cards into {display_out}/ [{mode}].")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
