#!/usr/bin/env python3
"""Build Sunil Bishnoi's GitHub profile SVGs from live public telemetry.

Python 3 standard library only. Run from the repository root:

    python3 scripts/build_profile.py

Uses GITHUB_TOKEN when set. Falls back to the last verified snapshot if the
GitHub API is offline or rate-limited. Portrait and subset fonts are embedded
so GitHub's image proxy never needs an external URL.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = Path(__file__).resolve().parent / "fonts"
USERNAME = "sunilkbishnoi"
AVATAR_URL = "https://avatars.githubusercontent.com/u/151768792?v=4"
AVATAR_PATH = ASSETS / "avatar.jpg"
CACHE_PATH = ASSETS / "telemetry.json"
IST = timezone(timedelta(hours=5, minutes=30))

FALLBACK = {
    "public_repos": 36,
    "stars": 27,
    "followers": 17,
    "languages": [
        ("JavaScript", 42.9),
        ("TypeScript", 39.0),
        ("HTML", 8.5),
        ("CSS", 6.3),
        ("Kotlin", 2.4),
        ("Other", 0.9),
    ],
    "recent": [
        ("Tauros", "TypeScript"),
        ("Stream-UPI-goal-updater", "TypeScript"),
        ("bishnoisunil", "CSS"),
        ("me", "TypeScript"),
    ],
    "source": "fallback snapshot",
}

BG = "#ffffff"
GLASS = "#ffffff"
INK = "#0f172a"
MUTED = "#334155"
DIM = "#475569"
EMERALD = "#c2410c"
CYAN = "#ea580c"
AQUA = "#fb923c"
INDIGO = "#c2410c"
AMBER = "#c2410c"
PEACH = "#fdba74"
TANGERINE = "#ff6b00"
LABEL = "#9a3412"

LANG_COLORS = {
    "JavaScript": "#ea580c",
    "TypeScript": "#f97316",
    "HTML": "#fb923c",
    "CSS": "#d97706",
    "Python": "#c2410c",
    "Kotlin": "#fdba74",
    "Other": "#94a3b8",
}

AVATAR_B64 = ""
FONT_CSS = ""
CLIP_SEQ = 0


def xml(text: object) -> str:
    return escape(str(text), quote=True)


def next_id(prefix: str) -> str:
    global CLIP_SEQ
    CLIP_SEQ += 1
    return f"{prefix}{CLIP_SEQ}"


def ist_now() -> datetime:
    return datetime.now(IST)


def stamp(dt: datetime | None = None) -> str:
    return (dt or ist_now()).strftime("%d %b %Y · %H:%M IST")


def api_headers() -> dict[str, str]:
    headers = {
        "User-Agent": "sunilkbishnoi-profile-builder",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_json(url: str, retries: int = 4) -> object:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=api_headers())
            with urllib.request.urlopen(req, timeout=25) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in {403, 429, 500, 502, 503, 504} and attempt < retries - 1:
                time.sleep(1.25 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(1.25 * (attempt + 1))
                continue
            raise
    raise last_error or RuntimeError(f"Failed to fetch {url}")


def fetch_paginated(url: str) -> list:
    items: list = []
    page = 1
    while page <= 20:
        sep = "&" if "?" in url else "?"
        chunk = fetch_json(f"{url}{sep}per_page=100&page={page}")
        if not isinstance(chunk, list):
            raise ValueError(f"Expected a list from {url}")
        items.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return items


def language_breakdown(repos: list[dict]) -> list[tuple[str, float]]:
    totals: Counter[str] = Counter()
    fetched_any = False
    attempted = 0
    failed = 0
    for repo in repos:
        if repo.get("fork"):
            continue
        languages_url = repo.get("languages_url")
        if not languages_url:
            continue
        attempted += 1
        try:
            payload = fetch_json(languages_url)
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, OSError):
            failed += 1
            continue
        if not isinstance(payload, dict):
            failed += 1
            continue
        fetched_any = True
        for name, amount in payload.items():
            try:
                totals[str(name)] += int(amount)
            except (TypeError, ValueError):
                continue

    # Partial language crawls skew the bar; fall back if too many repos failed.
    if attempted and failed / attempted > 0.25:
        fetched_any = False
        totals.clear()

    if not fetched_any or not totals:
        primary: Counter[str] = Counter()
        for repo in repos:
            language = repo.get("language")
            if language:
                primary[str(language)] += 1
        if not primary:
            return list(FALLBACK["languages"])
        total = sum(primary.values()) or 1
        ranked = [(name, 100.0 * count / total) for name, count in primary.most_common()]
    else:
        total = sum(totals.values()) or 1
        ranked = [(name, 100.0 * count / total) for name, count in totals.most_common()]

    top = ranked[:5]
    other = sum(pct for _, pct in ranked[5:])
    if other >= 0.05:
        top.append(("Other", other))
    return [(name, round(pct, 1)) for name, pct in top]


def recent_repos(repos: list[dict], limit: int = 4) -> list[tuple[str, str]]:
    ordered = sorted(repos, key=lambda repo: repo.get("pushed_at") or "", reverse=True)
    rows: list[tuple[str, str]] = []
    for repo in ordered:
        if repo.get("fork"):
            continue
        name = str(repo.get("name") or "")
        if not name or name == USERNAME:
            continue
        rows.append((name, str(repo.get("language") or "—")))
        if len(rows) >= limit:
            break
    return rows or list(FALLBACK["recent"])


def fetch_telemetry() -> dict:
    data = {
        "public_repos": FALLBACK["public_repos"],
        "stars": FALLBACK["stars"],
        "followers": FALLBACK["followers"],
        "languages": list(FALLBACK["languages"]),
        "recent": list(FALLBACK["recent"]),
        "source": FALLBACK["source"],
        "synced_at": stamp(),
    }
    try:
        user = fetch_json(f"https://api.github.com/users/{USERNAME}")
        if not isinstance(user, dict):
            raise ValueError("Unexpected user payload")
        repos = fetch_paginated(
            f"https://api.github.com/users/{USERNAME}/repos?type=owner&sort=pushed"
        )
        public_repos = [
            repo for repo in repos if isinstance(repo, dict) and not repo.get("private")
        ]
        data["public_repos"] = int(user.get("public_repos") or len(public_repos))
        data["followers"] = int(user.get("followers") or 0)
        data["stars"] = sum(int(repo.get("stargazers_count") or 0) for repo in public_repos)
        data["languages"] = language_breakdown(public_repos)
        data["recent"] = recent_repos(public_repos)
        data["source"] = "live GitHub API"
        data["synced_at"] = stable_stamp(data)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, KeyError, OSError) as exc:
        print(f"GitHub API unavailable ({exc}); using fallback snapshot.")
        data["synced_at"] = stable_stamp(data)
    write_cache(data)
    return data


def telemetry_fingerprint(data: dict) -> dict:
    return {
        "public_repos": data.get("public_repos"),
        "stars": data.get("stars"),
        "followers": data.get("followers"),
        "languages": data.get("languages"),
        "recent": data.get("recent"),
        "source": data.get("source"),
    }


def load_cache() -> dict:
    if not CACHE_PATH.exists():
        return {}
    try:
        payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def stable_stamp(data: dict) -> str:
    cached = load_cache()
    if cached and telemetry_fingerprint(cached) == telemetry_fingerprint(data):
        previous = cached.get("synced_at")
        if isinstance(previous, str) and previous:
            return previous
    return stamp()


def write_cache(data: dict) -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def ensure_avatar() -> str:
    ASSETS.mkdir(parents=True, exist_ok=True)
    if AVATAR_PATH.exists():
        saved = AVATAR_PATH.read_bytes()
        if saved.startswith(b"\xff\xd8"):
            return base64.b64encode(saved).decode("ascii")
    data = b""
    try:
        req = urllib.request.Request(
            AVATAR_URL,
            headers={"User-Agent": "sunilkbishnoi-profile-builder", "Accept": "image/jpeg"},
        )
        with urllib.request.urlopen(req, timeout=20) as response:
            data = response.read()
        if data.startswith(b"\xff\xd8"):
            AVATAR_PATH.write_bytes(data)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"Avatar download unavailable ({exc}); using saved portrait.")
    if not data.startswith(b"\xff\xd8"):
        raise SystemExit("Portrait missing: expected assets/avatar.jpg")
    return base64.b64encode(data).decode("ascii")


def load_font_css() -> str:
    faces = [
        ("SBSans", FONTS / "inter-regular.ttf", 400),
        ("SBSans", FONTS / "inter-bold.ttf", 700),
        ("SBMono", FONTS / "jetbrains-regular.ttf", 400),
    ]
    chunks = []
    for family, path, weight in faces:
        if not path.exists():
            raise SystemExit(f"Missing embedded font: {path}")
        payload = base64.b64encode(path.read_bytes()).decode("ascii")
        chunks.append(
            "@font-face{"
            f"font-family:{family};font-weight:{weight};font-style:normal;"
            f"src:url(data:font/ttf;base64,{payload}) format('truetype');"
            "}"
        )
    return "".join(chunks)


def shared_css() -> str:
    return """
      .sans { font-family: SBSans, Inter, 'Segoe UI', Helvetica, Arial, sans-serif; }
      .mono { font-family: SBMono, ui-monospace, 'Cascadia Code', Menlo, Consolas, monospace; }
      .pulse { animation: pulse 2s ease-in-out infinite; }
      .orb-a { animation: driftA 14s ease-in-out infinite; }
      .orb-b { animation: driftB 17s ease-in-out infinite; }
      .orb-c { animation: driftC 19s ease-in-out infinite; }
      .scan { animation: scan 3.6s ease-in-out infinite; }
      .wave { animation: wave 2.8s linear infinite; }
      .shimmer { animation: shimmer 4.8s linear infinite; }
      .blink { animation: blink 1s steps(2, end) infinite; }
      @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.28} }
      @keyframes driftA { 0%,100%{transform:translate(0,0)} 50%{transform:translate(42px,16px)} }
      @keyframes driftB { 0%,100%{transform:translate(0,0)} 50%{transform:translate(-34px,24px)} }
      @keyframes driftC { 0%,100%{transform:translate(0,0)} 50%{transform:translate(26px,-22px)} }
      @keyframes scan { 0%,100%{opacity:.55} 50%{opacity:1} }
      @keyframes wave { from{stroke-dashoffset:0} to{stroke-dashoffset:-240} }
      @keyframes shimmer { from{transform:translateX(-180px)} to{transform:translateX(760px)} }
      @keyframes blink { 0%,49%{opacity:1} 50%,100%{opacity:0} }
    """


def glass_defs(width: int, height: int) -> str:
    return f"""
    <linearGradient id="canvas" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff"/>
      <stop offset="100%" stop-color="#fff7ed"/>
    </linearGradient>
    <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.95"/>
      <stop offset="28%" stop-color="#f97316" stop-opacity="0.35"/>
      <stop offset="62%" stop-color="#ffffff" stop-opacity="0.60"/>
      <stop offset="100%" stop-color="#fdba74" stop-opacity="0.55"/>
    </linearGradient>
    <linearGradient id="topSheen" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.72"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="prism" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ff6b00"/>
      <stop offset="50%" stop-color="#ffffff"/>
      <stop offset="100%" stop-color="#f97316"/>
    </linearGradient>
    <linearGradient id="titleGlow" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#ea580c"/>
      <stop offset="55%" stop-color="#f97316"/>
      <stop offset="100%" stop-color="#d97706"/>
    </linearGradient>
    <linearGradient id="barShine" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <filter id="aurora" x="-35%" y="-35%" width="170%" height="170%">
      <feGaussianBlur stdDeviation="28"/>
    </filter>
    <filter id="softGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="10"/>
    </filter>
    <filter id="lift" x="-20%" y="-20%" width="140%" height="150%">
      <feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#ea580c" flood-opacity="0.12"/>
    </filter>
    <clipPath id="frame">
      <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="28"/>
    </clipPath>
    """


def wrap_svg(width: int, height: int, title: str, desc: str, body: str, extra_defs: str = "") -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">{xml(title)}</title>
  <desc id="desc">{xml(desc)}</desc>
  <defs>
    {glass_defs(width, height)}
    {extra_defs}
  </defs>
  <style>
    {FONT_CSS}
    {shared_css()}
  </style>
  <rect width="{width}" height="{height}" rx="28" fill="url(#canvas)"/>
  <g clip-path="url(#frame)">
    <g filter="url(#aurora)">
      <ellipse class="orb-a" cx="90" cy="40" rx="210" ry="120" fill="{TANGERINE}" opacity="0.42"/>
      <ellipse class="orb-b" cx="1120" cy="70" rx="230" ry="140" fill="{CYAN}" opacity="0.38"/>
      <ellipse class="orb-c" cx="640" cy="{height + 10}" rx="280" ry="130" fill="{AQUA}" opacity="0.34"/>
      <ellipse class="orb-a" cx="980" cy="{height * 0.62:.0f}" rx="160" ry="90" fill="{PEACH}" opacity="0.46"/>
    </g>
    {body}
  </g>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="28" fill="none" stroke="url(#rim)" stroke-width="1.25"/>
</svg>
"""


