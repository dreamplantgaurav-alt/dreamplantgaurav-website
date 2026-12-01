
import json
import urllib.request
import xml.etree.ElementTree as ET
import hashlib

from datetime import datetime, timezone
from pathlib import Path


# ==========================================
# CONFIGURATION
# ==========================================

FEEDS = {
    "GaadiWaadi": "https://gaadiwaadi.com/feed/"
}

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
# PATHS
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
# RSS FETCHING
# ==========================================

def fetch_feed(name, url):

    print(f"Reading RSS feed: {name}")

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "DreamPlantGaurav/1.0"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=20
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

    return results


# ==========================================
# MAIN PROGRAM
# ==========================================

def main():

    run_time = current_time()

    print("Starting car news discovery...")


    # --------------------------------------
    # LOAD OLD DATA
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
    # PRESERVE OLD ARTICLES
    # --------------------------------------

    existing_candidates = {}

    for item in old_data.get(
        "candidates", []
    ):

        article_url = item.get("url")

        if not article_url:
            continue

        # Preserve existing article data
        item.setdefault(
            "id",
            generate_id(article_url)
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

        existing_candidates[
            article_url
        ] = item


    print(
        f"Previously saved articles: "
        f"{len(existing_candidates)}"
    )


    # --------------------------------------
    # FETCH RSS FEEDS
    # --------------------------------------

    new_articles = []

    successful_feeds = 0

    for name, url in FEEDS.items():

        try:

            articles = fetch_feed(
                name,
                url
            )

            new_articles.extend(
                articles
            )

            successful_feeds += 1

            print(
                f"Successfully read {name}"
            )

        except Exception as error:

            print(
                f"Feed error ({name}): {error}"
            )


    # --------------------------------------
    # PROCESS ARTICLES
    # --------------------------------------

    new_count = 0

    duplicate_count = 0

    for article in new_articles:

        article_url = article["url"]


        # Already discovered
        if article_url in existing_candidates:

            existing = existing_candidates[
                article_url
            ]

            # Update last seen
            existing["last_seen"] = run_time

            # Preserve original ID
            existing.setdefault(
                "id",
                generate_id(article_url)
            )

            # Preserve first discovered date
            existing.setdefault(
                "first_discovered",
                run_time
            )

            # Preserve existing status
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


        # Newly discovered article
        else:

            article["id"] = generate_id(
                article_url
            )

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

            existing_candidates[
                article_url
            ] = article

            new_count += 1

            print(
                f"NEW ARTICLE: {article['title']}"
            )


    # --------------------------------------
    # SAVE OUTPUT
    # --------------------------------------

    output = {

        "last_checked": run_time,

        "discovery_only": True,

        "candidates": list(
            existing_candidates.values()
        )

    }


    # Save only if the JSON can be created
    json_output = json.dumps(
        output,
        indent=2,
        ensure_ascii=False
    )

    OUTPUT_FILE.write_text(
        json_output,
        encoding="utf-8"
    )


    # --------------------------------------
    # SUMMARY
    # --------------------------------------

    print("\n================================")

    print("DISCOVERY SUMMARY")

    print(f"Successful RSS feeds: {successful_feeds}")

    print(f"New articles: {new_count}")

    print(f"Duplicates detected: {duplicate_count}")

    print(
        f"Total saved articles: "
        f"{len(existing_candidates)}"
    )

    print(
        f"Last checked: {run_time}"
    )

    print(
        f"Output file: {OUTPUT_FILE}"
    )

    print("Discovery completed successfully!")

    print("================================")


if __name__ == "__main__":
    main()
