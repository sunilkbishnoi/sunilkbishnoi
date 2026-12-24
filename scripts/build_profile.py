#!/usr/bin/env python3
"""Build Sunil Bishnoi's GitHub profile SVGs from live public telemetry.

Python 3 standard library only. Run from the repository root:

    python3 scripts/build_profile.py

Uses GITHUB_TOKEN when set. Falls back to the last verified snapshot if the
GitHub API is offline or rate-limited. The portrait is embedded from
assets/avatar.jpg so GitHub's image proxy never needs an external URL.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USERNAME = "sunilkbishnoi"
AVATAR_URL = "https://avatars.githubusercontent.com/u/151768792?v=4"
AVATAR_PATH = ASSETS / "avatar.jpg"
IST = timezone(timedelta(hours=5, minutes=30))

FALLBACK = {
    "public_repos": 36,
    "stars": 27,
    "followers": 17,
    "languages": [
        ("JavaScript", 43.1),
        ("TypeScript", 39.2),
        ("HTML", 8.5),
        ("CSS", 6.3),
        ("Kotlin", 2.4),
        ("Other", 0.5),
    ],
    "recent": [
        ("Tauros", "TypeScript"),
        ("Stream-UPI-goal-updater", "TypeScript"),
        ("bishnoisunil", "CSS"),
        ("me", "TypeScript"),
    ],
    "source": "fallback snapshot",
}

BG = "#05070d"
INK = "#f4f7fb"
MUTED = "#b7c2d4"
DIM = "#8b97ab"
EMERALD = "#10b981"
CYAN = "#38bdf8"
INDIGO = "#6366f1"
AMBER = "#f59e0b"
ICE = "#e8f4ff"

FONT_SANS = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_SERIF = "Georgia, 'Times New Roman', Times, serif"
FONT_MONO = "ui-monospace, 'Cascadia Code', 'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', monospace"

LANG_COLORS = {
    "JavaScript": AMBER,
    "TypeScript": CYAN,
    "HTML": EMERALD,
    "CSS": "#7dd3fc",
    "Python": "#34d399",
    "Kotlin": "#a78bfa",
    "Other": DIM,
}

AVATAR_B64 = ""


def xml(text: object) -> str:
    return escape(str(text), quote=True)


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


def fetch_json(url: str) -> object:
    req = urllib.request.Request(url, headers=api_headers())
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.load(response)


def fetch_paginated(url: str) -> list:
    items: list = []
    page = 1
    while True:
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
    for repo in repos:
        if repo.get("fork"):
            continue
        languages_url = repo.get("languages_url")
        if not languages_url:
            continue
        try:
            payload = fetch_json(languages_url)
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, OSError):
            continue
        if not isinstance(payload, dict):
            continue
        fetched_any = True
        for name, amount in payload.items():
            try:
                totals[str(name)] += int(amount)
            except (TypeError, ValueError):
                continue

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
        data["synced_at"] = stamp()
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, KeyError, OSError) as exc:
        print(f"GitHub API unavailable ({exc}); using fallback snapshot.")
    return data


def ensure_avatar() -> str:
    ASSETS.mkdir(parents=True, exist_ok=True)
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
    if not data and AVATAR_PATH.exists():
        data = AVATAR_PATH.read_bytes()
    if not data.startswith(b"\xff\xd8"):
        raise SystemExit("Portrait missing: expected assets/avatar.jpg")
    return base64.b64encode(data).decode("ascii")


def shared_css() -> str:
    return """
      .sans { font-family: Inter, 'Segoe UI', Helvetica, Arial, sans-serif; }
      .serif { font-family: Georgia, 'Times New Roman', Times, serif; }
      .mono { font-family: ui-monospace, 'Cascadia Code', 'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', monospace; }
      .pulse { animation: pulse 2.2s ease-in-out infinite; }
      .orb-a { animation: driftA 16s ease-in-out infinite; }
      .orb-b { animation: driftB 19s ease-in-out infinite; }
      .orb-c { animation: driftC 22s ease-in-out infinite; }
      .shimmer { animation: shimmer 7.5s ease-in-out infinite; }
      @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.35; }
      }
      @keyframes driftA {
        0%, 100% { transform: translate(0, 0); }
        50% { transform: translate(36px, 18px); }
      }
      @keyframes driftB {
        0%, 100% { transform: translate(0, 0); }
        50% { transform: translate(-28px, 22px); }
      }
      @keyframes driftC {
        0%, 100% { transform: translate(0, 0); }
        50% { transform: translate(22px, -26px); }
      }
      @keyframes shimmer {
        0% { transform: translateX(-420px); opacity: 0; }
        18% { opacity: 0.55; }
        55% { transform: translateX(980px); opacity: 0.2; }
        100% { transform: translateX(1280px); opacity: 0; }
      }
    """


def glass_defs(width: int, height: int) -> str:
    return f"""
    <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.55"/>
      <stop offset="28%" stop-color="#38bdf8" stop-opacity="0.28"/>
      <stop offset="68%" stop-color="#10b981" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0.04"/>
    </linearGradient>
    <linearGradient id="sheen" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.26"/>
      <stop offset="24%" stop-color="#ffffff" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="glassTint" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#0b1220" stop-opacity="0.28"/>
    </linearGradient>
    <linearGradient id="shimmerGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <filter id="aurora" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="46"/>
    </filter>
    <filter id="lift" x="-20%" y="-20%" width="140%" height="150%">
      <feDropShadow dx="0" dy="14" stdDeviation="16" flood-color="#000000" flood-opacity="0.38"/>
    </filter>
    <filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="18"/>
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
    {shared_css()}
  </style>
  <rect width="{width}" height="{height}" rx="28" fill="{BG}"/>
  <g clip-path="url(#frame)">
    <g filter="url(#aurora)">
      <circle class="orb-a" cx="160" cy="70" r="170" fill="{CYAN}" opacity="0.34"/>
      <circle class="orb-b" cx="1040" cy="90" r="190" fill="{INDIGO}" opacity="0.30"/>
      <circle class="orb-c" cx="620" cy="{height - 20}" r="210" fill="{EMERALD}" opacity="0.22"/>
      <circle class="orb-a" cx="900" cy="{height * 0.55:.0f}" r="120" fill="{ICE}" opacity="0.10"/>
    </g>
    {body}
    <rect class="shimmer" x="0" y="0" width="180" height="{height}" fill="url(#shimmerGrad)"/>
  </g>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="28" fill="none" stroke="url(#rim)" stroke-width="1.4"/>