def glass_panel(x: float, y: float, w: float, h: float, rx: float = 18) -> str:
    clip = next_id("glass")
    sheen_h = max(16.0, h * 0.15)
    return f"""
      <g filter="url(#lift)">
        <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{GLASS}" fill-opacity="0.74"/>
        <clipPath id="{clip}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/></clipPath>
        <g clip-path="url(#{clip})">
          <rect x="{x}" y="{y}" width="{w}" height="{sheen_h:.1f}" fill="url(#topSheen)"/>
        </g>
        <rect x="{x + 0.6}" y="{y + 0.6}" width="{w - 1.2}" height="{h - 1.2}" rx="{rx}" fill="none" stroke="url(#rim)" stroke-width="1.25"/>
        <rect x="{x + 2.4}" y="{y + 2.4}" width="{w - 4.8}" height="{h - 4.8}" rx="{max(rx - 2, 8)}" fill="none" stroke="rgba(249,115,22,0.16)" stroke-width="1"/>
      </g>
    """


def pill_width(label: str) -> float:
    return 26 + len(label) * 7.35


def pill(x: float, y: float, label: str, accent: str | None = None, glow: bool = False) -> str:
    width = pill_width(label)
    delay = "animation-delay:.2s" if glow else ""
    stroke = accent or "rgba(194,65,12,0.42)"
    # Keep SVG translate on the outer group. CSS transform animations on the
    # same node override that translate and shove pills to the canvas origin.
    return f"""
      <g transform="translate({x:.1f},{y:.1f})">
        <g class="{'scan' if glow else ''}" style="{delay}">
          <rect width="{width:.1f}" height="28" rx="14" fill="#ffffff" fill-opacity="0.88" stroke="{stroke}" stroke-opacity="0.7"/>
          <text class="sans" x="13" y="19" fill="{INK}" font-size="12.5">{xml(label)}</text>
        </g>
      </g>
    """


