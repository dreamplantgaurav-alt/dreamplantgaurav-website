import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

# RSS sources are used for discovery only.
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


def fetch_feed(name, url):
    print(f"Reading RSS: {name}")

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "DreamPlantGaurav/1.0"
        }
    )

    with urllib.request.urlopen(request, timeout=20) as response:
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
            word in text for word in KEYWORDS
        )

        is_car_related = any(
            word in text for word in CAR_KEYWORDS
        )

        if is_upcoming and is_car_related and link:

            results.append({
                "title": title,
                "url": link,
                "published": pub_date,
                "source": name
            })

    return results


def main():

    candidates = []

    for name, url in FEEDS.items():

        try:
            candidates.extend(
                fetch_feed(name, url)
            )

        except Exception as error:
            print(f"Feed error ({name}): {error}")

    # Remove duplicate article URLs
    unique = {
        item["url"]: item
        for item in candidates
    }

    output = {
        "last_checked": datetime.now(
            timezone.utc
        ).isoformat(),

        "discovery_only": True,

        "candidates": list(unique.values())
    }

    # Save discovery results to JSON file
    Path("car_candidates.json").write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print(f"Found {len(unique)} possible car articles.")

    print("Saved results to car_candidates.json")


if __name__ == "__main__":
    main()
