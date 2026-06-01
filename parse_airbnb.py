import csv
import json
import re
from datetime import datetime
from html.parser import HTMLParser

URL = "https://www.airbnb.ca/s/cntowe/homes?refinement_paths%5B%5D=%2Fhomes&date_picker_type=calendar&checkin=2026-06-15&checkout=2026-06-16&search_type=search_query"

class ScriptExtractor(HTMLParser):
    def __init__(self, target_id):
        super().__init__()
        self.target_id = target_id
        self.in_target_script = False
        self.script_text = []

    def handle_starttag(self, tag, attrs):
        if tag != "script":
            return

        attrs = dict(attrs)
        if attrs.get("id") == self.target_id:
            self.in_target_script = True

    def handle_data(self, data):
        if self.in_target_script:
            self.script_text.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.in_target_script:
            self.in_target_script = False

    @property
    def text(self):
        return "".join(self.script_text)


def get_primary_price(listing):
    primary_line = (
        listing
        .get("structuredDisplayPrice", {})
        .get("primaryLine", {})
    )

    return (
        primary_line.get("discountedPrice")
        or primary_line.get("price")
        or primary_line.get("accessibilityLabel")
    )


def parse_rating(value):
    if not value:
        return None

    match = re.search(r"\d+(?:\.\d+)?", value)
    if not match:
        return None

    return float(match.group())


def parse_price(value):
    if not value:
        return None

    value = str(value)
    match = re.search(r"\$?([\d,]+(?:\.\d+)?)", value)
    if not match:
        return None

    return float(match.group(1).replace(",", ""))


def format_number(value):
    if value is None:
        return ""

    value = float(value)
    if value == int(value):
        return str(int(value))

    return f"{value:.2f}"


def parse_review_count(value):
    if not value:
        return None

    match = re.search(r"\(([\d,]+)\)", value)
    if not match:
        return None

    return int(match.group(1).replace(",", ""))


def get_listing_id(listing):
    return listing.get("demandStayListing", {}).get("id")


def normalize_text(value):
    if value is None:
        return ""

    return str(value).replace("\xa0", " ").strip()


def history_key(row):
    return (
        normalize_text(row.get("listing_id")),
        normalize_text(row.get("rating_score") or parse_rating(row.get("rating"))),
        normalize_text(row.get("reviews")),
        normalize_text(parse_price(row.get("price"))),
    )


def get_row_value(row, fieldname):
    if fieldname in row:
        return row[fieldname]

    for key, value in row.items():
        if key and key.strip().strip('"') == fieldname:
            return value

    return ""


def normalize_history_file(history_file, fieldnames):
    try:
        with open(history_file, newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            rows = list(reader)
    except FileNotFoundError:
        return

    normalized_fieldnames = ["timestamp", *fieldnames]
    if reader.fieldnames == normalized_fieldnames:
        return

    normalized_rows = []
    for row in rows:
        normalized_row = {
            fieldname: get_row_value(row, fieldname)
            for fieldname in normalized_fieldnames
        }
        normalized_row["rating_score"] = (
            get_row_value(row, "rating_score")
            or format_number(parse_rating(get_row_value(row, "rating")))
        )
        normalized_rows.append(normalized_row)

    with open(history_file, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=normalized_fieldnames)
        writer.writeheader()
        writer.writerows(normalized_rows)


def append_history(rows, fieldnames):
    history_file = "airbnb_listings_history.csv"
    timestamp = datetime.now().isoformat(timespec="seconds")
    existing_keys = set()

    normalize_history_file(history_file, fieldnames)

    try:
        with open(history_file, newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            for row in reader:
                existing_keys.add(history_key(row))
    except FileNotFoundError:
        pass

    new_rows = []
    for row in rows:
        history_row = {
            "timestamp": timestamp,
            **row,
        }
        key = history_key(history_row)

        if key in existing_keys:
            continue

        existing_keys.add(key)
        new_rows.append(history_row)

    write_header = False
    try:
        with open(history_file, encoding="utf-8") as file:
            write_header = file.read(1) == ""
    except FileNotFoundError:
        write_header = True

    with open(history_file, "a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["timestamp", *fieldnames])
        if write_header:
            writer.writeheader()
        writer.writerows(new_rows)

    return len(new_rows), history_file


with open("airbnb_rendered.html", encoding="utf-8") as file:
    html = file.read()

parser = ScriptExtractor("data-deferred-state-0")
parser.feed(html)

data = json.loads(parser.text)

results = data["niobeClientData"][0][1]["data"]["presentation"]["staysSearch"]["results"]["searchResults"]

rows = []
for rank, listing in enumerate(results, start=1):
    rating = listing.get("avgRatingLocalized")
    rating_score = parse_rating(rating)
    price = parse_price(get_primary_price(listing))

    rows.append({
        "rank": rank,
        "listing_id": get_listing_id(listing),
        "title": listing.get("title"),
        "name": listing.get("nameLocalized", {}).get("localizedStringWithTranslationPreference"),
        "rating": rating,
        "rating_score": format_number(rating_score),
        "reviews": parse_review_count(rating),
        "rating_detail": listing.get("avgRatingA11yLabel"),
        "price": format_number(price),
    })

ratings = [parse_rating(row["rating_score"]) for row in rows]
ratings = [rating for rating in ratings if rating is not None]

prices = [parse_price(row["price"]) for row in rows]
prices = [price for price in prices if price is not None]

review_counts = [row["reviews"] for row in rows]
review_counts = [count for count in review_counts if count is not None]

avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None
avg_price = round(sum(prices) / len(prices), 2) if prices else None
avg_reviews = round(sum(review_counts) / len(review_counts), 2) if review_counts else None

summary_row = {
    "rank": "",
    "listing_id": "",
    "title": "SUMMARY",
    "name": f"{len(rows)} listings parsed",
    "rating": avg_rating,
    "rating_score": format_number(avg_rating),
    "reviews": avg_reviews,
    "rating_detail": f"Average rating/reviews from {len(ratings)} listings with numeric ratings",
    "price": format_number(avg_price),
}

fieldnames = ["rank", "listing_id", "title", "name", "rating", "rating_score", "reviews", "rating_detail", "price"]

with open("airbnb_listings.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=fieldnames,
    )
    writer.writeheader()
    writer.writerows(rows)
    writer.writerow(summary_row)

history_count, history_file = append_history(rows, fieldnames)

print(f"Saved {len(rows)} listings to airbnb_listings.csv")
print(f"Added {history_count} changed/new listings to {history_file}")
for row in rows[:5]:
    print(row)

print(summary_row)