</svg>
"""


def glass_panel(x: float, y: float, w: float, h: float, rx: float = 18) -> str:
    return f"""
      <g filter="url(#lift)">
        <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="rgba(255,255,255,0.07)"/>
        <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="url(#glassTint)"/>
        <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="url(#sheen)"/>
        <rect x="{x + 0.6}" y="{y + 0.6}" width="{w - 1.2}" height="{h - 1.2}" rx="{rx}" fill="none" stroke="url(#rim)" stroke-width="1.15"/>
      </g>
    """


def status_pill(x: int, y: int, label: str, color: str = EMERALD) -> str:
    width = 28 + len(label) * 7.6
    return f"""
      <g transform="translate({x},{y})">
        <rect width="{width:.0f}" height="30" rx="15" fill="rgba(255,255,255,0.08)" stroke="rgba(255,255,255,0.22)"/>
        <circle class="pulse" cx="15" cy="15" r="4.2" fill="{color}"/>
        <text class="sans" x="26" y="20" fill="{INK}" font-size="12" font-weight="600">{xml(label)}</text>
      </g>
    """


def pill(x: float, y: float, label: str) -> str:
    width = 22 + len(label) * 7.35
    return f"""
      <g transform="translate({x:.1f},{y:.1f})">
        <rect width="{width:.1f}" height="30" rx="15" fill="rgba(255,255,255,0.08)" stroke="rgba(255,255,255,0.18)"/>
        <text class="sans" x="12" y="20" fill="{INK}" font-size="13">{xml(label)}</text>
      </g>
    """


def portrait(x: float, y: float, size: float, clip_id: str, radius: float) -> str:
    href = f"data:image/jpeg;base64,{AVATAR_B64}"
    return f"""
      <g>
        <rect x="{x - 10}" y="{y - 10}" width="{size + 20}" height="{size + 20}" rx="{radius + 8}" fill="{CYAN}" opacity="0.18" filter="url(#glow)"/>
        {glass_panel(x - 8, y - 8, size + 16, size + 16, radius + 6)}
        <image href="{href}" xlink:href="{href}" x="{x}" y="{y}" width="{size}" height="{size}" clip-path="url(#{clip_id})" preserveAspectRatio="xMidYMid slice"/>
        <rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{radius}" fill="none" stroke="rgba(255,255,255,0.38)" stroke-width="1.2"/>
        <path d="M{x + 18} {y + 10} C {x + size * 0.42} {y + 4}, {x + size * 0.62} {y + 8}, {x + size - 22} {y + 18}" fill="none" stroke="rgba(255,255,255,0.45)" stroke-width="1.4" stroke-linecap="round"/>
      </g>
    """


def hero_svg() -> str:
    width, height = 1200, 548
    extra = """
    <clipPath id="heroAvatar">
      <rect x="868" y="118" width="248" height="248" rx="56"/>
    </clipPath>
    """
    body = f"""
      {glass_panel(28, 28, 1144, 492, 24)}
      <text class="sans" x="64" y="78" fill="{CYAN}" font-size="13" font-weight="600" letter-spacing="1.8">SUNIL BISHNOI  ·  VADODARA, INDIA</text>
      {status_pill(64, 98, "Active")}
      <text class="serif" x="64" y="196" fill="{INK}" font-size="42" font-style="italic">Sunil</text>
      <text class="sans" x="64" y="258" fill="{INK}" font-size="64" font-weight="700">Bishnoi</text>
      <text class="sans" x="64" y="300" fill="{CYAN}" font-size="18" font-weight="600">Cybersecurity &amp; Infrastructure</text>
      <text class="sans" x="64" y="332" fill="{MUTED}" font-size="18">Network · Data Center · IAM · SOC / VAPT</text>
      <g transform="translate(64,360)">
        <rect width="268" height="36" rx="18" fill="rgba(255,255,255,0.08)" stroke="rgba(255,255,255,0.18)"/>
        <text class="sans" x="16" y="23" fill="{INK}" font-size="13">IndianOil · Gujarat Refinery</text>
      </g>
      <g transform="translate(344,360)">
        <rect width="214" height="36" rx="18" fill="rgba(255,255,255,0.08)" stroke="rgba(255,255,255,0.18)"/>
        <text class="sans" x="16" y="23" fill="{AMBER}" font-size="13">Ex-iSecurify · SIEM / VAPT</text>
      </g>
      <text class="serif" x="64" y="444" fill="{MUTED}" font-size="22" font-style="italic">Less noise, more signal.</text>
      <text class="sans" x="64" y="478" fill="{DIM}" font-size="14">B.Tech CSE · Cyber Security &amp; Networking · ITM (SLS) Baroda University</text>
      {portrait(868, 118, 248, "heroAvatar", 56)}
      <text class="sans" x="992" y="404" text-anchor="middle" fill="{INK}" font-size="15" font-weight="600">@sunilkbishnoi</text>
      <text class="sans" x="992" y="428" text-anchor="middle" fill="{DIM}" font-size="13">Operator portrait</text>
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi — Cybersecurity and Infrastructure",
        "Portrait hero for Sunil Bishnoi, Network Data Center and IAM at IndianOil Gujarat Refinery, formerly cybersecurity intern at iSecurify.",
        body,
        extra,
    )


