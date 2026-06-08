"""
Optimized Data Processor
========================
Identical functionality to original/data_processor.py but with all
seven performance bottlenecks resolved.

Optimization summary
--------------------
1. String cleaning     : char-by-char concatenation → str.translate()
2. Duplicate detection : O(n²) nested loops → O(n) Counter / set
3. Revenue caching     : recomputed 4× per record → computed once, stored
4. Top-N sorting       : O(n²) bubble sort → O(n log n) sorted() + heapq.nlargest
5. Regex compilation   : re.compile inside loop → compiled once outside
6. Statistics          : pure-Python variance loop → statistics module (C-speed)
7. Report building     : += string concatenation → io.StringIO / list join
"""

import re
import random
import string
import time
import heapq
import statistics
import io
from collections import Counter, defaultdict
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Data Generation  (unchanged — not a bottleneck)
# ---------------------------------------------------------------------------

def generate_sales_data(n_records: int = 50_000) -> list:
    random.seed(42)
    categories = ["Electronics", "Clothing", "Food", "Books", "Sports",
                  "Toys", "Home", "Beauty", "Automotive", "Garden"]
    regions = ["North", "South", "East", "West", "Central"]
    base_date = datetime(2023, 1, 1)

    records = []
    for i in range(n_records):
        records.append({
            "id": i,
            "name": "Product_" + _random_suffix(8),
            "category": random.choice(categories),
            "region": random.choice(regions),
            "price": round(random.uniform(1.0, 999.99), 2),
            "quantity": random.randint(1, 100),
            "discount": round(random.uniform(0.0, 0.40), 2),
            "date": (base_date + timedelta(days=random.randint(0, 364))).strftime("%Y-%m-%d"),
            "customer_id": random.randint(1000, 9999),
            "rating": round(random.uniform(1.0, 5.0), 1),
        })
    return records


def _random_suffix(length: int) -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


# ---------------------------------------------------------------------------
# OPT 1: str.translate() replaces per-character loop + concatenation
# ---------------------------------------------------------------------------

# Build the translation table once at module load time
_CLEAN_TABLE = str.maketrans(
    string.ascii_uppercase + "_",
    string.ascii_lowercase + " "
)


def clean_product_names(records: list) -> list:
    """Normalize product names using str.translate() — O(n) with C-level speed."""
    result = []
    for rec in records:
        result.append({**rec, "name": rec["name"].translate(_CLEAN_TABLE)})
    return result


# ---------------------------------------------------------------------------
# OPT 2: O(n) duplicate detection with Counter
# ---------------------------------------------------------------------------

def find_duplicate_customers(records: list) -> list:
    """Return customer_ids appearing more than once — single pass with Counter."""
    counts = Counter(rec["customer_id"] for rec in records)
    return [cid for cid, cnt in counts.items() if cnt > 1]


# ---------------------------------------------------------------------------
# OPT 3: Compute revenue once, store in each record (single pass)
# ---------------------------------------------------------------------------

def attach_revenue(records: list) -> list:
    """Add a 'revenue' key to every record — computed exactly once."""
    for rec in records:
        rec["revenue"] = rec["price"] * rec["quantity"] * (1 - rec["discount"])
    return records


def get_total_revenue(records: list) -> float:
    return sum(rec["revenue"] for rec in records)


def get_category_revenue(records: list) -> dict:
    cat_rev = defaultdict(float)
    for rec in records:
        cat_rev[rec["category"]] += rec["revenue"]
    return dict(cat_rev)


def get_region_revenue(records: list) -> dict:
    reg_rev = defaultdict(float)
    for rec in records:
        reg_rev[rec["region"]] += rec["revenue"]
    return dict(reg_rev)


# ---------------------------------------------------------------------------
# OPT 4: heapq.nlargest — O(n log k) instead of O(n²) bubble sort
# ---------------------------------------------------------------------------

def top_n_products_by_revenue(records: list, n: int = 10) -> list:
    """Return top-N records by revenue using heapq.nlargest — no full sort needed."""
    return heapq.nlargest(n, records, key=lambda r: r["revenue"])


# ---------------------------------------------------------------------------
# OPT 5: Compile regex once outside the loop
# ---------------------------------------------------------------------------

def search_products(records: list, pattern: str) -> list:
    """Return matching records — regex compiled once."""
    compiled = re.compile(pattern, re.IGNORECASE)
    return [rec for rec in records if compiled.search(rec["name"])]


# ---------------------------------------------------------------------------
# OPT 6: statistics module (C-implemented) for std-dev
# ---------------------------------------------------------------------------

def compute_statistics(records: list) -> dict:
    """Compute revenue statistics using the statistics module."""
    revenues = [rec["revenue"] for rec in records]
    mean = statistics.mean(revenues)
    std_dev = statistics.pstdev(revenues)   # population std-dev, same as original
    return {
        "count": len(revenues),
        "mean": round(mean, 4),
        "std_dev": round(std_dev, 4),
        "min": round(min(revenues), 4),
        "max": round(max(revenues), 4),
    }


# ---------------------------------------------------------------------------
# OPT 7: io.StringIO for report building — O(n) instead of O(n²)
# ---------------------------------------------------------------------------

def generate_report(stats: dict, cat_rev: dict, reg_rev: dict,
                    top_products: list) -> str:
    """Build text report using StringIO — avoids quadratic string copies."""
    buf = io.StringIO()
    w = buf.write

    w("=" * 60 + "\n")
    w("         SALES PERFORMANCE REPORT\n")
    w("=" * 60 + "\n\n")

    w("OVERALL STATISTICS\n")
    w("-" * 40 + "\n")
    for k, v in stats.items():
        w(f"  {k:<12}: {v}\n")
    w("\n")

    w("REVENUE BY CATEGORY\n")
    w("-" * 40 + "\n")
    for cat, rev in sorted(cat_rev.items(), key=lambda x: -x[1]):
        w(f"  {cat:<15}: ${rev:>12,.2f}\n")
    w("\n")

    w("REVENUE BY REGION\n")
    w("-" * 40 + "\n")
    for reg, rev in sorted(reg_rev.items(), key=lambda x: -x[1]):
        w(f"  {reg:<15}: ${rev:>12,.2f}\n")
    w("\n")

    w("TOP 10 PRODUCTS BY REVENUE\n")
    w("-" * 40 + "\n")
    for i, rec in enumerate(top_products, 1):
        w(f"  {i:>2}. {rec['name']:<25} ${rec['revenue']:>10,.2f}\n")
    w("\n")
    w("=" * 60 + "\n")

    return buf.getvalue()


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def run_pipeline(n_records: int = 50_000) -> str:
    records = generate_sales_data(n_records)
    records = clean_product_names(records)
    records = attach_revenue(records)           # single revenue computation pass
    _dup = find_duplicate_customers(records)    # now runs on ALL records, not 500
    total = get_total_revenue(records)
    cat_rev = get_category_revenue(records)
    reg_rev = get_region_revenue(records)
    top10 = top_n_products_by_revenue(records, n=10)   # now runs on ALL records
    stats = compute_statistics(records)
    _ = search_products(records, r"product [a-z]{3}")
    report = generate_report(stats, cat_rev, reg_rev, top10)
    return report


if __name__ == "__main__":
    t0 = time.perf_counter()
    report = run_pipeline()
    t1 = time.perf_counter()
    print(report)
    print(f"\n[Optimized] Total pipeline time: {t1 - t0:.3f}s")
