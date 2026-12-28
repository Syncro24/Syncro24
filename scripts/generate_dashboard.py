#!/usr/bin/env python3
"""Generate a self-hosted SVG dashboard from public GitHub profile data."""

import html
import json
import os
from datetime import datetime, timedelta, timezone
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


def get_contribution_data():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return None

    to_date = datetime.now(timezone.utc)
    from_date = datetime(to_date.year, 1, 1, tzinfo=timezone.utc)
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({
        "query": query,
        "variables": {
            "login": USERNAME,
            "from": from_date.isoformat(),
            "to": to_date.isoformat(),
        },
    }).encode("utf-8")
    request = Request(
        f"{API}/graphql",
        data=payload,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
        collection = result["data"]["user"]["contributionsCollection"]
        calendar = collection["contributionCalendar"]
        days = [
            day
            for week in calendar["weeks"]
            for day in week["contributionDays"]
        ]
        return {
            "total": calendar["totalContributions"],
            "commits": collection["totalCommitContributions"],
            "days": days,
        }
    except (KeyError, TypeError, json.JSONDecodeError, HTTPError, URLError, RuntimeError):
        return None


def get_activity_fallback():
    today = datetime.now(timezone.utc).date()
    counts = {}
    try:
        events = get_json(
            f"{API}/users/{USERNAME}/events/public?per_page=100"
        )
        for event in events:
            date = event["created_at"][:10]
            counts[date] = counts.get(date, 0) + 1
    except RuntimeError:
        pass

    days = []
    for offset in range(364, -1, -1):
        date = today - timedelta(days=offset)
        count = counts.get(date.isoformat(), 0)
        days.append({
            "date": date.isoformat(),
            "contributionCount": count,
            "contributionLevel": "NONE" if count == 0 else "FIRST_QUARTILE",
        })
    return {"total": sum(counts.values()), "commits": None, "days": days}


def calculate_streaks(days):
    ordered = sorted(days, key=lambda day: day["date"])
    counts = {day["date"]: day["contributionCount"] for day in ordered}
    today = datetime.now(timezone.utc).date()
    cursor = today
    current = 0

    while cursor.isoformat() in counts and counts[cursor.isoformat()] > 0:
        current += 1
        cursor -= timedelta(days=1)
    if current == 0:
        cursor = today - timedelta(days=1)
        while cursor.isoformat() in counts and counts[cursor.isoformat()] > 0:
            current += 1
            cursor -= timedelta(days=1)

    longest = 0
    run = 0
    previous = None
    for day in ordered:
        date = datetime.strptime(day["date"], "%Y-%m-%d").date()
        if day["contributionCount"] > 0:
            if previous is None or date == previous + timedelta(days=1):
                run += 1
            else:
                run = 1
            longest = max(longest, run)
        else:
            run = 0
        previous = date
    return current, longest


def render_activity_card(activity):
    days = activity["days"]
    current_streak, longest_streak = calculate_streaks(days)
    day_by_date = {day["date"]: day for day in days}

    level_colors = {
        "NONE": "#21262d",
        "FIRST_QUARTILE": "#0e4429",
        "SECOND_QUARTILE": "#006d32",
        "THIRD_QUARTILE": "#26a641",
        "FOURTH_QUARTILE": "#39d353",
    }

    today = datetime.now(timezone.utc).date()
    start = datetime(today.year, 1, 1).date()
    start -= timedelta(days=start.weekday())
    weeks = []
    week = 0
    cursor = start
    active_positions = []
    while cursor <= today:
        day_index = cursor.weekday()
        date_key = cursor.isoformat()
        day = day_by_date.get(date_key)
        count = day["contributionCount"] if day else 0
        level = day["contributionLevel"] if day else "NONE"
        x = 58 + week * 10
        y = 376 + day_index * 12
        if count > 0:
            active_positions.append((x, y))
        eaten_animation = ""
        if count > 0:
            begin = (week * 18 / max(1, 53)) + (day_index % 2) * 0.08
            eaten_animation = (
                '<animate attributeName="opacity" '
                f'values="1;1;0.12;1" keyTimes="0;0.46;0.50;0.54" '
                f'dur="18s" begin="-{begin:.2f}s" repeatCount="indefinite"/>'
            )
        weeks.append(
            f'<rect x="{x}" y="{y}" width="8" height="8" rx="2" '
            f'fill="{level_colors.get(level, "#21262d")}">'
            f'<title>{html.escape(date_key)}: {count} contribution'
            f'{"s" if count != 1 else ""}</title>{eaten_animation}</rect>'
        )
        cursor += timedelta(days=1)
        if cursor.weekday() == 0:
            week += 1

    grid = "".join(weeks)
    if activity["commits"] is None:
        activity_summary = f'{activity["total"]:,} RECENT PUBLIC EVENTS'
    else:
        activity_summary = (
            f'{activity["commits"]:,} COMMITS · {activity["total"]:,} '
            f'CONTRIBUTIONS IN {today.year}'
        )
    path = "M 58 380 "
    for row, y in enumerate(range(376, 449, 12)):
        left = 58
        right = 58 + max(0, week - 1) * 10
        if row % 2 == 0:
            path += f"H {right}"
        else:
            path += f"H {left}"
        if y < 448:
            path += f" V {y + 12}"

    snake_segments = []
    for index in range(9):
        color = "#39d353" if index < 7 else "#8957e5"
        snake_segments.append(
            f'<rect x="{-index * 7}" y="{index % 2}" width="9" height="9" rx="4" '
            f'fill="{color}" stroke="#0d1117" stroke-width="2"/>'
        )
    snake_segments.append(
        '<g fill="#0d1117">'
        '<circle cx="3" cy="3" r="1.2"/>'
        '<circle cx="7" cy="3" r="1.2"/>'
        '</g>'
    )

    return f"""
  <rect x="32" y="326" width="896" height="206" rx="14" fill="#161b22" stroke="#30363d"/>
  <text x="58" y="357" fill="#8957e5" font-size="12" font-weight="700" letter-spacing="1">ACTIVITY SNAKE</text>
  <text x="58" y="372" fill="#8b949e" font-size="10">{activity_summary}</text>
  <path id="snake-path" d="{path}" fill="none" stroke="none"/>
  {grid}
  <g id="activity-snake">
    {''.join(snake_segments)}
    <animateMotion dur="18s" repeatCount="indefinite" rotate="auto">
      <mpath href="#snake-path"/>
    </animateMotion>
  </g>
  <rect x="720" y="354" width="180" height="142" rx="12" fill="#0d1117" stroke="#30363d"/>
  <text x="746" y="382" fill="#8b949e" font-size="11" letter-spacing="1">CURRENT STREAK</text>
  <text x="746" y="422" fill="#c9d1d9" font-size="38" font-weight="700">{current_streak}</text>
  <text x="790" y="422" fill="#39d353" font-size="14" font-weight="700">DAYS</text>
  <line x1="746" y1="438" x2="874" y2="438" stroke="#30363d"/>
  <text x="746" y="466" fill="#8b949e" font-size="11" letter-spacing="1">LONGEST</text>
  <text x="820" y="466" fill="#c9d1d9" font-size="18" font-weight="700">{longest_streak} DAYS</text>
"""


def render_svg(profile, repositories, languages, activity):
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
    activity_card = render_activity_card(activity)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="532" viewBox="0 0 960 532" role="img" aria-labelledby="title description" font-family="Arial, sans-serif">
  <title id="title">GitHub dashboard for {USERNAME}</title>
  <desc id="description">Public repository, star, fork, follower, language, contribution activity, and streak totals.</desc>
  <rect width="960" height="532" rx="18" fill="#0d1117"/>
  <text x="32" y="43" fill="#c9d1d9" font-family="Arial, sans-serif" font-size="21" font-weight="700">GITHUB SNAPSHOT</text>
  <text x="32" y="65" fill="#8b949e" font-family="Arial, sans-serif" font-size="12">PUBLIC PROFILE · UPDATED {updated}</text>
  <rect x="32" y="84" width="420" height="220" rx="14" fill="#161b22" stroke="#30363d"/>
  <text x="58" y="119" fill="#8957e5" font-family="Arial, sans-serif" font-size="12" font-weight="700" letter-spacing="1">PROFILE STATS</text>
  {''.join(stat_cards)}
  <rect x="478" y="84" width="450" height="220" rx="14" fill="#161b22" stroke="#30363d"/>
  <text x="506" y="119" fill="#8957e5" font-family="Arial, sans-serif" font-size="12" font-weight="700" letter-spacing="1">TOP LANGUAGES · BY CODE SIZE</text>
  {''.join(language_rows)}
{activity_card}
</svg>
"""


def main():
    profile = get_json(f"{API}/users/{USERNAME}")
    repositories = get_repositories()
    languages = collect_languages(repositories)
    activity = get_contribution_data() or get_activity_fallback()
    with open(OUTPUT, "w", encoding="utf-8") as dashboard:
        dashboard.write(render_svg(profile, repositories, languages, activity))
    print(f"Wrote {OUTPUT} using {len(repositories)} public repositories.")


if __name__ == "__main__":
    main()