def icon_badge(x: float, y: float, color: str, kind: str) -> str:
    glyphs = {
        "shield": '<path d="M12 3.2 19 6v5.1c0 4.3-2.9 7.3-7 8.7-4.1-1.4-7-4.4-7-8.7V6l7-2.8Z" fill="none" stroke="currentColor" stroke-width="1.7"/>',
        "target": '<circle cx="12" cy="12" r="7.2" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="12" r="2.2" fill="currentColor"/><path d="M12 2.8v3.1M12 18.1v3.1M2.8 12h3.1M18.1 12h3.1" stroke="currentColor" stroke-width="1.7"/>',
        "bolt": '<path d="M13.2 2.8 6.4 13.1h5.1L10.6 21.2l7.2-11.1h-5.2L13.2 2.8Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>',
        "radar": '<circle cx="12" cy="12" r="7.4" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="12" r="3.4" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M12 12 18.2 7.4" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/>',
        "terminal": '<rect x="3.4" y="5" width="17.2" height="14" rx="2.4" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="m7 10 2.6 2.2L7 14.4M12.2 14.6h4.6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
        "wave": '<path d="M3 12c2.2-4.4 4.2-4.4 6.4 0s4.2 4.4 6.4 0 4.2-4.4 6.2 0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
    }
    return f"""
      <g transform="translate({x},{y})" color="{color}">
        <rect width="36" height="36" rx="12" fill="#ffffff" fill-opacity="0.86" stroke="{color}" stroke-opacity="0.55"/>
        <g transform="translate(6,6)">{glyphs[kind]}</g>
      </g>
    """


