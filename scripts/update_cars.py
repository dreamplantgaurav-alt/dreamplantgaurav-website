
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
from html.parser import HTMLParser


FEEDS = {
    "GaadiWaadi": "https://gaadiwaadi.com/feed/",
    "ZigWheels": "https://www.zigwheels.com/news.rss",
}

LAUNCH_KEYWORDS = [
    "launch", "launched", "launching", "launches",
    "upcoming", "debut", "debuted", "unveiled",
    "revealed", "facelift", "spied", "spy shots",
    "testing", "new car", "new suv", "new sedan",
    "production begins", "production starts",
    "goes on sale", "on sale",
]

CAR_KEYWORDS = [
    "car", "cars", "suv", "suvs", "sedan", "sedans",
    "hatchback", "mpv", "coupe", "crossover",
    "electric car", "electric suv", "electric vehicle",
    "plug-in hybrid", "phev", "automobile",
    "four-wheeler", "four wheeler", "pickup truck",
    "ev",
]

BIKE_EXCLUSION_KEYWORDS = [
    "motorcycle", "motorcycles", "motorbike", "motorbikes",
    "bike", "bikes", "scooter", "scooters", "scooty",
    "two-wheeler", "two wheeler", "electric scooter",
    "electric bike", "electric motorcycle", "moped", "helmet",
]

IRRELEVANT_KEYWORDS = [
    "iphone assembler", "smartphone", "mobile phone",
    "off-road helmet", "patent",
]

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_FILE = BASE_DIR / "car_candidates.json"
TEMP_FILE = BASE_DIR / "car_candidates.tmp"


def current_time():
    return datetime.now(timezone.utc).isoformat()


def clean_title(value):
    value = html.unescape(value or "")
    return re.sub(r"\s+", " ", value).strip()


def contains_keyword(text, keywords):
    return any(
        re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text)
        for word in keywords
    )


def normalize_url(url):
    try:
        parts = urlsplit((url or "").strip())

        if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
            return ""

        query = [
            (key, value)
            for key, value in parse_qsl(parts.query)
            if not key.lower().startswith(
                ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid")
            )
        ]

        return urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/") or "/",
            urlencode(query),
            "",
        ))
    except Exception:
        return ""


def generate_id(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]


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


class ImageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = ""

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta" or self.image:
            return

        values = dict(attrs)
        key = (
            values.get("property")
            or values.get("name")
            or ""
        ).lower()

        if key in (
            "og:image",
            "og:image:secure_url",
            "twitter:image",
            "twitter:image:src",
        ):
            candidate = values.get("content", "").strip()

            if candidate.startswith(("http://", "https://")):
                self.image = candidate


def extract_article_image(url):
    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; DreamPlantGaurav/2.0)"
            },
        )

        with urllib.request.urlopen(request, timeout=12) as response:
            content_type = response.headers.get("Content-Type", "")

            if "text/html" not in content_type.lower():
                return ""

            page = response.read(500000).decode("utf-8", errors="ignore")

        parser = ImageParser()
        parser.feed(page)

        return parser.image

    except Exception as error:
        print(f"Image unavailable for {url}: {error}")
        return ""


def get_rss_image(item):
    # RSS enclosure image
    for element in item.findall("enclosure"):
        image_url = element.attrib.get("url", "")
        if image_url.startswith(("http://", "https://")):
            return image_url

    # Media RSS thumbnail/content
    for element in item.iter():
        tag = element.tag.lower()

        if tag.endswith("thumbnail") or tag.endswith("content"):
            image_url = element.attrib.get("url", "")
            if image_url.startswith(("http://", "https://")):
                return image_url

    return ""


def fetch_feed(name, feed_url):
    print(f"\nReading RSS: {name}")

    request = urllib.request.Request(
        feed_url,
        headers={"User-Agent": "Mozilla/5.0 DreamPlantGaurav/2.0"},
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    articles = []

    for item in root.findall(".//item"):
        title = clean_title(item.findtext("title", default=""))
        link = item.findtext("link", default="").strip()
        published = item.findtext("pubDate", default="").strip()

        url = normalize_url(link)

        if not title or not url:
            continue

        if not is_relevant_car_article(title):
            continue

        image_url = get_rss_image(item)

        if not image_url:
            image_url = extract_article_image(url)

        articles.append({
            "title": title,
            "url": url,
            "published": published,
            "source": name,
            "image": image_url,
        })

    print(f"{name}: {len(articles)} matching articles")
    return articles


def load_existing_data():
    if not OUTPUT_FILE.exists():
        return []

    try:
        data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(f"Cannot read existing JSON safely: {error}")

    if not isinstance(data, dict):
        raise RuntimeError("Invalid JSON structure.")

    candidates = data.get("candidates", [])

    if not isinstance(candidates, list):
        raise RuntimeError("Candidates must be a list.")

    return candidates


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

    if successful_feeds == 0:
        print("All feeds failed. Existing JSON preserved.")
        sys.exit(1)

    allow_cleanup = failed_feeds == 0

    if not allow_cleanup:
        print("WARNING: A feed failed. Existing records will be preserved.")

    candidates_by_url = {}
    preserved_records = []

    removed_count = 0
    image_count = 0

    for item in old_candidates:
        if not isinstance(item, dict):
            if not allow_cleanup:
                preserved_records.append(item)
            else:
                removed_count += 1
            continue

        title = clean_title(item.get("title", ""))
        url = normalize_url(item.get("url", ""))

        if not url or not is_relevant_car_article(title):
            if not allow_cleanup:
                preserved_records.append(item)
            else:
                removed_count += 1
            continue

        item["title"] = title
        item["url"] = url
        item.setdefault("id", generate_id(url))
        item.setdefault("first_discovered", run_time)
        item["last_seen"] = item.get("last_seen", run_time)
        item.setdefault("status", "discovered")
        item.setdefault("india_launch_confirmed", False)

        if not item.get("image"):
            item["image"] = extract_article_image(url)

        if item.get("image"):
            image_count += 1

        if url not in candidates_by_url:
            candidates_by_url[url] = item

    new_count = 0
    duplicate_count = 0

    for article in discovered_articles:
        url = article["url"]

        if url in candidates_by_url:
            existing = candidates_by_url[url]
            existing["last_seen"] = run_time

            if not existing.get("image") and article.get("image"):
                existing["image"] = article["image"]

            duplicate_count += 1
        else:
            article["id"] = generate_id(url)
            article["first_discovered"] = run_time
            article["last_seen"] = run_time
            article["status"] = "discovered"
            article["india_launch_confirmed"] = False

            candidates_by_url[url] = article
            new_count += 1

    final_candidates = (
        list(candidates_by_url.values()) + preserved_records
    )

    output = {
        "last_checked": run_time,
        "discovery_only": True,
        "candidates": final_candidates,
    }

    TEMP_FILE.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    TEMP_FILE.replace(OUTPUT_FILE)

    print("\n===================================")
    print("CAR NEWS DISCOVERY SUMMARY")
    print(f"Feeds successful: {successful_feeds}")
    print(f"Feeds failed: {failed_feeds}")
    print(f"New articles: {new_count}")
    print(f"Duplicates: {duplicate_count}")
    print(f"Old invalid records removed: {removed_count}")
    print(f"Articles with images: {image_count}")
    print(f"Total candidates: {len(final_candidates)}")
    print("Output: car_candidates.json")
    print("Discovery completed!")
    print("===================================")


if __name__ == "__main__":
    main()
