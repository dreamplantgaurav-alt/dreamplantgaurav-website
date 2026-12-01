
import json
import urllib.request
import xml.etree.ElementTree as ET
import hashlib

from datetime import datetime, timezone
from pathlib import Path


# ==========================================
# RSS SOURCES
# ==========================================

FEEDS = {
    "GaadiWaadi": "https://gaadiwaadi.com/feed/",
    "Autocar India": "https://www.autocarindia.com/rss/all"
}


# ==========================================
# FILTER KEYWORDS
# ==========================================

KEYWORDS = [
    "upcoming",
    "launch",
    "launching",
    "will launch",
    "to launch",
    "debut",
    "new car",
    "facelift"
]

CAR_KEYWORDS = [
    "car",
    "suv",
    "hatchback",
    "sedan",
    "mpv",
    "electric vehicle",
    "ev"
]


# ==========================================
# FILE PATH
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_FILE = BASE_DIR / "car_candidates.json"


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def current_time():

    return datetime.now(
        timezone.utc
    ).isoformat()


def generate_id(url):

    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:12]


# ==========================================
# FETCH RSS FEED
# ==========================================

def fetch_feed(name, url):

    print(f"\nReading RSS: {name}")

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "DreamPlantGaurav/1.0"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        xml_data = response.read()

    root = ET.fromstring(xml_data)

    results = []

    for item in root.findall(".//item"):

        title = item.findtext(
            "title",
            default=""
        ).strip()

        link = item.findtext(
            "link",
            default=""
        ).strip()

        pub_date = item.findtext(
            "pubDate",
            default=""
        ).strip()

        title_lower = title.lower()

        is_launch_news = any(
            keyword in title_lower
            for keyword in KEYWORDS
        )

        is_car_news = any(
            keyword in title_lower
            for keyword in CAR_KEYWORDS
        )

        if (
            is_launch_news
            and is_car_news
            and link
        ):

            results.append({

                "title": title,

                "url": link,

                "published": pub_date,

                "source": name

            })

    print(
        f"{name}: {len(results)} matching articles"
    )

    return results


# ==========================================
# MAIN
# ==========================================

def main():

    run_time = current_time()

    print("Starting car news discovery...")


    # --------------------------------------
    # LOAD EXISTING DATA
    # --------------------------------------

    if OUTPUT_FILE.exists():

        old_data = json.loads(
            OUTPUT_FILE.read_text(
                encoding="utf-8"
            )
        )

    else:

        old_data = {
            "last_checked": None,
            "discovery_only": True,
            "candidates": []
        }


    # --------------------------------------
    # PRESERVE OLD CANDIDATES
    # --------------------------------------

    existing_candidates = {}

    for item in old_data.get(
        "candidates", []
    ):

        url = item.get("url")

        if not url:
            continue

        item.setdefault(
            "id",
            generate_id(url)
        )

        item.setdefault(
            "first_discovered",
            run_time
        )

        item.setdefault(
            "last_seen",
            run_time
        )

        item.setdefault(
            "status",
            "discovered"
        )

        item.setdefault(
            "india_launch_confirmed",
            False
        )

        existing_candidates[url] = item


    print(
        f"Existing candidates: "
        f"{len(existing_candidates)}"
    )


    # --------------------------------------
    # READ ALL RSS SOURCES
    # --------------------------------------

    discovered_articles = []

    successful_feeds = 0

    failed_feeds = 0

    for source_name, feed_url in FEEDS.items():

        try:

            articles = fetch_feed(
                source_name,
                feed_url
            )

            discovered_articles.extend(
                articles
            )

            successful_feeds += 1

        except Exception as error:

            failed_feeds += 1

            print(
                f"ERROR reading {source_name}: {error}"
            )


    # --------------------------------------
    # PROCESS DISCOVERED ARTICLES
    # --------------------------------------

    new_count = 0

    duplicate_count = 0

    for article in discovered_articles:

        url = article["url"]


        # Existing article
        if url in existing_candidates:

            existing = existing_candidates[url]

            existing["last_seen"] = run_time

            existing.setdefault(
                "id",
                generate_id(url)
            )

            existing.setdefault(
                "first_discovered",
                run_time
            )

            existing.setdefault(
                "status",
                "discovered"
            )

            existing.setdefault(
                "india_launch_confirmed",
                False
            )

            duplicate_count += 1

            print(
                f"DUPLICATE: {article['title']}"
            )


        # New article
        else:

            article["id"] = generate_id(url)

            article["first_discovered"] = (
                run_time
            )

            article["last_seen"] = (
                run_time
            )

            article["status"] = (
                "discovered"
            )

            article["india_launch_confirmed"] = (
                False
            )

            existing_candidates[url] = article

            new_count += 1

            print(
                f"NEW: {article['title']}"
            )


    # --------------------------------------
    # CREATE OUTPUT
    # --------------------------------------

    output = {

        "last_checked": run_time,

        "discovery_only": True,

        "candidates": list(
            existing_candidates.values()
        )

    }


    # --------------------------------------
    # SAVE JSON
    # --------------------------------------

    OUTPUT_FILE.write_text(

        json.dumps(
            output,
            indent=2,
            ensure_ascii=False
        ),

        encoding="utf-8"

    )


    # --------------------------------------
    # SUMMARY
    # --------------------------------------

    print("\n===================================")

    print("CAR NEWS DISCOVERY SUMMARY")

    print(f"Feeds successful: {successful_feeds}")

    print(f"Feeds failed: {failed_feeds}")

    print(f"New articles: {new_count}")

    print(f"Duplicates: {duplicate_count}")

    print(
        f"Total candidates: "
        f"{len(existing_candidates)}"
    )

    print("Output: car_candidates.json")

    print("Discovery completed!")

    print("===================================")


# ==========================================
# EXECUTION
# ==========================================

if __name__ == "__main__":

    main()
