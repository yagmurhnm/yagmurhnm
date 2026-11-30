#!/usr/bin/env python3
"""Fetch GitHub contribution calendar data and write data/contributions.json.

Uses the GitHub GraphQL API when GITHUB_TOKEN (or GH_PAT) is set, and falls
back to parsing GitHub's public contributions calendar HTML otherwise.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "yagmurhnm")
ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = Path(os.environ.get("CONTRIBUTIONS_JSON", ROOT / "data" / "contributions.json"))

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
            weekday
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def fetch_via_graphql(username: str, token: str) -> list[dict[str, Any]]:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "yagmurhnm-profile-cards/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if data.get("errors"):
        raise RuntimeError(f"GraphQL errors: {data['errors']}")

    calendar = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days: list[dict[str, Any]] = []
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            days.append(
                {
                    "date": day["date"],
                    "count": int(day["contributionCount"]),
                    "level": LEVEL_MAP.get(day["contributionLevel"], 0),
                    "weekday": int(day["weekday"]),
                }
            )
    days.sort(key=lambda d: d["date"])
    return days


def fetch_via_public_html(username: str) -> list[dict[str, Any]]:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "yagmurhnm-profile-cards/1.0",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        html_text = resp.read().decode("utf-8", errors="replace")

    tooltips = dict(
        re.findall(
            r'<tool-tip[^>]*for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]+)</tool-tip>',
            html_text,
        )
    )

    days: list[dict[str, Any]] = []
    for match in re.finditer(r'<td([^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*)>', html_text):
        attrs, date_str = match.group(1), match.group(2)
        id_match = re.search(r'id="([^"]+)"', attrs)
        level_match = re.search(r'data-level="(\d+)"', attrs)
        cid = id_match.group(1) if id_match else ""
        level = int(level_match.group(1)) if level_match else 0

        tip = tooltips.get(cid, "").strip()
        count_match = re.match(r"(\d+)\s+contribution", tip)
        count = int(count_match.group(1)) if count_match else 0

        dt = date.fromisoformat(date_str)
        weekday = (dt.weekday() + 1) % 7
        days.append(
            {
                "date": date_str,
                "count": count,
                "level": level,
                "weekday": weekday,
            }
        )

    if not days:
        raise RuntimeError(f"Could not parse any contribution days from {url}")

    days.sort(key=lambda d: d["date"])
    return days


def compute_payload(username: str, days: list[dict[str, Any]], source: str) -> dict[str, Any]:
    total = sum(d["count"] for d in days)
    active_days = sum(1 for d in days if d["count"] > 0)
    total_days = len(days)

    longest_streak = 0
    longest_start = ""
    longest_end = ""
    run = 0
    run_start = ""
    for d in days:
        if d["count"] > 0:
            if run == 0:
                run_start = d["date"]
            run += 1
            if run > longest_streak:
                longest_streak = run
                longest_start = run_start
                longest_end = d["date"]
        else:
            run = 0

    current_streak = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["count"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["count"] > 0:
        current_streak += 1
        idx -= 1

    busiest = max(days, key=lambda d: (d["count"], d["date"]))

    monthly_totals: OrderedDict[str, int] = OrderedDict()
    for d in days:
        ym = d["date"][:7]
        monthly_totals[ym] = monthly_totals.get(ym, 0) + d["count"]

    month_keys = list(monthly_totals.keys())[-12:]
    months = []
    for ym in month_keys:
        dt = datetime.strptime(ym, "%Y-%m")
        months.append(
            {
                "month": ym,
                "label": dt.strftime("%b"),
                "year": dt.year,
                "count": monthly_totals[ym],
            }
        )

    weeks: list[list[dict[str, Any]]] = []
    current_week: list[dict[str, Any]] = []
    for d in days:
        if d["weekday"] == 0 and current_week:
            weeks.append(current_week)
            current_week = []
        current_week.append(d)
    if current_week:
        weeks.append(current_week)

    return {
        "username": username,
        "source": source,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date_range": {
            "start": days[0]["date"],
            "end": days[-1]["date"],
        },
        "total_contributions": total,
        "stats": {
            "current_streak": current_streak,
            "longest_streak": longest_streak,
            "longest_streak_range": [longest_start, longest_end] if longest_streak else [],
            "active_days": active_days,
            "total_days": total_days,
            "busiest_day": {
                "date": busiest["date"],
                "count": busiest["count"],
            },
            "average_per_active_day": round(total / active_days, 1) if active_days else 0.0,
        },
        "months": months,
        "weeks": weeks,
    }


def main() -> int:
    token = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    days: list[dict[str, Any]] | None = None
    source = "public_html"

    if token:
        try:
            days = fetch_via_graphql(USERNAME, token)
            source = "graphql"
        except Exception as exc:
            print(f"[warn] GraphQL fetch failed ({exc}); falling back to public calendar.", file=sys.stderr)

    if days is None:
        days = fetch_via_public_html(USERNAME)
        source = "public_html"

    payload = compute_payload(USERNAME, days, source)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    s = payload["stats"]
    print(
        f"Wrote {OUTPUT_PATH} ({source}): "
        f"{payload['total_contributions']} contributions, "
        f"active={s['active_days']}/{s['total_days']}, "
        f"streak={s['current_streak']}d (longest {s['longest_streak']}d), "
        f"busiest={s['busiest_day']['date']} ({s['busiest_day']['count']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
