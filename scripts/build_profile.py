#!/usr/bin/env python3
"""Build Sunil Bishnoi's GitHub profile SVGs from live public telemetry.

Python 3 standard library only. Run from the repository root:

    python3 scripts/build_profile.py

Uses GITHUB_TOKEN when set. Falls back to the last verified snapshot if the
GitHub API is offline or rate-limited.
"""

from __future__ import annotations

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
IST = timezone(timedelta(hours=5, minutes=30))

# Last verified public snapshot (24 Dec 2026) used when the API is unavailable.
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

BG = "#0b0e14"
CARD = "#10151f"
CARD_2 = "#141b27"
BORDER = "#1f2937"
BORDER_2 = "#263042"
INK = "#e8edf5"
MUTED = "#94a3b8"
DIM = "#64748b"
EMERALD = "#10b981"
CYAN = "#38bdf8"
AMBER = "#f59e0b"
GRID = "#1a2332"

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
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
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


def shared_css() -> str:
    return f"""
      .sans {{ font-family: {FONT_SANS}; }}
      .serif {{ font-family: {FONT_SERIF}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      .pulse {{ animation: pulse 1.8s ease-in-out infinite; }}
      .blink {{ animation: blink 1.1s steps(2, end) infinite; }}
      .scan {{ animation: scan 7.5s linear infinite; }}
      .drift {{ animation: drift 18s linear infinite; }}
      .bar {{ animation: bar 3.4s ease-in-out infinite; }}
      .fade {{ animation: fade 4.8s ease-in-out infinite; }}
      @keyframes pulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.28; }}
      }}
      @keyframes blink {{
        0%, 49% {{ opacity: 1; }}
        50%, 100% {{ opacity: 0; }}
      }}
      @keyframes scan {{
        0% {{ transform: translateY(-40px); }}
        100% {{ transform: translateY(560px); }}
      }}
      @keyframes drift {{
        0% {{ transform: translateX(0); }}
        100% {{ transform: translateX(-80px); }}
      }}
      @keyframes bar {{
        0%, 100% {{ opacity: 0.45; }}
        50% {{ opacity: 1; }}
      }}
      @keyframes fade {{
        0%, 100% {{ opacity: 0.35; }}
        50% {{ opacity: 0.9; }}
      }}
    """


def wrap_svg(width: int, height: int, title: str, desc: str, body: str, extra_css: str = "") -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">{xml(title)}</title>
  <desc id="desc">{xml(desc)}</desc>
  <defs>
    <linearGradient id="panel" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#121826"/>
      <stop offset="100%" stop-color="{BG}"/>
    </linearGradient>
    <linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{EMERALD}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{EMERALD}" stop-opacity="0.45"/>
    </linearGradient>
    <linearGradient id="scanfade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{CYAN}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{CYAN}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{CYAN}" stop-opacity="0"/>
    </linearGradient>
    <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">
      <path d="M28 0H0V28" fill="none" stroke="{GRID}" stroke-width="1"/>
    </pattern>
    <clipPath id="frame">
      <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="22"/>
    </clipPath>
  </defs>
  <style>
    {shared_css()}
    {extra_css}
  </style>
  <rect width="{width}" height="{height}" rx="22" fill="url(#panel)"/>
  <rect width="{width}" height="{height}" rx="22" fill="url(#grid)" opacity="0.55"/>
  <g clip-path="url(#frame)">
    {body}
    <rect class="scan" x="0" y="0" width="{width}" height="36" fill="url(#scanfade)"/>
  </g>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="22" fill="none" stroke="{BORDER_2}" stroke-width="1.5"/>
