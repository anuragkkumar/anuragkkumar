"""Render the two profile cards from public GitHub data, without third-party packages."""

import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OWNER = "anuragkkumar"
ASSETS = Path(__file__).resolve().parents[1] / "assets"


def pages(path, **params):
    """Only follow numbered pages of the specified GitHub endpoint."""
    for page in range(1, 1001):
        query = urlencode(dict(params, page=page, per_page=100))
        req = Request(f"https://api.github.com/{path}?{query}", headers={
            "User-Agent": f"{OWNER}-profile",
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        })
        try:
            with urlopen(req, timeout=20) as response:
                data = json.load(response)
        except HTTPError as error:
            if error.code == 409 and path.endswith("/commits") and b"Git Repository is empty" in error.read():
                return
            raise
        if not isinstance(data, list):
            raise ValueError("Expected a list from the GitHub API")
        yield from data
        if len(data) < 100:
            return
    raise RuntimeError("Incomplete GitHub response")


def public_activity(start):
    repos = [r for r in pages(f"users/{OWNER}/repos", type="owner", sort="full_name")
             if not r["private"] and not r["fork"] and r["owner"]["login"].lower() == OWNER]
    if not repos:
        raise ValueError("No public repositories found, keeping previous cards")
    dates = []
    for repo in repos:
        # The commits endpoint uses the default branch unless a ref is supplied.
        for item in pages(f"repos/{OWNER}/{repo['name']}/commits", author=OWNER, since=start):
            dates.append(item["commit"]["author"]["date"][:10])
    return len(repos), sum(r["stargazers_count"] for r in repos), dates


def frame(title, contents):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="760" height="316" viewBox="0 0 760 316" role="img" aria-label="{title}">
<title>{title}</title>
<style>
text {{font-family:Arial,Helvetica,sans-serif;fill:#f3f6ff}}
.label {{font-size:27px;fill:#c3cfe3}}
.value {{font-size:54px;font-weight:700;letter-spacing:-1.5px}}
.month {{font-size:21px;fill:#bfcee6;text-anchor:middle}}
</style>
<rect x="1" y="1" width="758" height="314" rx="23" fill="#101625" stroke="#303d54" stroke-width="2"/>
{contents}
</svg>
'''


def summary(repos, stars, commits, days):
    metrics = [
        (42, 80, repos, "Public repos", "#8ac7ff"),
        (420, 80, stars, "Stars earned", "#ffb67d"),
        (42, 222, commits, "Commits", "#cbb4ff"),
        (420, 222, days, "Active days", "#7eeecf"),
    ]
    contents = '<path d="M380 40v236M42 158h676" stroke="#303d54" stroke-width="2"/>'
    for x, y, value, label, color in metrics:
        contents += f"""
<text x="{x}" y="{y}" class="value" style="fill:{color}">{value:,}</text>
<text x="{x}" y="{y+41}" class="label">{label}</text>"""
    return frame(f"{repos} public non-fork repositories, {stars} stars, "
                 f"{commits} commits on {days} days in 12 calendar months", contents)


def timeline(months, dates):
    counts = Counter(date[:7] for date in dates)
    peak = max(1, max(counts.values(), default=0))
    data = ", ".join(f"{key:%Y-%m} ({counts[key.strftime('%Y-%m')]})" for key in months)
    parts = [
        '<text x="38" y="57" font-size="32" font-weight="bold">Monthly commits</text>',
        f'<text x="720" y="56" text-anchor="end" class="label">{months[0].strftime("%b %Y")} – {months[-1].strftime("%b %Y")}</text>',
        '<path d="M35 156H725M35 236H725" stroke="#334056" stroke-dasharray="6 6" stroke-width="2"/>',
    ]
    for i, month in enumerate(months):
        n = counts[month.strftime("%Y-%m")]
        height = max(4, round(119 * n / peak))
        x = 64 + 57.5 * i
        color = "#ffb67d" if n == peak else "#8ac7ff" if n else "#3d4c63"
        parts.append(f'<rect x="{x-16}" y="{236-height}" width="32" height="{height}" rx="3" fill="{color}"/>')
        if n:
            parts.append(f'<text x="{x}" y="{225-height}" text-anchor="middle" font-size="23">{n}</text>')
        parts.append(f'<text x="{x}" y="279" class="month">{month:%b}</text>')
    return frame("Monthly commits. " + data, "\n".join(parts))


def calendar(now):
    index = now.year * 12 + now.month - 1
    return [datetime(n // 12, n % 12 + 1, 1, tzinfo=timezone.utc)
            for n in range(index-11, index+1)]


def render(months, repos, stars, dates):
    valid = {m.strftime("%Y-%m") for m in months}
    dates = [d for d in dates if d[:7] in valid]
    return {"summary": summary(repos, stars, len(dates), len(set(dates))),
            "activity": timeline(months, dates)}


if __name__ == "__main__":
    months = calendar(datetime.now(timezone.utc))
    stats = public_activity(months[0].strftime("%Y-%m-%dT00:00:00Z"))
    for name, svg in render(months, *stats).items():
        (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