def portrait(cx: float, cy: float, radius: float, clip_id: str) -> str:
    href = f"data:image/jpeg;base64,{AVATAR_B64}"
    size = radius * 2
    return f"""
      <g>
        <circle cx="{cx}" cy="{cy}" r="{radius + 16}" fill="{CYAN}" opacity="0.22" filter="url(#softGlow)"/>
        <g transform="translate({cx},{cy})">
          <g>
            <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="11s" repeatCount="indefinite"/>
            <circle r="{radius + 10}" fill="none" stroke="url(#prism)" stroke-width="2.6" stroke-dasharray="42 16" opacity="0.95"/>
          </g>
        </g>
        <circle cx="{cx}" cy="{cy}" r="{radius + 4}" fill="#ffffff" fill-opacity="0.72" stroke="url(#rim)" stroke-width="1.25"/>
        <image href="{href}" xlink:href="{href}" x="{cx - radius}" y="{cy - radius}" width="{size}" height="{size}" clip-path="url(#{clip_id})" preserveAspectRatio="xMidYMid slice"/>
        <circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="rgba(249,115,22,0.35)" stroke-width="1.1"/>
      </g>
    """


def hero_svg() -> str:
    width, height = 1200, 612
    extra = """
    <clipPath id="heroAvatar">
      <circle cx="958" cy="168" r="78"/>
    </clipPath>
    """
    whoami = "$ whoami → network · data-center · iam · blue/red ops"
    cursor_x = 48 + len(whoami) * 9.05 + 6
    pills = [
        (48, "IndianOil · Gujarat Refinery"),
        (292, "Ex-iSecurify"),
        (430, "B.Tech CSE · 8.23 CGPA"),
    ]
    pill_markup = "".join(pill(x, 392, label, CYAN) for x, label in pills)
    body = f"""
      {glass_panel(24, 24, 1152, 564, 24)}
      <g transform="translate(48,48)">
        <rect width="292" height="32" rx="16" fill="#ffffff" fill-opacity="0.84" stroke="{EMERALD}" stroke-opacity="0.55"/>
        <circle class="pulse" cx="16" cy="16" r="4.4" fill="{EMERALD}"/>
        <text class="mono" x="28" y="21" fill="{INK}" font-size="12">LIVE · INDIANOIL GUJARAT REFINERY</text>
      </g>
      <text class="sans" x="48" y="142" fill="{INK}" font-size="42" font-weight="700">Sunil Kumar Bishnoi</text>
      <text class="sans" x="48" y="178" fill="url(#titleGlow)" font-size="20" font-weight="700">Cybersecurity &amp; Infrastructure · SOC / VAPT / Cloud Security</text>
      <text class="sans" x="48" y="210" fill="{MUTED}" font-size="16">Network · Data Center · IAM at IndianOil, building toward cloud security.</text>
      <text class="sans" x="48" y="238" fill="{DIM}" font-size="14">Vadodara, Gujarat, India · English · Hindi · Gujarati</text>
      <text class="mono" x="48" y="292" fill="{LABEL}" font-size="15">{xml(whoami)}</text>
      <rect class="blink" x="{cursor_x:.1f}" y="278" width="8" height="16" fill="{EMERALD}"/>
      {pill_markup}
      <text class="sans" x="48" y="468" fill="{INK}" font-size="22" font-weight="700">Less noise, more signal.</text>
      <text class="sans" x="48" y="500" fill="{DIM}" font-size="14">ITM (SLS) Baroda University · CEH v13 AI · THM 365-day streak</text>
      <text class="mono" x="48" y="548" fill="{LABEL}" font-size="13">resume.sunilbishnoi.in · contact@sunilbishnoi.in</text>

      {portrait(958, 168, 78, "heroAvatar")}
      <text class="sans" x="958" y="274" text-anchor="middle" fill="{INK}" font-size="15" font-weight="700">@sunilkbishnoi</text>

      {glass_panel(748, 304, 396, 252, 20)}
      <text class="mono" x="772" y="336" fill="{LABEL}" font-size="12">SOC SIGNAL · LIVE</text>
      <g transform="translate(848,430)">
        <circle r="62" fill="none" stroke="rgba(194,65,12,0.28)"/>
        <circle r="40" fill="none" stroke="rgba(194,65,12,0.22)"/>
        <circle r="18" fill="none" stroke="rgba(194,65,12,0.2)"/>
        <g>
          <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="6.5s" repeatCount="indefinite"/>
          <path d="M0 0 L0 -62 A62 62 0 0 1 40 -47 Z" fill="{EMERALD}" opacity="0.22"/>
          <line x1="0" y1="0" x2="0" y2="-62" stroke="{EMERALD}" stroke-width="1.6"/>
        </g>
        <circle class="pulse" r="3.4" fill="{EMERALD}"/>
      </g>
      <path class="wave" d="M980 392 C 996 372, 1012 412, 1028 392 S 1060 372, 1076 392 S 1108 412, 1124 392" fill="none" stroke="{CYAN}" stroke-width="2" stroke-dasharray="10 8"/>
      <text class="sans" x="980" y="448" fill="{INK}" font-size="14" font-weight="700">THM 365d</text>
      <text class="sans" x="980" y="474" fill="{MUTED}" font-size="13">CEH v13 AI labs</text>
      <text class="sans" x="980" y="500" fill="{MUTED}" font-size="13">HTB Academy</text>
      <text class="mono" x="980" y="530" fill="{DIM}" font-size="12">Vadodara, India</text>
    """
    return wrap_svg(
        width,
        height,
        "Sunil Kumar Bishnoi — Cybersecurity and Infrastructure",
        "Liquid-glass hero for Sunil Kumar Bishnoi with portrait, IndianOil role, and live SOC signal widget.",
        body,
        extra,
    )


