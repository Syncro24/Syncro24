#!/usr/bin/env python3
"""Generate a self-hosted SVG dashboard from public GitHub profile data."""

import html
import json
import os
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USERNAME = "Syncro24"
API = "https://api.github.com"
OUTPUT = "metrics.svg"
LANGUAGE_COLORS = {
    "CSS": "#563d7c",
    "HTML": "#e34c26",
    "Java": "#b07219",
    "JavaScript": "#f1e05a",
    "PHP": "#4f5d95",
    "Python": "#3572a5",
    "Shell": "#89e051",
    "TypeScript": "#3178c6",
}


def get_json(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except (HTTPError, URLError) as error:
        raise RuntimeError(f"GitHub API request failed for {url}: {error}") from error


def get_repositories():
    repositories = []
    page = 1
    while True:
        batch = get_json(
            f"{API}/users/{USERNAME}/repos?type=owner&per_page=100&page={page}"
        )
        repositories.extend(batch)
        if len(batch) < 100:
            return repositories
        page += 1


def collect_languages(repositories):
    totals = {}
    for repository in repositories:
        for language, size in get_json(repository["languages_url"]).items():
            totals[language] = totals.get(language, 0) + size
    return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def render_svg(profile, repositories, languages):
    totals = {
        "Public repositories": profile["public_repos"],
        "Stars": sum(repo["stargazers_count"] for repo in repositories),
        "Forks": sum(repo["forks_count"] for repo in repositories),
        "Followers": profile["followers"],
    }

    language_total = sum(size for _, size in languages)
    language_rows = []
    for index, (language, size) in enumerate(languages[:5]):
        percent = size * 100 / language_total if language_total else 0
        y = 154 + index * 34
        safe_language = html.escape(language)
        color = LANGUAGE_COLORS.get(language, "#8957e5")
        language_rows.append(
            f'<text x="510" y="{y}" fill="#c9d1d9" font-size="14">'
            f"{safe_language}</text>"
            f'<text x="895" y="{y}" fill="#8b949e" font-size="13" '
            f'text-anchor="end">{percent:.1f}%</text>'
            f'<rect x="510" y="{y + 8}" width="360" height="6" rx="3" '
            f'fill="#30363d"/>'
            f'<rect x="510" y="{y + 8}" width="{max(3, 360 * percent / 100):.1f}" '
            f'height="6" rx="3" fill="{color}"/>'
        )

    if not language_rows:
        language_rows.append(
            '<text x="510" y="160" fill="#8b949e" font-size="14">'
            "No language data available yet</text>"
        )

    stat_positions = [(62, 150), (255, 150), (62, 235), (255, 235)]
    stat_cards = []
    for (label, value), (x, y) in zip(totals.items(), stat_positions):
        stat_cards.append(
            f'<text x="{x}" y="{y}" fill="#c9d1d9" font-size="27" '
            f'font-weight="700">{value:,}</text>'
            f'<text x="{x}" y="{y + 24}" fill="#8b949e" font-size="12" '
            f'letter-spacing="1">{html.escape(label.upper())}</text>'
        )

    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="340" viewBox="0 0 960 340" role="img" aria-labelledby="title description" font-family="Arial, sans-serif">
  <title id="title">GitHub dashboard for {USERNAME}</title>
  <desc id="description">Public repository, star, fork, follower, and language totals.</desc>
  <rect width="960" height="340" rx="18" fill="#0d1117"/>
  <text x="32" y="43" fill="#c9d1d9" font-family="Arial, sans-serif" font-size="21" font-weight="700">GITHUB SNAPSHOT</text>
  <text x="32" y="65" fill="#8b949e" font-family="Arial, sans-serif" font-size="12">PUBLIC PROFILE · UPDATED {updated}</text>
  <rect x="32" y="84" width="420" height="220" rx="14" fill="#161b22" stroke="#30363d"/>
  <text x="58" y="119" fill="#8957e5" font-family="Arial, sans-serif" font-size="12" font-weight="700" letter-spacing="1">PROFILE STATS</text>
  {''.join(stat_cards)}
  <rect x="478" y="84" width="450" height="220" rx="14" fill="#161b22" stroke="#30363d"/>
  <text x="506" y="119" fill="#8957e5" font-family="Arial, sans-serif" font-size="12" font-weight="700" letter-spacing="1">TOP LANGUAGES · BY CODE SIZE</text>
  {''.join(language_rows)}
</svg>
"""


def main():
    profile = get_json(f"{API}/users/{USERNAME}")
    repositories = get_repositories()
    languages = collect_languages(repositories)
    with open(OUTPUT, "w", encoding="utf-8") as dashboard:
        dashboard.write(render_svg(profile, repositories, languages))
    print(f"Wrote {OUTPUT} using {len(repositories)} public repositories.")


if __name__ == "__main__":
    main()