def domains_svg() -> str:
    width, height = 1200, 512
    cards = [
        ("01", "Defend", EMERALD, "SIEM monitoring, log correlation,", "threat hunting and incident response.", "Splunk · Wazuh · EDR · Snort · pfSense"),
        ("02", "Attack", AMBER, "VAPT, web and network pentesting,", "OWASP Top 10 assessments.", "Burp Suite · Nmap · Metasploit · ZAP"),
        ("03", "Automate", CYAN, "Security ops scripting and tooling", "for parsing, triage, and reporting.", "Python · Bash · TypeScript · Docker"),
        ("04", "Research", "#7dd3fc", "Cyber R&amp;D, Home SOC Lab,", "write-ups and continuous labs.", "Wazuh · Sysmon · Ubuntu · Win10"),
    ]
    blocks = []
    for index, (num, title, color, line1, line2, tools) in enumerate(cards):
        col = index % 2
        row = index // 2
        x = 36 + col * 576
        y = 108 + row * 188
        blocks.append(
            f"""
            {glass_panel(x, y, 552, 172, 20)}
            <circle cx="{x + 36}" cy="{y + 38}" r="8" fill="{color}" opacity="0.9"/>
            <text class="sans" x="{x + 54}" y="{y + 44}" fill="{color}" font-size="14" font-weight="700" letter-spacing="1.2">{num}  {title}</text>
            <text class="sans" x="{x + 28}" y="{y + 84}" fill="{INK}" font-size="20">{line1}</text>
            <text class="sans" x="{x + 28}" y="{y + 112}" fill="{MUTED}" font-size="18">{line2}</text>
            <text class="sans" x="{x + 28}" y="{y + 146}" fill="{DIM}" font-size="14">{tools}</text>
            """
        )
    body = f"""
      <text class="sans" x="40" y="48" fill="{CYAN}" font-size="13" font-weight="600" letter-spacing="1.8">OPERATING DOMAINS</text>
      <text class="sans" x="40" y="84" fill="{INK}" font-size="28" font-weight="700">Four domains. One goal — ship secure systems.</text>
      {''.join(blocks)}
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi operational domains",
        "Defend, Attack, Automate, and Research domains covering SIEM, VAPT, scripting, and a home SOC lab.",
        body,
    )


def arsenal_svg() -> str:
    width, height = 1200, 528
    columns = [
        ("SIEM &amp; Defense", EMERALD, ["Splunk", "Wazuh", "EDR", "Snort", "pfSense"]),
        ("Offensive &amp; VAPT", AMBER, ["Burp Suite", "Nmap", "Metasploit", "OWASP ZAP", "Nessus", "OpenVAS", "Kali Linux"]),
        ("Scripting &amp; Dev", CYAN, ["Python", "Bash", "TypeScript", "Linux CLI", "Git", "Docker"]),
        ("Network &amp; Forensics", "#7dd3fc", ["Wireshark", "Autopsy", "Volatility", "Maltego", "Aircrack-ng", "Hydra"]),
    ]
    cols = []
    for index, (title, color, tools) in enumerate(columns):
        x = 36 + index * 288
        chips = []
        y = 168
        for tool in tools:
            chips.append(pill(x + 18, y, tool))
            y += 40
        cols.append(
            f"""
            {glass_panel(x, 108, 272, 384, 20)}
            <circle cx="{x + 28}" cy="140" r="5" fill="{color}"/>
            <text class="sans" x="{x + 42}" y="145" fill="{color}" font-size="14" font-weight="700">{title}</text>
            {''.join(chips)}
            """
        )
    body = f"""
      <text class="sans" x="40" y="48" fill="{CYAN}" font-size="13" font-weight="600" letter-spacing="1.8">FIELD ARSENAL</text>
      <text class="sans" x="40" y="84" fill="{INK}" font-size="28" font-weight="700">Tools stay quiet. Findings stay sharp.</text>
      {''.join(cols)}
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi security and engineering toolkit",
        "Categorized toolkit covering SIEM and defense, offensive VAPT, scripting, and network forensics.",
        body,
    )


