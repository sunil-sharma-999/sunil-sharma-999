#!/usr/bin/env python3
"""Render a Metrics-style calendar from GitHub's public HTML. No API token needed."""

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
import re
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Day:
    date: date
    count: int
    level: int


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.active_tooltip = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.cells[attrs["id"]] = (attrs["data-date"], int(attrs["data-level"]))
        if tag == "tool-tip":
            self.active_tooltip = attrs.get("for")
            self.tooltips[self.active_tooltip] = ""

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.active_tooltip = None

    def handle_data(self, text):
        if self.active_tooltip:
            self.tooltips[self.active_tooltip] += text

    def days(self):
        result = {}
        for key, (day, level) in self.cells.items():
            tooltip = self.tooltips.get(key, "").strip()
            match = re.match(r"([\d,]+) contributions?\b", tooltip)
            if match:
                count = int(match[1].replace(",", ""))
            elif tooltip.startswith("No contributions on "):
                count = 0
            else:
                raise ValueError(f"Missing or unrecognized contribution count for {day}")
            if not 0 <= level <= 4 or bool(count) != bool(level):
                raise ValueError(f"Inconsistent contribution level for {day}")
            parsed_date = date.fromisoformat(day)
            if parsed_date in result:
                raise ValueError(f"Duplicate calendar date: {day}")
            result[parsed_date] = Day(parsed_date, count, level)
        if not result:
            raise ValueError("No contribution calendar found; refusing to render empty data")
        return result


def select_days(calendar, end, duration=180):
    start = end - timedelta(days=duration - 1)
    dates = [start + timedelta(days=i) for i in range(duration)]
    if any(day not in calendar for day in dates):
        raise ValueError("Public calendar is incomplete for the requested date range")
    return [calendar[day] for day in dates]


def render(username, days, refreshed):
    root = ET.Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg", "viewBox": "0 0 900 660",
        "width": "900", "height": "660", "role": "img",
        "aria-labelledby": "title description",
    })
    total = sum(day.count for day in days)
    active = sum(day.count > 0 for day in days)
    peak = max(day.count for day in days)
    ET.SubElement(root, "title", id="title").text = f"{username}'s contribution calendar"
    ET.SubElement(root, "desc", id="description").text = (
        f"{total:,} contributions across {active} active days, "
        f"from {days[0].date.isoformat()} to {days[-1].date.isoformat()}. "
        "Based on the publicly visible GitHub calendar."
    )

    def node(tag, **attrs):
        return ET.SubElement(root, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})

    def text(x, y, value, fill="#a7b6c5", size=15, **attrs):
        element = node("text", x=x, y=y, fill=fill, font_size=size, **attrs)
        element.text = value
        return element

    node("style").text = (
        "text{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}"
        ".cursor{animation:blink 1.3s step-end infinite}"
        "@keyframes blink{50%{opacity:0}}"
        "@media(prefers-reduced-motion:reduce){.cursor{animation:none}}"
    )
    node("rect", x=1, y=1, width=898, height=658, rx=14, fill="#0d1117", stroke="#273541")
    node("path", d="M15 1H885Q899 1 899 15V43H1V15Q1 1 15 1", fill="#161e27")
    for x, color in [(25, "#ff6b6b"), (47, "#ffd166"), (69, "#5ee0a0")]:
        node("circle", cx=x, cy=22, r=5, fill=color)
    text(450, 27, f"{username} — contribution calendar", size=13, text_anchor="middle")
    text(29, 85, "~", fill="#5eead4")
    text(51, 85, "$ calendar --last 180d", fill="#e6edf3", size=18)
    text(29, 116, "each block is a day. height is contribution count.", size=13)

    origin = days[0].date - timedelta(days=(days[0].date.weekday() + 1) % 7)
    palette = ["#1c2935", "#155e59", "#0d9488", "#2dd4bf", "#99f6e4"]

    def shade(color, factor):
        channels = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{int(channel * factor):02x}" for channel in channels)

    coordinates = []
    for day in days:
        week, row = divmod((day.date - origin).days, 7)
        coordinates.append((week, row, day))
    for week, row, day in sorted(coordinates, key=lambda item: (item[0] + item[1], item[0])):
        x, y = 205 + (week - row) * 20, 219 + (week + row) * 9
        height = 2 + (64 * (day.count / peak) ** 0.65 if peak else 0)
        color = palette[day.level]
        group = node("g", data_date=day.date.isoformat(), data_count=day.count)
        ET.SubElement(group, "title").text = f"{day.date.isoformat()}: {day.count} contributions"
        faces = [
            ([(x - 20, y + 9 - height), (x, y + 18 - height), (x, y + 18), (x - 20, y + 9)], shade(color, .64)),
            ([(x, y + 18 - height), (x + 20, y + 9 - height), (x + 20, y + 9), (x, y + 18)], shade(color, .42)),
            ([(x, y - height), (x + 20, y + 9 - height), (x, y + 18 - height), (x - 20, y + 9 - height)], color),
        ]
        for points, fill in faces:
            ET.SubElement(group, "polygon", {
                "points": " ".join(f"{px:.1f},{py:.1f}" for px, py in points),
                "fill": fill, "stroke": "#0d1117", "stroke-width": ".9",
            })

    text(29, 549, f"{days[0].date:%d %b %Y} → {days[-1].date:%d %b %Y}", size=12)
    for x, value, label in [(29, f"{total:,}", "contributions"), (325, str(active), "active days"), (620, str(peak), "busiest day")]:
        text(x, 588, value, fill="#e6edf3", size=29)
        text(x, 611, label, size=12)
    node("path", d="M29 628H871", stroke="#273541")
    text(29, 647, f"public profile · refreshed {refreshed:%d %b %Y}", size=11)
    text(854, 647, "▌", fill="#5eead4", size=14, **{"class": "cursor"})
    return ET.tostring(root, encoding="unicode") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default="sunil-sharma-999")
    parser.add_argument("--html", type=Path, help="Use a downloaded calendar for offline rendering")
    parser.add_argument("--output", type=Path, default=Path("github-profile-metrics.svg"))
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", args.username):
        parser.error("Invalid GitHub username")
    if args.html:
        html = args.html.read_text()
    else:
        request = urllib.request.Request(
            f"https://github.com/users/{args.username}/contributions",
            headers={"User-Agent": "public-profile-calendar", "Accept": "text/html"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            html = response.read().decode("utf-8")
    calendar = CalendarParser()
    calendar.feed(html)
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    days = select_days(calendar.days(), today)
    svg = render(args.username, days, today)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg)
    print(f"Rendered {len(days)} days, {sum(day.count for day in days):,} contributions → {args.output}")


if __name__ == "__main__":
    main()
