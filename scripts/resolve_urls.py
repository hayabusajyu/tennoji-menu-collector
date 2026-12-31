import argparse
import csv
import html
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

DOMAIN_RULES = {
    "tabelog_url": ("tabelog.com", r"https?://tabelog\.com/osaka/[^\"'&<>]+"),
    "hotpepper_url": ("hotpepper.jp", r"https?://www\.hotpepper\.jp/str[^\"'&<>]+"),
    "gurunavi_url": ("gnavi.co.jp", r"https?://r\.gnavi\.co\.jp/[^\"'&<>]+"),
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}


def unwrap_ddg_url(href: str) -> str:
    href = html.unescape(href)
    if "uddg=" in href:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        if "uddg" in qs:
            return qs["uddg"][0]
    return href


def search_ddg(query: str, timeout: int = 20) -> list[str]:
    q = urllib.parse.quote_plus(query)
    url = f"https://html.duckduckgo.com/html/?q={q}"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except Exception:
        return []

    raw_urls = re.findall(r'href="([^"]+)"', body)
    urls: list[str] = []
    for u in raw_urls:
        real = unwrap_ddg_url(u)
        if real.startswith(("http://", "https://")) and "duckduckgo.com" not in real:
            urls.append(real)
    return urls


def pick_best_url(urls: list[str], col: str) -> str:
    if col == "tabelog_url":
        for u in urls:
            if re.match(r"^https?://tabelog\.com/osaka/A\d+/A\d+/\d+/?", u):
                return re.sub(r"/(party|dtlmenu|dtlphotolst|map)/?.*$", "/", u)
        for u in urls:
            if "tabelog.com/osaka/" in u:
                return u
    elif col == "hotpepper_url":
        for u in urls:
            if "hotpepper.jp/str" in u:
                return u.split("?")[0]
    elif col == "gurunavi_url":
        for u in urls:
            if "gnavi.co.jp" in u or "gurunavi.com" in u:
                return u.split("?")[0]
    elif col == "official_url":
        skip_domains = (
            "tabelog.com",
            "hotpepper.jp",
            "gnavi.co.jp",
            "gurunavi.com",
            "retty.me",
            "tripadvisor.",
            "google.",
            "youtube.com",
            "instagram.com",
            "facebook.com",
            "x.com",
            "twitter.com",
            "wikipedia.org",
        )
        for u in urls:
            host = urllib.parse.urlparse(u).netloc.lower()
            if host and not any(d in host for d in skip_domains):
                return u
    return ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=Path, default=Path("seeds/stores.csv"))
    parser.add_argument("--sleep", type=float, default=1.5)
    parser.add_argument("--limit-stores", type=int, default=0)
    args = parser.parse_args()

    with args.seeds.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    target_rows = rows[: args.limit_stores] if args.limit_stores > 0 else rows
    updated = 0

    for row in target_rows:
        name = (row.get("store_name") or "").strip()
        if not name:
            continue

        needed = [
            col for col in ("tabelog_url", "hotpepper_url", "gurunavi_url", "official_url")
            if not (row.get(col) or "").strip()
        ]
        if not needed:
            continue

        for col in needed:
            site_hint = {
                "tabelog_url": "site:tabelog.com/osaka",
                "hotpepper_url": "site:hotpepper.jp/str",
                "gurunavi_url": "site:r.gnavi.co.jp",
                "official_url": "メニュー 公式",
            }[col]
            query = f"{name} 天王寺 {site_hint}"
            candidates = search_ddg(query)
            picked = pick_best_url(candidates, col)
            if picked:
                row[col] = picked
                updated += 1
            time.sleep(args.sleep)

    with args.seeds.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"URL resolution finished. Updated fields: {updated}")


if __name__ == "__main__":
    main()