def domains_svg() -> str:
    width, height = 1200, 548
    cards = [
        ("01", "Defend", EMERALD, "shield", "SIEM monitoring, log correlation,", "threat hunting and incident response.", ["Splunk", "Wazuh", "EDR", "Snort"]),
        ("02", "Attack", AMBER, "target", "VAPT, web and network pentesting,", "OWASP Top 10 assessments.", ["Burp Suite", "Nmap", "ZAP", "Nessus"]),
        ("03", "Automate", CYAN, "bolt", "Security ops scripting and tooling", "for parsing, triage, and reporting.", ["Python", "Bash", "TypeScript", "Docker"]),
        ("04", "Research", AQUA, "radar", "Cyber R&D, Home SOC Lab,", "write-ups and continuous labs.", ["Wazuh", "Sysmon", "Ubuntu", "Win10"]),
    ]
    blocks = []
    for index, (num, title, color, icon, line1, line2, tools) in enumerate(cards):
        col = index % 2
        row = index // 2
        x = 36 + col * 576
        y = 112 + row * 204
        tool_pills = []
        tx = x + 24
        for tool in tools:
            tool_pills.append(pill(tx, y + 150, tool, color, glow=True))
            tx += pill_width(tool) + 10
        blocks.append(
            f"""
            {glass_panel(x, y, 552, 188, 20)}
            {icon_badge(x + 22, y + 20, color, icon)}
            <text class="sans" x="{x + 70}" y="{y + 44}" fill="{LABEL}" font-size="15" font-weight="700">{num}  {xml(title)}</text>
            <rect class="scan" x="{x + 430}" y="{y + 32}" width="92" height="6" rx="3" fill="{color}" opacity="0.85"/>
            <text class="sans" x="{x + 24}" y="{y + 86}" fill="{INK}" font-size="18">{xml(line1)}</text>
            <text class="sans" x="{x + 24}" y="{y + 112}" fill="{MUTED}" font-size="16">{xml(line2)}</text>
            {''.join(tool_pills)}
            """
        )
    body = f"""
      <text class="mono" x="40" y="46" fill="{LABEL}" font-size="13">OPERATING DOMAINS</text>
      <text class="sans" x="40" y="84" fill="{INK}" font-size="28" font-weight="700">Four domains. One goal — ship secure systems.</text>
      {''.join(blocks)}
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi operational domains",
        "Defend, Attack, Automate, and Research domains with glass icon badges and tool pills.",
        body,
    )


def arsenal_svg() -> str:
    width, height = 1200, 548
    columns = [
        ("SIEM & Defense", EMERALD, "shield", ["Splunk", "Wazuh", "EDR", "Snort", "pfSense"]),
        ("Offensive & VAPT", AMBER, "target", ["Burp Suite", "Nmap", "Metasploit", "OWASP ZAP", "Nessus", "OpenVAS"]),
        ("Scripting & Dev", CYAN, "terminal", ["Python", "Bash", "TypeScript", "Linux CLI", "Git", "Docker"]),
        ("Network & Forensics", AQUA, "wave", ["Wireshark", "Autopsy", "Volatility", "Maltego", "Aircrack-ng", "Hydra"]),
    ]
    cols = []
    for index, (title, color, icon, tools) in enumerate(columns):
        x = 36 + index * 288
        chips = []
        y = 196
        for tool_index, tool in enumerate(tools):
            chips.append(pill(x + 18, y, tool, color, glow=tool_index % 2 == 0))
            y += 42
        cols.append(
            f"""
            {glass_panel(x, 112, 272, 400, 20)}
            <rect x="{x}" y="112" width="6" height="400" rx="3" fill="{color}" opacity="0.85"/>
            {icon_badge(x + 20, 132, color, icon)}
            <text class="sans" x="{x + 66}" y="156" fill="{LABEL}" font-size="14" font-weight="700">{xml(title)}</text>
            {''.join(chips)}
            """
        )
    body = f"""
      <text class="mono" x="40" y="46" fill="{LABEL}" font-size="13">FIELD ARSENAL</text>
      <text class="sans" x="40" y="84" fill="{INK}" font-size="28" font-weight="700">Tools stay quiet. Findings stay sharp.</text>
      {''.join(cols)}
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi security and engineering toolkit",
        "Categorized liquid-glass toolkit covering SIEM, VAPT, scripting, and network forensics.",
        body,
    )


