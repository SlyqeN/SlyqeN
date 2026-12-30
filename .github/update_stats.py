"""Refresh the profile card from GitHub's public contribution calendar."""

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

QUERY = """
query($from: DateTime!, $to: DateTime!) {
  user(login: "SlyqeN") {
    repositories(first: 1, privacy: PUBLIC, ownerAffiliations: [OWNER]) { totalCount }
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def fetch_year(year, today):
    end = min(date(year, 12, 31), today)
    window = {"from": f"{year}-01-01T00:00:00Z", "to": f"{end}T23:59:59Z"}
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": window}).encode(),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                 "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(f"GitHub could not return a complete calendar for {year}")
    return result["data"]["user"]


def statistics(today):
    counts = {}
    # SlyqeN joined in March 2025. GitHub allows one year per query.
    for year in range(2025, today.year + 1):
        user = fetch_year(year, today)
        weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
        if not weeks:
            raise ValueError(f"Empty contribution calendar for {year}")
        for week in weeks:
            for day in week["contributionDays"]:
                when = date.fromisoformat(day["date"])
                if when.year == year and when <= today:
                    counts[when] = day["contributionCount"]

    longest = streak = 0
    yesterday = today - timedelta(days=1)
    last = date.min
    for when in sorted(counts):
        if counts[when]:
            streak = streak + 1 if (when - last).days == 1 else 1
            longest = max(longest, streak)
            last = when
    return {
        "contributions": sum(counts.values()),
        "longest": longest,
        "current": streak if last >= yesterday else 0,
        "repos": user["repositories"]["totalCount"],
    }


def update(svg, values):
    for key, value in values.items():
        pattern = rf'(<text\s+id="{key}"[^>]*>)\d+(</text>)'
        svg, matches = re.subn(pattern, rf'\g<1>{value}\g<2>', svg)
        if matches != 1:
            raise ValueError(f"Expected exactly one text element for {key}")
    return svg


if __name__ == "__main__":
    card = Path("assets/stats.svg")
    values = statistics(datetime.now(timezone.utc).date())
    card.write_bytes(update(card.read_bytes().decode(), values).encode())
