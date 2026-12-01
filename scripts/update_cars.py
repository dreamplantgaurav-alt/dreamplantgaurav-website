
import hashlib
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode


# ==========================================
# RSS SOURCES
# ==========================================

FEEDS = {
    "GaadiWaadi": "https://gaadiwaadi.com/feed/",
    "ZigWheels": "https://www.zigwheels.com/news.rss",
}


# ==========================================
# FILTER KEYWORDS
# ==========================================

LAUNCH_KEYWORDS = [
    "launch", "launched", "launching",
    "will launch", "to launch", "upcoming",
    "debut", "debuted", "unveiled", "revealed",
    "facelift", "spied", "spy shots", "testing",
    "new car", "new suv", "new sedan",
    "production begins", "production starts",
]

CAR_KEYWORDS = [
    "car", "cars", "suv", "suvs",
    "sedan", "sedans", "hatchback",
    "hatchbacks", "mpv", "mpvs",
    "coupe", "crossover", "crossovers",
    "electric vehicle", "automobile",
    "automobiles", "four-wheeler",
    "four wheeler", "pickup truck",
    "plug-in hybrid", "phev",
]

BIKE_EXCLUSION_KEYWORDS = [
    "motorcycle", "motorcycles",
    "motorbike", "motorbikes",
    "bike", "bikes",
    "scooter", "scooters", "scooty",
    "two-wheeler", "two wheeler",
    "electric scooter", "electric bike",
    "electric motorcycle",
    "moped", "helmet",
]

IRRELEVANT_KEYWORDS = [
    "iphone assembler",
    "off-road helmet",
]


# ==========================================
# FILE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_FILE = BASE_DIR / "car_candidates.json"


# ==========================================
# HELPERS
# ==========================================

def current_time():
    return datetime.now(timezone.utc).isoformat()


def clean_title(value):
    value = html.unescape(value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def contains_keyword(text, keywords):
    for keyword in keywords:
        pattern = (
            r"(?<!\w)"
            + re.escape(keyword)
            + r"(?!\w)"
        )
        if re.search(pattern, text):
            return True
    return False


def normalize_url(url):
    try:
        parts = urlsplit(url.strip())

        tracking_prefixes = (
            "utm_", "fbclid", "gclid",
            "mc_cid", "mc_eid",
        )

        query = [
            (key, value)
            for key, value in parse_qsl(parts.query)
            if not key.lower().startswith(tracking_prefixes)
        ]

        path = parts.path.rstrip("/") or "/"

        return urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            path,
            urlencode(query),
            "",
        ))

    except Exception:
        return url.strip()


def generate_id(url):
    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:12]


def is_relevant_car_article(title):
    title = clean_title(title).lower()

    if not contains_keyword(title, LAUNCH_KEYWORDS):
        return False

    if not contains_keyword(title, CAR_KEYWORDS):
        return False

    if contains_keyword(title, BIKE_EXCLUSION_KEYWORDS):
        return False

    if contains_keyword(title, IRRELEVANT_KEYWORDS):
        return False

    return True


# ==========================================
# RSS FETCH
# ==========================================

def fetch_feed(name, feed_url):
    print(f"\nReading RSS: {name}")

    request = urllib.request.Request(
        feed_url,
        headers={
            "User-Agent": "Mozilla/5.0 DreamPlantGaurav/1.0"
        },
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    articles = []

    for item in root.findall(".//item"):
        title = clean_title(
            item.findtext("title", default="")
        )

        link = item.findtext(
            "link", default=""
        ).strip()

        published = item.findtext(
            "pubDate", default=""
        ).strip()

        if not title or not link:
            continue

        if not is_relevant_car_article(title):
            continue

        articles.append({
            "title": title,
            "url": normalize_url(link),
            "published": published,
            "source": name,
        })

    print(f"{name}: {len(articles)} matching articles")
    return articles


# ==========================================
# LOAD EXISTING JSON
# ==========================================

def load_existing_data():
    if not OUTPUT_FILE.exists():
        return []

    try:
        data = json.loads(
            OUTPUT_FILE.read_text(encoding="utf-8")
        )
    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(
            f"Cannot safely read existing JSON: {error}"
        )

    if not isinstance(data, dict):
        raise RuntimeError("Invalid JSON structure.")

    candidates = data.get("candidates", [])

    if not isinstance(candidates, list):
        raise RuntimeError("Candidates must be a list.")

    return candidates


# ==========================================
# MAIN
# ==========================================

def main():
    run_time = current_time()

    print("Starting car news discovery...")

    old_candidates = load_existing_data()
    print(f"Existing candidates: {len(old_candidates)}")

    discovered_articles = []
    successful_feeds = 0
    failed_feeds = 0

    for source_name, feed_url in FEEDS.items():
        try:
            articles = fetch_feed(source_name, feed_url)
            discovered_articles.extend(articles)
            successful_feeds += 1

        except Exception as error:
            failed_feeds += 1
            print(f"ERROR reading {source_name}: {error}")

    # Protect existing data from incomplete feed results.
    if successful_feeds == 0:
        print("All feeds failed. Existing data preserved.")
        sys.exit(1)

    if failed_feeds > 0:
        print(
            "WARNING: At least one feed failed. "
            "Existing candidates will NOT be cleaned this run."
        )

    candidates_by_url = {}
    removed_count = 0

    # Clean existing records only when every feed succeeded.
    for item in old_candidates:
        if not isinstance(item, dict):
            if failed_feeds == 0:
                removed_count += 1
            continue

        title = clean_title(item.get("title", ""))
        url = normalize_url(item.get("url", ""))

        if not url:
            if failed_feeds == 0:
                removed_count += 1
                continue

        if failed_feeds == 0 and not is_relevant_car_article(title):
            removed_count += 1
            continue

        item["title"] = title
        item["url"] = url

        item.setdefault("id", generate_id(url))
        item.setdefault("first_discovered", run_time)
        item.setdefault("last_seen", run_time)
        item.setdefault("status", "discovered")
        item.setdefault("india_launch_confirmed", False)

        if url not in candidates_by_url:
            candidates_by_url[url] = item

    print(f"Old invalid records removed: {removed_count}")

    new_count = 0
    duplicate_count = 0

    for article in discovered_articles:
        url = article["url"]

        if url in candidates_by_url:
            candidates_by_url[url]["last_seen"] = run_time
            duplicate_count += 1
            print(f"DUPLICATE: {article['title']}")

        else:
            article["id"] = generate_id(url)
            article["first_discovered"] = run_time
            article["last_seen"] = run_time
            article["status"] = "discovered"
            article["india_launch_confirmed"] = False

            candidates_by_url[url] = article
            new_count += 1
            print(f"NEW: {article['title']}")

    output = {
        "last_checked": run_time,
        "discovery_only": True,
        "candidates": list(candidates_by_url.values()),
    }

    OUTPUT_FILE.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("\n===================================")
    print("CAR NEWS DISCOVERY SUMMARY")
    print(f"Feeds successful: {successful_feeds}")
    print(f"Feeds failed: {failed_feeds}")
    print(f"New articles: {new_count}")
    print(f"Duplicates: {duplicate_count}")
    print(f"Old invalid records removed: {removed_count}")
    print(f"Total candidates: {len(candidates_by_url)}")
    print("Output: car_candidates.json")
    print("Discovery completed!")
    print("===================================")


if __name__ == "__main__":
    main()