def telemetry_svg(data: dict) -> str:
    width, height = 1200, 640
    extra = """
    <clipPath id="teleAvatar">
      <circle cx="1118" cy="62" r="28"/>
    </clipPath>
    <clipPath id="langBar">
      <rect x="56" y="318" width="680" height="14" rx="7"/>
    </clipPath>
    """
    stats = [
        ("Public repos", str(data["public_repos"]), "On GitHub"),
        ("Repo stars", str(data["stars"]), "Received"),
        ("Followers", str(data["followers"]), "GitHub"),
        ("THM streak", "365d", "TryHackMe"),
    ]
    tiles = []
    for index, (label, value, sub) in enumerate(stats):
        x = 36 + index * 288
        tiles.append(
            f"""
            {glass_panel(x, 124, 272, 118, 20)}
            <text class="sans" x="{x + 20}" y="156" fill="{DIM}" font-size="13">{label}</text>
            <text class="sans" x="{x + 20}" y="200" fill="{INK}" font-size="36" font-weight="700">{xml(value)}</text>
            <text class="sans" x="{x + 20}" y="224" fill="{LABEL}" font-size="13">{sub}</text>
            """
        )

    lang_rows = []
    cursor = 0.0
    legend = []
    languages = list(data["languages"][:6])
    raw_widths = [680 * (max(pct, 0.0) / 100.0) for _, pct in languages]
    scale = 680 / sum(raw_widths) if raw_widths and sum(raw_widths) > 680 else 1.0
    for index, ((name, pct), raw_w) in enumerate(zip(languages, raw_widths)):
        color = LANG_COLORS.get(name, DIM)
        remaining = 680 - cursor
        seg_w = remaining if index == len(languages) - 1 else max(4.0, raw_w * scale)
        seg_w = min(seg_w, remaining)
        lang_rows.append(
            f'<rect x="{56 + cursor:.1f}" y="318" width="{seg_w:.1f}" height="14" fill="{color}"/>'
        )
        legend.append(
            f'<g transform="translate({56 + (index % 3) * 220},{356 + (index // 3) * 28})">'
            f'<rect width="10" height="10" rx="3" fill="{color}"/>'
            f'<text class="sans" x="18" y="10" fill="{MUTED}" font-size="13">{xml(name)}  {pct:.1f}%</text>'
            f"</g>"
        )
        cursor += seg_w

    recent_rows = []
    for index, (name, language) in enumerate(data["recent"][:4]):
        y = 318 + index * 40
        recent_rows.append(
            f"""
            <g transform="translate(796,{y})">
              <rect width="348" height="32" rx="16" fill="#ffffff" fill-opacity="0.84" stroke="rgba(249,115,22,0.28)"/>
              <circle class="pulse" cx="16" cy="16" r="3.4" fill="{EMERALD}" style="animation-delay:{index * 0.2}s"/>
              <text class="sans" x="30" y="21" fill="{INK}" font-size="13">{xml(name[:22])}</text>
              <text class="sans" x="332" y="21" text-anchor="end" fill="{DIM}" font-size="12">{xml(language)}</text>
            </g>
            """
        )

    spark = "M56 556 C 88 540, 118 572, 150 554 S 206 536, 240 556 S 296 576, 332 552 S 388 534, 424 556 S 480 576, 516 552 S 572 536, 608 556 S 664 574, 700 552 S 728 544, 736 556"
    body = f"""
      <text class="mono" x="40" y="50" fill="{LABEL}" font-size="13">OPERATOR DOSSIER</text>
      <text class="sans" x="40" y="88" fill="{INK}" font-size="28" font-weight="700">GitHub telemetry and field credentials.</text>
      <g transform="translate(900,42)">
        <rect width="108" height="30" rx="15" fill="#ffffff" fill-opacity="0.86" stroke="{EMERALD}" stroke-opacity="0.5"/>
        <circle class="pulse" cx="16" cy="15" r="4" fill="{EMERALD}"/>
        <text class="sans" x="28" y="20" fill="{INK}" font-size="13">Synced</text>
      </g>
      {portrait(1118, 62, 28, "teleAvatar")}
      {''.join(tiles)}
      {glass_panel(36, 262, 724, 196, 20)}
      <text class="sans" x="56" y="294" fill="{DIM}" font-size="13">Top languages · public repos</text>
      <rect x="56" y="318" width="680" height="14" rx="7" fill="rgba(15,23,42,0.08)"/>
      <g clip-path="url(#langBar)">
        {''.join(lang_rows)}
        <rect class="shimmer" x="56" y="318" width="90" height="14" fill="url(#barShine)"/>
      </g>
      {''.join(legend)}
      {glass_panel(776, 262, 388, 196, 20)}
      <text class="sans" x="796" y="294" fill="{DIM}" font-size="13">Recent public pushes</text>
      {''.join(recent_rows)}
      {glass_panel(36, 478, 724, 126, 20)}
      <clipPath id="waveClip"><rect x="48" y="518" width="700" height="72" rx="12"/></clipPath>
      <text class="sans" x="56" y="508" fill="{DIM}" font-size="13">Live activity wave</text>
      <g clip-path="url(#waveClip)">
        <path class="wave" d="{spark}" fill="none" stroke="{CYAN}" stroke-width="2.4" stroke-dasharray="12 8"/>
        <path d="{spark}" fill="none" stroke="{EMERALD}" stroke-width="1.2" opacity="0.45"/>
      </g>
      {glass_panel(776, 478, 388, 126, 20)}
      <text class="sans" x="796" y="508" fill="{LABEL}" font-size="13" font-weight="700">CEH v13 AI · EC-Council · Oct 2026</text>
      <text class="sans" x="796" y="532" fill="{MUTED}" font-size="12">THM 365d · HTB Academy · Entra ID</text>
      <text class="sans" x="796" y="554" fill="{MUTED}" font-size="12">Google Cybersecurity · Microsoft Sentinel</text>
      <text class="sans" x="796" y="578" fill="{LABEL}" font-size="12">Synced · {xml(data["synced_at"])}</text>
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi operator dossier and GitHub telemetry",
        f"Live GitHub telemetry: {data['public_repos']} public repositories, {data['stars']} stars, {data['followers']} followers. Last synced {data['synced_at']}.",
        body,
        extra,
    )


def connect_svg() -> str:
    width, height = 1200, 280
    body = f"""
      {glass_panel(24, 24, 1152, 232, 24)}
      <text class="mono" x="56" y="72" fill="{LABEL}" font-size="13">OPEN CHANNEL</text>
      <g transform="translate(1028,50)">
        <rect width="96" height="30" rx="15" fill="#ffffff" fill-opacity="0.86" stroke="{EMERALD}" stroke-opacity="0.5"/>
        <circle class="pulse" cx="16" cy="15" r="4" fill="{EMERALD}"/>
        <text class="sans" x="28" y="20" fill="{INK}" font-size="13">Open</text>
      </g>
      <text class="sans" x="56" y="132" fill="{INK}" font-size="36" font-weight="700">Less noise, more signal.</text>
      <text class="sans" x="56" y="170" fill="{MUTED}" font-size="18">Open to security engineering, SOC, and cloud security collaborations.</text>
      <text class="sans" x="56" y="204" fill="{DIM}" font-size="14">sunilbishnoi.in · resume.sunilbishnoi.in · LinkedIn · TryHackMe</text>
      <text class="sans" x="56" y="228" fill="{LABEL}" font-size="14">X @_sunilbishnoi_ · github.com/sunilkbishnoi · contact@sunilbishnoi.in</text>
      <path class="wave" d="M900 168 C 924 148, 948 188, 972 168 S 1020 148, 1044 168 S 1092 188, 1116 168" fill="none" stroke="{CYAN}" stroke-width="2.2" stroke-dasharray="10 8"/>
    """
    return wrap_svg(
        width,
        height,
        "Less noise, more signal",
        "Open to security engineering, SOC, and cloud security collaborations with Sunil Kumar Bishnoi. Connect via portfolio, resume, LinkedIn, X, TryHackMe, GitHub, and email.",
        body,
    )


def button_svg(label: str, accent: str) -> str:
    width = 42 + len(label) * 8.8
    height = 42
    bold = base64.b64encode((FONTS / "inter-bold.ttf").read_bytes()).decode("ascii")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height}" viewBox="0 0 {width:.0f} {height}" role="img" aria-label="{xml(label)}">
  <defs>
    <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.95"/>
      <stop offset="50%" stop-color="#f97316" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#fdba74" stop-opacity="0.55"/>
    </linearGradient>
    <linearGradient id="topSheen" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <style>
    @font-face{{font-family:SBSans;font-weight:700;src:url(data:font/ttf;base64,{bold}) format('truetype');}}
    .sans{{font-family:SBSans, Inter, 'Segoe UI', Helvetica, Arial, sans-serif;}}
  </style>
  <rect x="1" y="1" width="{width - 2:.0f}" height="40" rx="20" fill="#ffffff" fill-opacity="0.92"/>
  <rect x="1" y="1" width="{width - 2:.0f}" height="12" rx="20" fill="url(#topSheen)"/>
  <rect x="1.2" y="1.2" width="{width - 2.4:.0f}" height="39.6" rx="19.5" fill="none" stroke="rgba(249,115,22,0.42)" stroke-width="1.25"/>
  <circle cx="18" cy="21" r="4" fill="{accent}"/>
  <text class="sans" x="30" y="26.5" fill="#0f172a" font-size="14" font-weight="700">{xml(label)}</text>
</svg>
"""


