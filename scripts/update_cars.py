
import hashlib
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import (
    urlsplit,
    urlunsplit,
    parse_qsl,
    urlencode,
)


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
    "launches", "will launch", "to launch",
    "upcoming", "debut", "debuted",
    "unveiled", "revealed", "facelift",
    "spied", "spy shots", "testing",
    "new car", "new suv", "new sedan",
    "production begins", "production starts",
    "goes on sale", "on sale",
]

CAR_KEYWORDS = [
    "car", "cars",
    "suv", "suvs",
    "sedan", "sedans",
    "hatchback", "hatchbacks",
    "mpv", "mpvs",
    "coupe", "crossover", "crossovers",
    "electric car", "electric cars",
    "electric suv", "electric vehicle",
    "plug-in hybrid", "phev",
    "automobile", "automobiles",
    "four-wheeler", "four wheeler",
    "pickup truck", "pickup trucks",
    "ev",
]

BIKE_EXCLUSION_KEYWORDS = [
    "motorcycle", "motorcycles",
    "motorbike", "motorbikes",
    "bike", "bikes",
    "scooter", "scooters", "scooty",
    "two-wheeler", "two wheeler",
    "electric scooter",
    "electric bike",
    "electric motorcycle",
    "moped", "helmet",
]

IRRELEVANT_KEYWORDS = [
    "iphone assembler",
    "smartphone",
    "mobile phone",
    "off-road helmet",
    "patent",
]


# ==========================================
# FILE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_FILE = BASE_DIR / "car_candidates.json"
TEMP_FILE = BASE_DIR / "car_candidates.tmp"


# ==========================================
# HELPER FUNCTIONS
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
        parts = urlsplit((url or "").strip())

        if parts.scheme.lower() not in ("http", "https"):
            return ""

        if not parts.netloc:
            return ""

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
        return ""


def generate_id(url):
    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:12]


# ==========================================
# CAR NEWS FILTER
# ==========================================

def is_relevant_car_article(title):
    title = clean_title(title).lower()

    # Must contain a launch or new-model signal.
    if not contains_keyword(title, LAUNCH_KEYWORDS):
        return False

    # Must contain a vehicle-related term.
    if not contains_keyword(title, CAR_KEYWORDS):
        return False

    # Exclude two-wheeler news.
    if contains_keyword(title, BIKE_EXCLUSION_KEYWORDS):
        return False

    # Exclude unrelated topics.
    if contains_keyword(title, IRRELEVANT_KEYWORDS):
        return False

    return True


# ==========================================
# FETCH RSS FEED
# ==========================================

def fetch_feed(name, feed_url):
    print(f"\nReading RSS: {name}")

    request = urllib.request.Request(
        feed_url,
        headers={
            "User-Agent": "Mozilla/5.0 DreamPlantGaurav/2.0"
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

        url = normalize_url(link)

        if not title or not url:
            continue

        if not is_relevant_car_article(title):
            continue

        articles.append({
            "title": title,
            "url": url,
            "published": published,
            "source": name,
        })

    print(f"{name}: {len(articles)} matching articles")

    return articles


# ==========================================
# LOAD EXISTING DATA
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
            f"Cannot read existing JSON safely: {error}"
        )

    if not isinstance(data, dict):
        raise RuntimeError("Invalid JSON structure.")

    candidates = data.get("candidates", [])

    if not isinstance(candidates, list):
        raise RuntimeError("Candidates must be a list.")

    return candidates


# ==========================================
# MAIN DISCOVERY
# ==========================================

def main():

    run_time = current_time()

    print("Starting car news discovery...")

    old_candidates = load_existing_data()

    print(f"Existing candidates: {len(old_candidates)}")

    discovered_articles = []

    successful_feeds = 0
    failed_feeds = 0

    # Fetch RSS feeds.
    for source_name, feed_url in FEEDS.items():

        try:
            articles = fetch_feed(
                source_name,
                feed_url
            )

            discovered_articles.extend(articles)
            successful_feeds += 1

        except Exception as error:
            failed_feeds += 1

            print(
                f"ERROR reading {source_name}: {error}"
            )

    # Stop if all feeds fail.
    if successful_feeds == 0:

        print(
            "All feeds failed. Existing JSON preserved."
        )

        sys.exit(1)

    # Clean old records only if every feed succeeded.
    allow_cleanup = failed_feeds == 0

    if not allow_cleanup:
        print(
            "WARNING: A feed failed. "
            "Existing records will be preserved."
        )

    candidates_by_url = {}
    preserved_records = []

    removed_count = 0

    # Process existing records.
    for item in old_candidates:

        if not isinstance(item, dict):

            if allow_cleanup:
                removed_count += 1
            else:
                preserved_records.append(item)

            continue

        title = clean_title(item.get("title", ""))
        url = normalize_url(item.get("url", ""))

        if not url or not is_relevant_car_article(title):

            if allow_cleanup:
                removed_count += 1
            else:
                preserved_records.append(item)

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

    print(
        f"Old invalid records removed: {removed_count}"
    )

    # Process newly discovered articles.
    new_count = 0
    duplicate_count = 0

    for article in discovered_articles:

        url = article["url"]

        if url in candidates_by_url:

            candidates_by_url[url]["last_seen"] = run_time

            duplicate_count += 1

            print(
                f"DUPLICATE: {article['title']}"
            )

        else:

            article["id"] = generate_id(url)
            article["first_discovered"] = run_time
            article["last_seen"] = run_time
            article["status"] = "discovered"
            article["india_launch_confirmed"] = False

            candidates_by_url[url] = article

            new_count += 1

            print(
                f"NEW: {article['title']}"
            )

    # Prepare output.
    final_candidates = (
        list(candidates_by_url.values())
        + preserved_records
    )

    output = {
        "last_checked": run_time,
        "discovery_only": True,
        "candidates": final_candidates,
    }

    # Write temporary file first.
    TEMP_FILE.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # Replace output only after successful JSON write.
    TEMP_FILE.replace(OUTPUT_FILE)

    # Final summary.
    print("\n===================================")
    print("CAR NEWS DISCOVERY SUMMARY")
    print(f"Feeds successful: {successful_feeds}")
    print(f"Feeds failed: {failed_feeds}")
    print(f"New articles: {new_count}")
    print(f"Duplicates: {duplicate_count}")
    print(f"Old invalid records removed: {removed_count}")
    print(f"Total candidates: {len(final_candidates)}")
    print(f"Preserved unverified records: {len(preserved_records)}")
    print("Output: car_candidates.json")
    print("Discovery completed!")
    print("===================================")


if __name__ == "__main__":
    main()
