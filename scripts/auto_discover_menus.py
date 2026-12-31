import argparse
import csv
import datetime as dt
import html
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

SOURCE_COLS = [
    ("official", "official_url"),
    ("tabelog", "tabelog_url"),
    ("hotpepper", "hotpepper_url"),
    ("gurunavi", "gurunavi_url"),
]

BLOCK_PATTERNS = [
    "captcha",
    "access denied",
    "cloudflare",
    "enable javascript",
    "一時的にアクセスを制限",
    "ロボット",
]


def html_to_clean_text(raw_html: str) -> str:
    cleaned = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw_html, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", "\n", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"\s+", " ", line).strip() for line in cleaned.splitlines()]
    lines = [line for line in lines if len(line) >= 2]
    return "\n".join(lines)


def fetch_url(url: str, timeout: int = 20) -> tuple[int | None, str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.getcode()
            raw_bytes = resp.read()
            encoding = resp.headers.get_content_charset() or "utf-8"
            try:
                text = raw_bytes.decode(encoding, errors="replace")
            except LookupError:
                text = raw_bytes.decode("utf-8", errors="replace")
            return status, text, ""
    except urllib.error.HTTPError as e:
        return e.code, "", f"http_{e.code}"
    except Exception as e:
        return None, "", f"error:{type(e).__name__}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=Path, default=Path("seeds/stores.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/raw_auto"))
    parser.add_argument("--log", type=Path, default=Path("data/reports/fetch_log.jsonl"))
    parser.add_argument("--sleep", type=float, default=1.2)
    parser.add_argument("--limit-stores", type=int, default=0)
    args = parser.parse_args()

    with args.seeds.open(encoding="utf-8", newline="") as f:
        stores = [r for r in csv.DictReader(f) if (r.get("store_id") or "").strip()]

    if args.limit_stores > 0:
        stores = stores[: args.limit_stores]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    args.log.parent.mkdir(parents=True, exist_ok=True)

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    summary = {"ok": 0, "blocked": 0, "failed": 0, "skipped_no_url": 0}

    with args.log.open("a", encoding="utf-8") as log_f:
        for store in stores:
            sid = store["store_id"].strip()
            sname = (store.get("store_name") or "").strip()

            for source, col in SOURCE_COLS:
                url = (store.get(col) or "").strip()
                if not url or not url.startswith(("http://", "https://")):
                    summary["skipped_no_url"] += 1
                    continue

                status, raw_html, err = fetch_url(url)
                clean_text = html_to_clean_text(raw_html) if raw_html else ""
                lower_text = clean_text.lower()

                blocked = (
                    status in (401, 403, 429, 503)
                    or any(pat in lower_text for pat in BLOCK_PATTERNS)
                    or (status == 200 and len(clean_text) < 300)
                )

                out_path = args.out_dir / sid / f"{source}.txt"
                status_label = "failed"

                if status == 200 and not blocked and clean_text:
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_text(clean_text, encoding="utf-8")
                    status_label = "ok"
                    summary["ok"] += 1
                elif blocked:
                    status_label = "blocked"
                    summary["blocked"] += 1
                else:
                    summary["failed"] += 1

                entry = {
                    "fetched_at": now,
                    "store_id": sid,
                    "store_name": sname,
                    "source": source,
                    "url": url,
                    "http_status": status,
                    "status": status_label,
                    "error": err,
                    "text_chars": len(clean_text),
                    "saved_path": str(out_path) if status_label == "ok" else "",
                }
                log_f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                time.sleep(args.sleep)

    print("Auto discovery finished:", summary)


if __name__ == "__main__":
    main()