</svg>
"""


def corner_ticks(width: int, height: int) -> str:
    marks = [
        (18, 18, 1, 1),
        (width - 18, 18, -1, 1),
        (18, height - 18, 1, -1),
        (width - 18, height - 18, -1, -1),
    ]
    parts = []
    for x, y, sx, sy in marks:
        parts.append(
            f'<path d="M{x} {y + 12 * sy} V{y} H{x + 12 * sx}" fill="none" stroke="{CYAN}" stroke-width="1.4" opacity="0.7"/>'
        )
    return "".join(parts)


def status_pill(x: int, y: int, label: str, color: str = EMERALD) -> str:
    width = 18 + len(label) * 7.4
    return f"""
      <g transform="translate({x},{y})">
        <rect x="0" y="0" width="{width:.0f}" height="24" rx="12" fill="{CARD_2}" stroke="{BORDER_2}"/>
        <circle class="pulse" cx="12" cy="12" r="4" fill="{color}"/>
        <text class="mono" x="22" y="16" fill="{INK}" font-size="11" letter-spacing="1.2">{xml(label)}</text>
      </g>
    """


def chip(x: float, y: float, label: str, accent: str = CYAN) -> tuple[str, float]:
    width = 16 + len(label) * 7.15
    markup = f"""
      <g transform="translate({x:.1f},{y:.1f})">
        <rect width="{width:.1f}" height="26" rx="7" fill="{CARD}" stroke="{BORDER_2}"/>
        <rect x="0" y="0" width="3" height="26" rx="1.5" fill="{accent}"/>
        <text class="mono" x="12" y="17.5" fill="{INK}" font-size="12">{xml(label)}</text>
      </g>
    """
    return markup, width


def hero_svg() -> str:
    width, height = 1200, 468
    mesh = []
    for i in range(9):
        y = 318 + i * 16
        mesh.append(
            f'<path d="M0 {y} C 220 {y - 28 - i * 2}, 520 {y + 18}, 780 {y - 10}, 1200 {y + 8}" fill="none" stroke="{CYAN}" stroke-opacity="{0.05 + i * 0.012:.3f}" stroke-width="1"/>'
        )
    for i in range(13):
        x = 40 + i * 92
        mesh.append(
            f'<path d="M{x} 300 C {x + 18} 360, {x - 22} 410, {x + 8} 468" fill="none" stroke="{EMERALD}" stroke-opacity="0.08" stroke-width="1"/>'
        )

    body = f"""
      {corner_ticks(width, height)}
      <g class="drift" opacity="0.9">{''.join(mesh)}</g>
      <text class="mono" x="40" y="42" fill="{CYAN}" font-size="12" letter-spacing="2.4">SB / OPERATOR CONSOLE</text>
      <text class="mono" x="430" y="42" fill="{DIM}" font-size="12" letter-spacing="1.8">VADODARA · GUJARAT · IN</text>
      {status_pill(1008, 26, "LIVE OPS")}
      <text class="mono" x="40" y="92" fill="{EMERALD}" font-size="16">&gt; whoami</text>
      <rect class="blink" x="132" y="78" width="9" height="16" fill="{EMERALD}"/>
      <text class="serif" x="40" y="168" fill="{INK}" font-size="46" font-style="italic">Sunil</text>
      <text class="sans" x="40" y="232" fill="{INK}" font-size="68" font-weight="700">Bishnoi</text>
      <text class="mono" x="40" y="272" fill="{CYAN}" font-size="15" letter-spacing="1.6">CYBERSECURITY &amp; INFRASTRUCTURE</text>
      <text class="sans" x="40" y="304" fill="{MUTED}" font-size="18">Network · Data Center · IAM · SOC / VAPT</text>
      <g transform="translate(40,332)">
        <rect width="292" height="34" rx="8" fill="{CARD_2}" stroke="{BORDER_2}"/>
        <text class="mono" x="14" y="22" fill="{INK}" font-size="12">INDIANOIL · GUJARAT REFINERY</text>
      </g>
      <g transform="translate(344,332)">
        <rect width="214" height="34" rx="8" fill="{CARD_2}" stroke="{BORDER_2}"/>
        <text class="mono" x="14" y="22" fill="{AMBER}" font-size="12">EX-ISECURIFY · SIEM / VAPT</text>
      </g>
      <text class="serif" x="40" y="418" fill="{MUTED}" font-size="20" font-style="italic">Less noise, more signal.</text>
      <text class="mono" x="40" y="444" fill="{DIM}" font-size="12">B.Tech CSE · Cyber Security &amp; Networking · ITM (SLS) Baroda University</text>

      <g transform="translate(930,248)">
        <circle r="138" fill="{CARD}" stroke="{BORDER_2}"/>
        <circle r="104" fill="none" stroke="{BORDER}" />
        <circle r="68" fill="none" stroke="{BORDER}" />
        <circle r="32" fill="none" stroke="{BORDER}" />
        <line x1="-138" y1="0" x2="138" y2="0" stroke="{BORDER}"/>
        <line x1="0" y1="-138" x2="0" y2="138" stroke="{BORDER}"/>
        <circle cx="46" cy="-38" r="3.5" fill="{AMBER}" class="fade"/>
        <circle cx="-52" cy="28" r="3" fill="{CYAN}" class="pulse"/>
        <circle cx="22" cy="54" r="2.6" fill="{EMERALD}" class="fade"/>
        <g>
          <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="7.5s" repeatCount="indefinite"/>
          <path d="M0 0 L0 -138 A138 138 0 0 1 92 -102 Z" fill="url(#sweep)"/>
          <line x1="0" y1="0" x2="0" y2="-138" stroke="{EMERALD}" stroke-width="1.6"/>
        </g>
        <circle r="5" fill="{EMERALD}"/>
        <text class="mono" x="0" y="168" text-anchor="middle" fill="{DIM}" font-size="11" letter-spacing="1.8">SOC RADAR · WATCHFLOOR</text>
      </g>
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi — Cybersecurity and Infrastructure",
        "Operator console hero for Sunil Bishnoi, Network Data Center and IAM at IndianOil Gujarat Refinery, formerly cybersecurity intern at iSecurify.",
        body,
    )


