"""Build the public demo's monthly aggregates from the official Olist archive."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
from statistics import median
from urllib.request import urlopen
from zipfile import ZipFile


DOWNLOAD = "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"
SOURCE = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
OUTPUT = Path(__file__).with_name("olist-monthly.json")


def rows(archive, table):
    with archive.open(f"olist_{table}_dataset.csv") as file:
        yield from csv.DictReader(TextIOWrapper(file, encoding="utf-8-sig", newline=""))


def aggregate(payload):
    counts = defaultdict(Counter)
    stages = defaultdict(list)
    with ZipFile(BytesIO(payload)) as archive:
        clients = {row["customer_id"]: row["customer_state"] for row in rows(archive, "customers")}
        reviews = {}
        for row in rows(archive, "order_reviews"):
            order_id = row["order_id"]
            candidate = (row["review_answer_timestamp"], row["review_id"], int(row["review_score"]))
            if order_id not in reviews or candidate > reviews[order_id]:
                reviews[order_id] = candidate

        seen = set()
        for row in rows(archive, "orders"):
            order_id = row["order_id"]
            if order_id in seen:
                raise ValueError(f"Duplicate order: {order_id}")
            seen.add(order_id)
            purchase = row["order_purchase_timestamp"]
            promised = row["order_estimated_delivery_date"]
            delivered = row["order_delivered_customer_date"]
            if row["order_status"] != "delivered" or not all((purchase, promised, delivered)):
                continue

            month = purchase[:7]
            late = delivered[:10] > promised[:10]
            score = reviews.get(order_id)
            approved = row["order_approved_at"]
            handed_over = row["order_delivered_carrier_date"]
            duration = None
            if approved and handed_over and approved <= handed_over <= delivered:
                a, h, d = map(datetime.fromisoformat, (approved, handed_over, delivered))
                duration = ((h - a).total_seconds() / 86400, (d - h).total_seconds() / 86400)

            for location in ("BR", clients.get(row["customer_id"], "ND")):
                key = (month, location, int(late))
                counts[key]["orders"] += 1
                if score:
                    counts[key]["reviews"] += 1
                    counts[key]["low_reviews"] += score[2] <= 2
                if duration:
                    stages[key].append(duration)

    months = sorted({month for month, location, _ in counts if location == "BR"
                     and sum(counts.get((month, "BR", flag), {}).get("orders", 0) for flag in (0, 1)) >= 1000})
    facts = []
    for (month, location, late), group in sorted(counts.items()):
        if month not in months or not group["orders"]:
            continue
        durations = stages[month, location, late]
        prep, transit = (map(median, zip(*durations)) if durations else (None, None))
        facts.append([month, location, late, group["orders"], group["reviews"], group["low_reviews"], len(durations), prep, transit])
    return {
        "source": SOURCE, "license": "CC BY-NC-SA 4.0", "sha256_archive": sha256(payload).hexdigest(),
        "months": months, "facts": facts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Local copy of the official Olist ZIP.")
    args = parser.parse_args()
    if args.archive:
        payload = args.archive.read_bytes()
    else:
        with urlopen(DOWNLOAD, timeout=45) as response:
            payload = response.read()
    data = aggregate(payload)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(data['months'])} monthly cohorts, {len(data['facts'])} aggregate rows")


if __name__ == "__main__":
    main()
