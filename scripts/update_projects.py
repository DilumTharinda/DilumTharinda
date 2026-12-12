#!/usr/bin/env python3
"""Sync the Featured Projects section in README.md with active GitHub repositories."""

from __future__ import annotations

import base64
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "DilumTharinda")
MAX_PROJECTS = int(os.environ.get("MAX_PROJECTS", "6"))
README_PATH = Path(__file__).resolve().parent.parent / "README.md"

START_MARKER = "<!-- PROJECTS:START -->"
END_MARKER = "<!-- PROJECTS:END -->"

IGNORE_REPOS = {
    "DilumTharinda",
    "git-practice",
    "git-assignment",
    "skills-introduction-to-github",
    "Web-Development-Beginner-Course",
}

ICON_COLOR = "%2338ef7d"

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u27BF"
    "\uFE0F"
    "\u200D"
    "]+",
    flags=re.UNICODE,
)


def api_get(url: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-updater",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def strip_emojis(text: str) -> str:
    cleaned = EMOJI_PATTERN.sub("", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def format_repo_title(name: str) -> str:
    parts = re.split(r"[-_]+", name)
    formatted = []
    for part in parts:
        if not part:
            continue
        if any(c.isupper() for c in part):
            formatted.append(part)
        else:
            formatted.append(part.capitalize())
    return " ".join(formatted)


def clean_markdown_line(line: str) -> str:
    line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
    line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"<[^>]+>", "", line)
    line = re.sub(r"[`*_~]+", "", line)
    line = re.sub(r"^>+\s*", "", line)
    return strip_emojis(line)


def fetch_readme_summary(repo_name: str) -> str:
    try:
        data = api_get(f"https://api.github.com/repos/{USERNAME}/{repo_name}/readme")
        raw = base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, ValueError):
        return ""

    in_code_block = False
    for raw_line in raw.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or not stripped:
            continue
        if stripped.startswith(("#", "---", "===", "|", "<img", "<p", "<div", "<a", "![")):
            continue
        if stripped.startswith(("- ", "* ", "+ ")):
            continue
        cleaned = clean_markdown_line(stripped)
        if len(cleaned) >= 25 and not cleaned.lower().startswith(("course:", "version:", "team:", "live site:")):
            return cleaned
    return ""


def fetch_languages(repo_name: str, fallback_lang: str | None) -> list[str]:
    try:
        langs = api_get(f"https://api.github.com/repos/{USERNAME}/{repo_name}/languages")
        if isinstance(langs, dict) and langs:
            return list(langs.keys())[:4]
    except (urllib.error.HTTPError, urllib.error.URLError):
        pass
    return [fallback_lang] if fallback_lang else []


def pick_icon(repo_name: str, description: str, languages: list[str]) -> str:
    haystack = f"{repo_name} {description} {' '.join(languages)}".lower()
    if any(k in haystack for k in ("portfolio", "website", "web-app", "cms")):
        return "globe"
    if any(k in haystack for k in ("guardian", "safety", "security", "geofence", "alert")):
        return "shield-check"
    if any(k in haystack for k in ("docker", "container", "kubernetes", "devops", "pipeline")):
        return "container"
    if any(k in haystack for k in ("event", "calendar", "booking")):
        return "calendar"
    if any(k in haystack for k in ("academic", "resource", "education", "notes", "course")):
        return "book-open"
    if any(k in haystack for k in ("task", "planora", "todo")):
        return "check-square"
    if any(k in haystack for k in ("quickbite", "food", "mart", "shop", "commerce")):
        return "shopping-bag"
    if any(k in haystack for k in ("weather", "forecast")):
        return "cloud-sun"
    if any(k in haystack for k in ("mobile", "android", "kotlin", "react native", "expo", "bus")):
        return "smartphone"
    if any(k in haystack for k in ("iot", "robot", "micromouse", "mailbox", "embedded", "arduino")):
        return "cpu"
    return "folder-git-2"


def truncate(text: str, limit: int = 155) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:-")
    return f"{cut}..."


