import html
import json
import os
import re
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "Ilay-dev")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

THEMES = {
    "dark": {
        "card": "#121417",
        "border": "#272a30",
        "border_subtle": "#1e2026",
        "text": "#f1f2f4",
        "muted": "#8e939e",
        "dim": "#636873",
        "heat": ["#181b20", "#2f343d", "#525866", "#8c93a3", "#e4e6eb"],
    },
    "light": {
        "card": "#ffffff",
        "border": "#e2e4e8",
        "border_subtle": "#eff0f3",
        "text": "#111317",
        "muted": "#5a606b",
        "dim": "#878d99",
        "heat": ["#f0f1f4", "#d2d5dc", "#9fa5b2", "#595f6c", "#181a1f"],
    },
}

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, SFMono-Regular, 'JetBrains Mono', Menlo, Consolas, monospace"

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def api_get(url):
    headers = {"User-Agent": "Ilay-dev-readme-updater"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def fetch_graphql_contributions():
    if not TOKEN:
        return None, None
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "User-Agent": "Ilay-dev-readme-updater",
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    total = cal["totalContributions"]
    days = []
    for week in cal["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], LEVEL_MAP.get(day["contributionLevel"], 0)))
    return total, days


def fetch_html_contributions():
    raw = api_get(f"https://github.com/users/{USERNAME}/contributions")
    m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", raw)
    total = int(m.group(1).replace(",", "")) if m else 0
    pairs = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', raw)
    if not pairs:
        pairs = re.findall(r'data-level="(\d)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"', raw)
        pairs = [(d, l) for l, d in pairs]
    days = [(d, int(l)) for d, l in pairs]
    return total, days


def fetch_stats():
    user = json.loads(api_get(f"https://api.github.com/users/{USERNAME}"))
    public_repos = int(user.get("public_repos", 0))

    repos = json.loads(api_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100"))
    total_downloads = 0
    for repo in repos:
        if repo.get("fork"):
            continue
        name = repo["name"]
        try:
            releases = json.loads(
                api_get(f"https://api.github.com/repos/{USERNAME}/{name}/releases?per_page=30")
            )
            for rel in releases:
                for asset in rel.get("assets", []):
                    total_downloads += int(asset.get("download_count", 0))
        except Exception:
            pass

    total_contribs, days = None, None
    try:
        total_contribs, days = fetch_graphql_contributions()
    except Exception:
        pass
    if total_contribs is None or not days:
        total_contribs, days = fetch_html_contributions()

    return public_repos, total_contribs, total_downloads, days


def write_svg(rel, content):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content.strip() + "\n")


def make_numbers(public_repos, total_contribs, total_downloads, lang, tn):
    t = THEMES[tn]
    items = [
        (str(public_repos), "PUBLIC REPOS" if lang == "en" else "ÖFFENTLICHE REPOS"),
        (f"{total_contribs:,}", "CONTRIBUTIONS (12M)"),
        (f"{total_downloads:,}", "RELEASE DOWNLOADS" if lang == "en" else "RELEASE-DOWNLOADS"),
    ]
    cw = 860 / 3
    cells = []
    for i, (val, lbl) in enumerate(items):
        x = i * cw
        div = (
            f'<line x1="{x:.1f}" y1="14" x2="{x:.1f}" y2="60" stroke="{t["border_subtle"]}" stroke-width="1"/>'
            if i > 0
            else ""
        )
        cells.append(
            f"""
  {div}
  <text x="{x + 26:.1f}" y="38" font-family="{FONT_SANS}" font-size="24" font-weight="700" letter-spacing="-0.6" fill="{t['text']}">{html.escape(val)}</text>
  <text x="{x + 26:.1f}" y="56" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.8" fill="{t['muted']}">{html.escape(lbl)}</text>"""
        )
    return f"""
<svg xmlns="http://www.w3.org/2000/svg" width="860" height="74" viewBox="0 0 860 74">
  <rect x="0.5" y="0.5" width="859" height="73" rx="9" fill="{t['card']}" stroke="{t['border']}"/>
  {''.join(cells)}
</svg>
"""


def make_heatmap(days, lang, tn):
    t = THEMES[tn]
    title = "ACTIVITY · LAST 12 MONTHS" if lang == "en" else "AKTIVITÄT · LETZTE 12 MONATE"
    rects = []
    for idx, (_, lvl) in enumerate(days):
        col, row = idx // 7, idx % 7
        if col >= 53:
            break
        lvl = min(max(int(lvl), 0), 4)
        rects.append(
            f'<rect x="{24 + col * 15.3:.1f}" y="{34 + row * 13.8:.1f}" width="10.8" height="10.8" rx="2" fill="{t["heat"][lvl]}"/>'
        )
    legend = "".join(
        f'<rect x="{766 + i * 13}" y="14" width="9" height="9" rx="1.8" fill="{c}"/>'
        for i, c in enumerate(t["heat"])
    )
    return f"""
<svg xmlns="http://www.w3.org/2000/svg" width="860" height="138" viewBox="0 0 860 138">
  <rect x="0.5" y="0.5" width="859" height="137" rx="9" fill="{t['card']}" stroke="{t['border']}"/>
  <text x="24" y="22" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.9" fill="{t['dim']}">{title}</text>
  {legend}
  {''.join(rects)}
</svg>
"""


def main():
    public_repos, total_contribs, total_downloads, days = fetch_stats()
    print(f"Stats: repos={public_repos}, contribs={total_contribs}, downloads={total_downloads}, days={len(days)}")
    for lang in ("en", "de"):
        for tn in ("dark", "light"):
            write_svg(
                f"assets/{lang}/numbers-{tn}.svg",
                make_numbers(public_repos, total_contribs, total_downloads, lang, tn),
            )
            write_svg(
                f"assets/{lang}/heatmap-{tn}.svg",
                make_heatmap(days, lang, tn),
            )


if __name__ == "__main__":
    main()
