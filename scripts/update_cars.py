import json
import urllib.request
import xml.etree.ElementTree as ET
import hashlib

from datetime import datetime, timezone
from pathlib import Path


# RSS Sources
FEEDS = {
    "GaadiWaadi": "https://gaadiwaadi.com/feed/"
}


# Keywords for discovering car news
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


# Current time in UTC
def current_time():
    return datetime.now(timezone.utc).isoformat()


# Generate unique ID for every article
def generate_id(url):
    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:12]


# Read RSS feed
def fetch_feed(name, url):

    print(f"Reading RSS: {name}")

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

        text = title.lower()

        is_upcoming = any(
            word in text
            for word in KEYWORDS
        )

        is_car_related = any(
            word in text
            for word in CAR_KEYWORDS
        )

        if (
            is_upcoming
            and is_car_related
            and link
        ):

            results.append({
                "title": title,
                "url": link,
                "published": pub_date,
                "source": name
            })

    return results


# Main function
def main():

    file_path = Path("car_candidates.json")

    # Load previous candidates
    if file_path.exists():

        old_data = json.loads(
            file_path.read_text(
                encoding="utf-8"
            )
        )

    else:

        old_data = {
            "last_checked": None,
            "discovery_only": True,
            "candidates": []
        }


    # Existing articles indexed by URL
    existing_candidates = {
        item["url"]: item
        for item in old_data.get(
            "candidates", []
        )
    }


    # Collect new articles
    new_articles = []

    for name, url in FEEDS.items():

        try:

            articles = fetch_feed(
                name,
                url
            )

            new_articles.extend(articles)

        except Exception as error:

            print(
                f"Feed error ({name}): {error}"
            )


    # Merge new articles with old articles
    for article in new_articles:

        article_url = article["url"]

        if article_url in existing_candidates:

            # Article already exists
            existing_candidates[
                article_url
            ]["last_seen"] = current_time()

            print(
                f"Duplicate skipped: {article['title']}"
            )

        else:

            # New article discovered
            article["id"] = generate_id(
                article_url
            )

            article["first_discovered"] = (
                current_time()
            )

            article["last_seen"] = (
                current_time()
            )

            article["status"] = "discovered"

            article["india_launch_confirmed"] = (
                False
            )

            existing_candidates[
                article_url
            ] = article

            print(
                f"NEW ARTICLE: {article['title']}"
            )


    # Save everything
    output = {

        "last_checked": current_time(),

        "discovery_only": True,

        "candidates": list(
            existing_candidates.values()
        )
    }


    file_path.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )


    print("\n----------------------")

    print(
        f"Total articles: {len(existing_candidates)}"
    )

    print(
        "Saved to car_candidates.json"
    )

    print(
        "Discovery completed successfully!"
    )


if __name__ == "__main__":
    main()
