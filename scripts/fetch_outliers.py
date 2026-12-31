#!/usr/bin/env python3
"""Zero-dependency YouTube Outlier Radar v3 (runs on GitHub Actions US runners).
Fetches public RSS feeds of verified high-scale Outlier & PDF Benchmark channels,
filters strictly >= 250K views, tags target channel (@FlipMaskOfficial / @PepperyToons),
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
MAX_ITEMS = 15

MY_CHANNELS = [
    {
        "handle": "@FlipMaskOfficial",
        "slug": "flipmask",
        "name": "FlipMask",
        "channel_id": "UCIwndud1KDv67ImwBlVDCcw",
        "target_channel": "@FlipMaskOfficial",
        "tier": "owned",
    },
    {
        "handle": "@PepperyToons",
        "slug": "felfeli",
        "name": "PepperyToons (فلفلی)",
        "channel_id": "UCqI9ZYaEFT0Fnwn0yPv_xig",
        "target_channel": "@PepperyToons",
        "tier": "owned",
    },
]


CHANNELS = [
    # --- Active Viral Shorts Outlier Channels (verified live) ---
    {
        "handle": "@rezatito-q8b",
        "name": "reza tito",
        "channel_id": "UC-2C4GOyCo3CrBKy8VzrDRA",
        "target_channel": "@FlipMaskOfficial",
        "tier": "outlier",
    },
    {
        "handle": "@SuMiuShorts",
        "name": "Su Miu Shorts",
        "channel_id": "UC_F_esbeBF-h8V4lio0dklg",
        "target_channel": "@FlipMaskOfficial",
        "tier": "outlier",
    },
    {
        "handle": "@Fajne_konto",
        "name": "Cool Girl",
        "channel_id": "UC-kGSUoU6FSuw0EzVl-gKUw",
        "target_channel": "@FlipMaskOfficial",
        "tier": "outlier",
    },
    {
        "handle": "@RedziLive",
        "name": "RedziLive",
        "channel_id": "UCNVlAY0F7xw7k30OG_5ecJQ",
        "target_channel": "@FlipMaskOfficial",
        "tier": "outlier",
    },
    # --- Mega Benchmarks from channel_success_analysis.pdf (verified UC IDs) ---
    {
        "handle": "@naturalhabitatshorts",
        "name": "Natural Habitat Shorts",
        "channel_id": "UCSb_Sui6FBxVS4_ROsrU_Iw",
        "target_channel": "@PepperyToons",
        "tier": "benchmark",
    },
    {
        "handle": "@stokestwins",
        "name": "Stokes Twins",
        "channel_id": "UCbp9MyKCTEww4CxEzc_Tp0Q",
        "target_channel": "@FlipMaskOfficial",
        "tier": "benchmark",
    },
    {
        "handle": "@DanielLaBelle",
        "name": "Daniel LaBelle",
        "channel_id": "UCb8vrqP8Z7Oz9ZTYvUtjUHQ",
        "target_channel": "@FlipMaskOfficial",
        "tier": "benchmark",
    },
    {
        "handle": "@zhong",
        "name": "Zhong",
        "channel_id": "UCyagEfIN1okQ-s996XAqCFQ",
        "target_channel": "@FlipMaskOfficial",
        "tier": "benchmark",
    },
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
            "target_channel": ch.get("target_channel", "@FlipMaskOfficial"),
            "tier": ch.get("tier", "outlier"),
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
            req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0 LeaderOutlierRadar/3.0"})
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
        "radar_version": "Y-3",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "min_views_gate": MIN_VIEWS,
        "channels_monitored": len(CHANNELS),
        "count": len(unique[:MAX_ITEMS]),
        "items": unique[:MAX_ITEMS],
        "errors": errors,
    }
    Path("outliers.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote outliers.json with {payload['count']} outliers across {len(CHANNELS)} channels ({len(errors)} errors).")

    # Also sync Mehdi's own YouTube channels safely from US GitHub Actions runner
    my_channels_out: Dict[str, Any] = {}
    my_errors: List[str] = []
    for ch in MY_CHANNELS:
        rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['channel_id']}"
        try:
            req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0 LeaderChannelSync/9.2"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                xml_text = resp.read().decode("utf-8", errors="replace")
            vids = parse_feed(xml_text, ch, min_views=0)
            vids_sorted = sorted(vids, key=lambda x: x.get("published_at", ""), reverse=True)
            my_channels_out[ch["slug"]] = {
                "handle": ch["handle"],
                "name": ch["name"],
                "channel_id": ch["channel_id"],
                "total_recent_videos": len(vids_sorted),
                "latest_title": vids_sorted[0]["title"] if vids_sorted else "",
                "latest_url": vids_sorted[0]["url"] if vids_sorted else "",
                "latest_views": vids_sorted[0]["views"] if vids_sorted else 0,
                "latest_published_at": vids_sorted[0]["published_at"] if vids_sorted else "",
                "videos": vids_sorted[:10],
            }
        except Exception as exc:
            my_errors.append(f"{ch['handle']}: {exc}")

    my_payload = {
        "ok": True,
        "phase": "V9.2",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channels": my_channels_out,
        "items": [v for c in my_channels_out.values() for v in c.get("videos", [])[:5]],
        "errors": my_errors,
    }
    Path("my_channels.json").write_text(json.dumps(my_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote my_channels.json for {len(my_channels_out)} owned channels ({len(my_errors)} errors).")



if __name__ == "__main__":
    main()