def domains_svg() -> str:
    width, height = 1200, 448
    cards = [
        ("01", "DEFEND", EMERALD, "SIEM monitoring, log correlation,", "threat hunting and incident response.", "Splunk · Wazuh · EDR · Snort · pfSense"),
        ("02", "ATTACK", AMBER, "VAPT, web and network pentesting,", "OWASP Top 10 assessments.", "Burp Suite · Nmap · Metasploit · ZAP"),
        ("03", "AUTOMATE", CYAN, "Security ops scripting and tooling", "for parsing, triage, and reporting.", "Python · Bash · TypeScript · Docker"),
        ("04", "RESEARCH", "#7dd3fc", "Cyber R&amp;D, Home SOC Lab,", "write-ups and continuous labs.", "Wazuh · Sysmon · Ubuntu · Win10"),
    ]
    blocks = []
    for index, (num, title, color, line1, line2, tools) in enumerate(cards):
        col = index % 2
        row = index // 2
        x = 36 + col * 576
        y = 92 + row * 168
        delay = index * 0.35
        blocks.append(
            f"""
            <g transform="translate({x},{y})">
              <rect width="552" height="152" rx="16" fill="{CARD}" stroke="{BORDER_2}"/>
              <rect x="0" y="0" width="6" height="152" rx="3" fill="{color}"/>
              <text class="mono" x="28" y="34" fill="{color}" font-size="13" letter-spacing="2">{num}  {title}</text>
              <circle class="pulse" cx="524" cy="30" r="5" fill="{color}" style="animation-delay:{delay}s"/>
              <text class="sans" x="28" y="70" fill="{INK}" font-size="18">{line1}</text>
              <text class="sans" x="28" y="96" fill="{MUTED}" font-size="18">{line2}</text>
              <text class="mono" x="28" y="128" fill="{DIM}" font-size="13">{tools}</text>
              <g transform="translate(430,118)">
                <rect class="bar" x="0" y="0" width="18" height="6" rx="2" fill="{color}" style="animation-delay:0s"/>
                <rect class="bar" x="24" y="0" width="18" height="6" rx="2" fill="{color}" style="animation-delay:.25s"/>
                <rect class="bar" x="48" y="0" width="18" height="6" rx="2" fill="{color}" style="animation-delay:.5s"/>
                <rect class="bar" x="72" y="0" width="18" height="6" rx="2" fill="{color}" style="animation-delay:.75s"/>
              </g>
            </g>
            """
        )
    body = f"""
      {corner_ticks(width, height)}
      <text class="mono" x="40" y="42" fill="{CYAN}" font-size="12" letter-spacing="2.4">02 / OPERATIONAL MATRIX</text>
      <text class="sans" x="40" y="72" fill="{INK}" font-size="26" font-weight="700">Four domains. One goal — ship secure systems.</text>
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
    width, height = 1200, 468
    columns = [
        ("SIEM &amp; DEFENSE", EMERALD, ["Splunk", "Wazuh", "EDR", "Snort", "pfSense"]),
        ("OFFENSIVE &amp; VAPT", AMBER, ["Burp Suite", "Nmap", "Metasploit", "OWASP ZAP", "Nessus", "OpenVAS", "Kali Linux"]),
        ("SCRIPTING &amp; DEV", CYAN, ["Python", "Bash", "TypeScript", "Linux CLI", "Git", "Docker"]),
        ("NETWORK &amp; FORENSICS", "#7dd3fc", ["Wireshark", "Autopsy", "Volatility", "Maltego", "Aircrack-ng", "Hydra"]),
    ]
    cols = []
    for index, (title, color, tools) in enumerate(columns):
        x = 36 + index * 288
        chips = []
        y = 136
        for tool in tools:
            markup, _ = chip(x + 18, y, tool, color)
            chips.append(markup)
            y += 36
        cols.append(
            f"""
            <g>
              <rect x="{x}" y="88" width="272" height="348" rx="16" fill="{CARD}" stroke="{BORDER_2}"/>
              <rect x="{x}" y="88" width="272" height="4" rx="2" fill="{color}"/>
              <circle class="pulse" cx="{x + 248}" cy="114" r="4" fill="{color}"/>
              <text class="mono" x="{x + 18}" y="118" fill="{color}" font-size="12" letter-spacing="1.4">{title}</text>
              {''.join(chips)}
            </g>
            """
        )
    body = f"""
      {corner_ticks(width, height)}
      <text class="mono" x="40" y="42" fill="{CYAN}" font-size="12" letter-spacing="2.4">03 / FIELD ARSENAL</text>
      <text class="sans" x="40" y="72" fill="{INK}" font-size="26" font-weight="700">Tools stay quiet. Findings stay sharp.</text>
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
    width, height = 1200, 548
    stats = [
        ("PUBLIC REPOS", str(data["public_repos"]), "ON GITHUB"),
        ("REPO STARS", str(data["stars"]), "RECEIVED"),
        ("FOLLOWERS", str(data["followers"]), "GITHUB"),
        ("THM STREAK", "365d", "TRYHACKME"),
    ]
    tiles = []
    for index, (label, value, sub) in enumerate(stats):
        x = 36 + index * 288
        tiles.append(
            f"""
            <g transform="translate({x},88)">
              <rect width="272" height="108" rx="14" fill="{CARD}" stroke="{BORDER_2}"/>
              <text class="mono" x="18" y="28" fill="{DIM}" font-size="12" letter-spacing="1.4">{label}</text>
              <text class="sans" x="18" y="70" fill="{INK}" font-size="36" font-weight="700">{xml(value)}</text>
              <text class="mono" x="18" y="94" fill="{CYAN}" font-size="11">{sub}</text>
            </g>
            """
        )

    lang_rows = []
    bar_x = 36
    bar_y = 248
    bar_w = 700
    cursor = 0.0
    legend = []
    for index, (name, pct) in enumerate(data["languages"][:6]):
        color = LANG_COLORS.get(name, DIM)
        seg_w = max(8.0, bar_w * (pct / 100.0))
        lang_rows.append(
            f'<rect x="{bar_x + cursor:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="16" fill="{color}"/>'
        )
        legend.append(
            f'<g transform="translate({36 + (index % 3) * 230},{286 + (index // 3) * 28})">'
            f'<rect width="10" height="10" rx="2" fill="{color}"/>'
            f'<text class="mono" x="18" y="10" fill="{MUTED}" font-size="12">{xml(name)}  {pct:.1f}%</text>'
            f"</g>"
        )
        cursor += seg_w

    recent_rows = []
    for index, (name, language) in enumerate(data["recent"][:4]):
        y = 248 + index * 42
        recent_rows.append(
            f"""
            <g transform="translate(768,{y})">
              <rect width="396" height="36" rx="8" fill="{CARD}" stroke="{BORDER}"/>
              <circle class="pulse" cx="16" cy="18" r="3.5" fill="{EMERALD}" style="animation-delay:{index * 0.2}s"/>
              <text class="mono" x="30" y="23" fill="{INK}" font-size="13">{xml(name[:28])}</text>
              <text class="mono" x="380" y="23" text-anchor="end" fill="{DIM}" font-size="12">{xml(language)}</text>
            </g>
            """
        )

    body = f"""
      {corner_ticks(width, height)}
      <text class="mono" x="40" y="42" fill="{CYAN}" font-size="12" letter-spacing="2.4">04 / OPERATOR DOSSIER</text>
      <text class="sans" x="40" y="72" fill="{INK}" font-size="26" font-weight="700">GitHub telemetry and field credentials.</text>
      {status_pill(1008, 26, "SYNCED")}
      {''.join(tiles)}
      <text class="mono" x="36" y="232" fill="{DIM}" font-size="12" letter-spacing="1.4">TOP LANGUAGES · PUBLIC REPOS</text>
      <rect x="36" y="248" width="700" height="16" rx="4" fill="{CARD_2}"/>
      {''.join(lang_rows)}
      {''.join(legend)}
      <text class="mono" x="768" y="232" fill="{DIM}" font-size="12" letter-spacing="1.4">RECENT PUBLIC PUSHES</text>
      {''.join(recent_rows)}
      <g transform="translate(36,430)">
        <rect width="1128" height="86" rx="14" fill="{CARD}" stroke="{BORDER_2}"/>
        <text class="mono" x="20" y="32" fill="{AMBER}" font-size="13">CEH v13 AI labs · EC-Council</text>
        <text class="mono" x="20" y="58" fill="{MUTED}" font-size="13">Google Cybersecurity · Coursera    ·    Microsoft Learn · Entra ID &amp; Sentinel</text>
        <text class="mono" x="760" y="32" fill="{EMERALD}" font-size="13">STATUS  ACTIVE</text>
        <text class="mono" x="760" y="58" fill="{DIM}" font-size="13">LAST SYNC  {xml(data["synced_at"])}</text>
      </g>
    """
    return wrap_svg(
        width,
        height,
        "Sunil Bishnoi operator dossier and GitHub telemetry",
        f"Live GitHub telemetry: {data['public_repos']} public repositories, {data['stars']} stars, {data['followers']} followers. Last synced {data['synced_at']}.",
        body,
    )


def connect_svg() -> str:
    width, height = 1200, 248
    body = f"""
      {corner_ticks(width, height)}
      <text class="mono" x="40" y="42" fill="{CYAN}" font-size="12" letter-spacing="2.4">05 / OPEN CHANNEL</text>
      {status_pill(1008, 26, "OPEN")}
      <text class="serif" x="40" y="112" fill="{INK}" font-size="40" font-style="italic">Less noise, more signal.</text>
      <text class="sans" x="40" y="156" fill="{MUTED}" font-size="18">Open to security engineering, SOC, and cloud security collaborations.</text>
      <text class="mono" x="40" y="198" fill="{DIM}" font-size="13">sunilbishnoi.in   ·   resume.sunilbishnoi.in   ·   github.com/sunilkbishnoi</text>
      <g transform="translate(980,118)">
        <circle r="54" fill="none" stroke="{BORDER_2}"/>
        <circle r="34" fill="none" stroke="{BORDER}"/>
        <g>
          <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="9s" repeatCount="indefinite"/>
          <line x1="0" y1="0" x2="0" y2="-54" stroke="{EMERALD}" stroke-width="1.6"/>
        </g>
        <circle class="pulse" r="4" fill="{EMERALD}"/>
      </g>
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