def telemetry_svg(data: dict) -> str:
    width, height = 1200, 612
    extra = """
    <clipPath id="teleAvatar">
      <rect x="1048" y="36" width="72" height="72" rx="22"/>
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
            <text class="sans" x="{x + 20}" y="224" fill="{CYAN}" font-size="13">{sub}</text>
            """
        )

    lang_rows = []
    bar_x = 56
    bar_y = 292
    bar_w = 680
    cursor = 0.0
    legend = []
    for index, (name, pct) in enumerate(data["languages"][:6]):
        color = LANG_COLORS.get(name, DIM)
        seg_w = max(8.0, bar_w * (pct / 100.0))
        lang_rows.append(
            f'<rect x="{bar_x + cursor:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="14" fill="{color}"/>'
        )
        legend.append(
            f'<g transform="translate({56 + (index % 3) * 220},{328 + (index // 3) * 28})">'
            f'<rect width="10" height="10" rx="3" fill="{color}"/>'
            f'<text class="sans" x="18" y="10" fill="{MUTED}" font-size="13">{xml(name)}  {pct:.1f}%</text>'
            f"</g>"
        )
        cursor += seg_w

    recent_rows = []
    for index, (name, language) in enumerate(data["recent"][:4]):
        y = 300 + index * 38
        recent_rows.append(
            f"""
            <g transform="translate(780,{y})">
              <rect width="364" height="36" rx="18" fill="rgba(255,255,255,0.07)" stroke="rgba(255,255,255,0.14)"/>
              <circle class="pulse" cx="18" cy="18" r="3.6" fill="{EMERALD}" style="animation-delay:{index * 0.2}s"/>
              <text class="sans" x="32" y="23" fill="{INK}" font-size="13">{xml(name[:26])}</text>
              <text class="sans" x="346" y="23" text-anchor="end" fill="{DIM}" font-size="12">{xml(language)}</text>
            </g>
            """
        )

    body = f"""
      <text class="sans" x="40" y="52" fill="{CYAN}" font-size="13" font-weight="600" letter-spacing="1.8">OPERATOR DOSSIER</text>
      <text class="sans" x="40" y="88" fill="{INK}" font-size="28" font-weight="700">GitHub telemetry and field credentials.</text>
      {status_pill(860, 48, "Synced")}
      {portrait(1048, 36, 72, "teleAvatar", 22)}
      {''.join(tiles)}
      {glass_panel(36, 262, 724, 196, 20)}
      <text class="sans" x="56" y="286" fill="{DIM}" font-size="13">Top languages · public repos</text>
      <rect x="56" y="292" width="680" height="14" rx="7" fill="rgba(255,255,255,0.08)"/>
      <clipPath id="langClip"><rect x="56" y="292" width="680" height="14" rx="7"/></clipPath>
      <g clip-path="url(#langClip)">{''.join(lang_rows)}</g>
      {''.join(legend)}
      {glass_panel(776, 262, 388, 196, 20)}
      <text class="sans" x="796" y="286" fill="{DIM}" font-size="13">Recent public pushes</text>
      {''.join(recent_rows)}
      {glass_panel(36, 478, 1128, 98, 20)}
      <text class="sans" x="60" y="516" fill="{AMBER}" font-size="15" font-weight="600">CEH v13 AI labs · EC-Council</text>
      <text class="sans" x="60" y="546" fill="{MUTED}" font-size="14">Google Cybersecurity · Coursera    ·    Microsoft Learn · Entra ID &amp; Sentinel</text>
      <text class="sans" x="820" y="516" fill="{EMERALD}" font-size="15" font-weight="600">Status  Active</text>
      <text class="sans" x="820" y="546" fill="{DIM}" font-size="14">Last sync  {xml(data["synced_at"])}</text>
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
      {glass_panel(28, 28, 1144, 224, 24)}
      <text class="sans" x="64" y="78" fill="{CYAN}" font-size="13" font-weight="600" letter-spacing="1.8">OPEN CHANNEL</text>
      {status_pill(980, 52, "Open")}
      <text class="serif" x="64" y="140" fill="{INK}" font-size="40" font-style="italic">Less noise, more signal.</text>
      <text class="sans" x="64" y="180" fill="{MUTED}" font-size="18">Open to security engineering, SOC, and cloud security collaborations.</text>
      <text class="sans" x="64" y="216" fill="{DIM}" font-size="14">sunilbishnoi.in   ·   resume.sunilbishnoi.in   ·   github.com/sunilkbishnoi</text>
    """
    return wrap_svg(
        width,
        height,
        "Less noise, more signal",
        "Open to security engineering, SOC, and cloud security collaborations with Sunil Bishnoi.",
        body,
    )


def write_svg(name: str, content: str) -> Path:
    ASSETS.mkdir(parents=True, exist_ok=True)
    path = ASSETS / name
    path.write_text(content, encoding="utf-8")
    ET.parse(path)
    return path


def main() -> None:
    global AVATAR_B64
    AVATAR_B64 = ensure_avatar()
    telemetry = fetch_telemetry()
    outputs = {
        "hero.svg": hero_svg(),
        "domains.svg": domains_svg(),
        "arsenal.svg": arsenal_svg(),
        "telemetry.svg": telemetry_svg(telemetry),
        "connect.svg": connect_svg(),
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
