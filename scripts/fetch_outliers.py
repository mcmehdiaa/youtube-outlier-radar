#!/usr/bin/env python3
"""Zero-dependency YouTube Outlier Radar (runs on GitHub Actions US runners).
Fetches public RSS feeds of verified high-scale channels, filters strictly >= 250K views,
and writes outliers.json for Leader/n8n to pull without ever touching YouTube from Iran.
"""
from __future__ import annotations

import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

MIN_VIEWS = 250_000
MAX_ITEMS = 10

CHANNELS = [
    {"handle": "@rezatito-q8b", "name": "reza tito", "channel_id": "UC-2C4GOyCo3CrBKy8VzrDRA"},
    {"handle": "@SuMiuShorts", "name": "Su Miu Shorts", "channel_id": "UC_F_esbeBF-h8V4lio0dklg"},
    {"handle": "@Fajne_konto", "name": "Cool Girl", "channel_id": "UC-kGSUoU6FSuw0EzVl-gKUw"},
    {"handle": "@RedziLive", "name": "RedziLive", "channel_id": "UCNVlAY0F7xw7k30OG_5ecJQ"},
]

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def format_views(v: int) -> str:
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    return f"{round(v / 1_000)}K"


def parse_feed(xml_text: str, ch: Dict[str, str], min_views: int = MIN_VIEWS) -> List[Dict[str, Any]]:
    root = ET.fromstring(xml_text)
    results: List[Dict[str, Any]] = []
    for entry in root.findall("atom:entry", NS)[:10]:
        vid = (entry.findtext("yt:videoId", "", NS) or "").strip()
        title = (entry.findtext("atom:title", "Untitled", NS) or "Untitled").strip()
        published = (entry.findtext("atom:published", "", NS) or "").strip()
        link_el = entry.find("atom:link", NS)
        link = link_el.attrib.get("href", "") if link_el is not None else ""
        if not link and vid:
            link = f"https://www.youtube.com/shorts/{vid}"
        stats = entry.find(".//media:statistics", NS)
        views = int(stats.attrib.get("views", "0")) if stats is not None else 0
        if views < min_views:
            continue
        results.append({
            "video_id": vid,
            "channel_handle": ch["handle"],
            "channel_name": ch["name"],
            "title": title,
            "url": link,
            "views": views,
            "views_label": format_views(views),
            "published_at": published,
        })
    return results


def main() -> None:
    all_items: List[Dict[str, Any]] = []
    errors: List[str] = []
    for ch in CHANNELS:
        rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['channel_id']}"
        try:
            req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0 LeaderOutlierRadar/2.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                xml_text = resp.read().decode("utf-8", errors="replace")
            all_items.extend(parse_feed(xml_text, ch))
        except Exception as exc:
            errors.append(f"{ch['handle']}: {exc}")

    # Deduplicate by video_id and sort by views descending
    seen = set()
    unique: List[Dict[str, Any]] = []
    for it in sorted(all_items, key=lambda x: x["views"], reverse=True):
        key = it["video_id"] or it["url"]
        if key in seen:
            continue
        seen.add(key)
        unique.append(it)

    payload = {
        "ok": True,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "min_views_gate": MIN_VIEWS,
        "count": len(unique[:MAX_ITEMS]),
        "items": unique[:MAX_ITEMS],
        "errors": errors,
    }
    Path("outliers.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote outliers.json with {payload['count']} outliers ({len(errors)} channel errors).")


if __name__ == "__main__":
    main()