def write_svg(name: str, content: str) -> Path:
    ASSETS.mkdir(parents=True, exist_ok=True)
    path = ASSETS / name
    path.write_text(content, encoding="utf-8")
    ET.parse(path)
    return path


def main() -> None:
    global AVATAR_B64, FONT_CSS, CLIP_SEQ
    CLIP_SEQ = 0
    AVATAR_B64 = ensure_avatar()
    FONT_CSS = load_font_css()
    telemetry = fetch_telemetry()
    outputs = {
        "hero.svg": hero_svg(),
        "domains.svg": domains_svg(),
        "arsenal.svg": arsenal_svg(),
        "telemetry.svg": telemetry_svg(telemetry),
        "connect.svg": connect_svg(),
        "btn-resume.svg": button_svg("Resume", CYAN),
        "btn-portfolio.svg": button_svg("Portfolio", EMERALD),
        "btn-linkedin.svg": button_svg("LinkedIn", INDIGO),
        "btn-tryhackme.svg": button_svg("TryHackMe", AMBER),
        "btn-x.svg": button_svg("X", AQUA),
        "btn-email.svg": button_svg("Email", EMERALD),
    }
    for name, content in outputs.items():
        path = write_svg(name, content)
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.1f} KB")
    print(
        "telemetry:",
        telemetry["source"],
        f"repos={telemetry['public_repos']}",
        f"stars={telemetry['stars']}",
        f"followers={telemetry['followers']}",
        f"synced={telemetry['synced_at']}",
    )


if __name__ == "__main__":
    main()