def build_description(repo: dict[str, Any], languages: list[str]) -> str:
    raw_desc = strip_emojis(repo.get("description") or "")
    generic = {"university project", "iot project", "assignment", "project"}
    if len(raw_desc) >= 25 and raw_desc.lower() not in generic:
        return truncate(raw_desc)

    readme_summary = fetch_readme_summary(repo["name"])
    if readme_summary:
        return truncate(readme_summary)

    if raw_desc:
        return truncate(raw_desc)

    stack_str = ", ".join(languages[:2]) if languages else "software"
    return f"Active {stack_str} project — explore the repository for source code and implementation details."


def format_month_year(iso_ts: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return dt.strftime("%b %Y")
    except ValueError:
        return iso_ts[:7]


def render_project_cell(project: dict[str, Any]) -> str:
    icon_url = f"https://api.iconify.design/lucide/{project['icon']}.svg?color={ICON_COLOR}"
    title = html.escape(project["title"])
    repo_url = html.escape(project["url"], quote=True)
    desc = html.escape(project["description"])
    stack = html.escape(", ".join(project["languages"]) if project["languages"] else "Multiple")
    updated = html.escape(project["updated"])

    links = [f'<a href="{repo_url}">Repository</a>']
    if project["homepage"]:
        hp = html.escape(project["homepage"], quote=True)
        links.append(f'<a href="{hp}">Live Demo</a>')
    links_html = " &middot; ".join(links)

    return (
        '    <td width="50%" valign="top">\n'
        f'      <h3><img src="{icon_url}" width="18" height="18" alt="" /> <a href="{repo_url}">{title}</a></h3>\n'
        f'      <p>{desc}</p>\n'
        f'      <p><b>Stack:</b> {stack}<br><sub>{links_html} &middot; Updated {updated}</sub></p>\n'
        '    </td>'
    )


def render_table(projects: list[dict[str, Any]]) -> str:
    rows = []
    for i in range(0, len(projects), 2):
        pair = projects[i : i + 2]
        cells = [render_project_cell(p) for p in pair]
        if len(cells) == 1:
            cells.append('    <td width="50%" valign="top"></td>')
        rows.append("  <tr>\n" + "\n".join(cells) + "\n  </tr>")

    return '<table align="center" width="100%">\n' + "\n".join(rows) + "\n</table>"


def get_active_projects() -> list[dict[str, Any]]:
    repos = api_get(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner&sort=pushed"
    )
    filtered = [
        r
        for r in repos
        if not r.get("fork")
        and not r.get("archived")
        and r.get("name") not in IGNORE_REPOS
    ]
    filtered.sort(key=lambda r: r.get("pushed_at") or r.get("updated_at") or "", reverse=True)

    projects = []
    for repo in filtered[:MAX_PROJECTS]:
        languages = fetch_languages(repo["name"], repo.get("language"))
        description = build_description(repo, languages)
        homepage = (repo.get("homepage") or "").strip()
        if homepage and not homepage.startswith(("http://", "https://")):
            homepage = f"https://{homepage}"

        projects.append(
            {
                "name": repo["name"],
                "title": format_repo_title(repo["name"]),
                "url": repo["html_url"],
                "homepage": homepage,
                "description": description,
                "languages": languages,
                "icon": pick_icon(repo["name"], description, languages),
                "updated": format_month_year(repo.get("pushed_at") or repo.get("updated_at") or ""),
            }
        )
    return projects


def update_readme(projects_html: str) -> bool:
    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        flags=re.DOTALL,
    )
    if not pattern.search(content):
        print(f"Markers {START_MARKER} / {END_MARKER} not found in {README_PATH}", file=sys.stderr)
        sys.exit(1)

    replacement = f"{START_MARKER}\n{projects_html}\n{END_MARKER}"
    updated = pattern.sub(replacement, content, count=1)

    if updated == content:
        print("README.md is already up to date.")
        return False

    README_PATH.write_text(updated, encoding="utf-8")
    print("Updated Featured Projects in README.md.")
    return True


def main() -> None:
    projects = get_active_projects()
    if not projects:
        print("No active projects found; skipping update.", file=sys.stderr)
        sys.exit(1)
    table_html = render_table(projects)
    update_readme(table_html)


if __name__ == "__main__":
    main()
