"""
Original Data Processor — Unoptimized Version
=============================================
Processes a synthetic sales dataset performing:
  - Data cleaning and normalization
  - Statistical aggregations
  - Top-N ranking
  - Text search / pattern matching
  - Report generation

This version contains several deliberate performance bottlenecks
that will be identified via profiling and fixed in the optimized version.
"""

import math
import re
import random
import string
import time
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Data Generation
# ---------------------------------------------------------------------------

def generate_sales_data(n_records: int = 50_000) -> list:
    """Generate n_records synthetic sales records as a list of dicts."""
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
# BOTTLENECK 1: Repeated string concatenation in a loop (O(n²) memory)
# ---------------------------------------------------------------------------

def clean_product_names(records: list) -> list:
    """Normalize product names to lowercase with no underscores."""
    result = []
    for rec in records:
        # BOTTLENECK: building a new string char-by-char via concatenation
        name = rec["name"]
        cleaned = ""
        for ch in name:
            if ch == "_":
                cleaned = cleaned + " "
            else:
                cleaned = cleaned + ch.lower()
        result.append({**rec, "name": cleaned})
    return result


# ---------------------------------------------------------------------------
# BOTTLENECK 2: O(n²) duplicate detection using nested loops
# ---------------------------------------------------------------------------

def find_duplicate_customers(records: list) -> list:
    """Return list of customer_ids that appear more than once."""
    duplicates = []
    n = len(records)
    for i in range(n):
        for j in range(i + 1, n):
            if records[i]["customer_id"] == records[j]["customer_id"]:
                cid = records[i]["customer_id"]
                if cid not in duplicates:
                    duplicates.append(cid)
    return duplicates


# ---------------------------------------------------------------------------
# BOTTLENECK 3: Recomputing totals redundantly inside nested calls
# ---------------------------------------------------------------------------

def compute_revenue(record: dict) -> float:
    """Compute net revenue for one record."""
    return record["price"] * record["quantity"] * (1 - record["discount"])


def get_total_revenue(records: list) -> float:
    """Sum revenue across all records — calls compute_revenue each time."""
    total = 0.0
    for rec in records:
        total += compute_revenue(rec)
    return total


def get_category_revenue(records: list) -> dict:
    """Revenue grouped by category — recomputes revenue already computed above."""
    cat_rev = {}
    for rec in records:
        cat = rec["category"]
        rev = compute_revenue(rec)          # BOTTLENECK: recomputed, not cached
        if cat not in cat_rev:
            cat_rev[cat] = 0.0
        cat_rev[cat] += rev
    return cat_rev


def get_region_revenue(records: list) -> dict:
    """Revenue grouped by region — recomputes revenue a third time."""
    reg_rev = {}
    for rec in records:
        reg = rec["region"]
        rev = compute_revenue(rec)          # BOTTLENECK: recomputed again
        if reg not in reg_rev:
            reg_rev[reg] = 0.0
        reg_rev[reg] += rev
    return reg_rev


# ---------------------------------------------------------------------------
# BOTTLENECK 4: Inefficient sorting with repeated key recomputation
# ---------------------------------------------------------------------------

def top_n_products_by_revenue(records: list, n: int = 10) -> list:
    """Return the top-N records sorted by revenue descending."""
    # BOTTLENECK: bubble sort instead of built-in sorted()
    data = list(records)
    length = len(data)
    for i in range(length):
        for j in range(0, length - i - 1):
            if compute_revenue(data[j]) < compute_revenue(data[j + 1]):
                data[j], data[j + 1] = data[j + 1], data[j]
    return data[:n]


# ---------------------------------------------------------------------------
# BOTTLENECK 5: Regex compiled inside loop on every call
# ---------------------------------------------------------------------------

def search_products(records: list, pattern: str) -> list:
    """Return records whose product name matches the regex pattern."""
    matches = []
    for rec in records:
        # BOTTLENECK: re.compile called on every iteration
        if re.compile(pattern, re.IGNORECASE).search(rec["name"]):
            matches.append(rec)
    return matches


# ---------------------------------------------------------------------------
# BOTTLENECK 6: Slow standard-deviation using math.sqrt in pure Python loop
# ---------------------------------------------------------------------------

def compute_statistics(records: list) -> dict:
    """Compute mean, variance, std-dev, min, max of revenue."""
    revenues = [compute_revenue(r) for r in records]  # recomputed yet again
    n = len(revenues)

    # Mean
    mean = sum(revenues) / n

    # Variance — pure Python loop
    variance = 0.0
    for r in revenues:
        variance += (r - mean) ** 2
    variance /= n

    std_dev = math.sqrt(variance)

    return {
        "count": n,
        "mean": round(mean, 4),
        "std_dev": round(std_dev, 4),
        "min": round(min(revenues), 4),
        "max": round(max(revenues), 4),
    }


# ---------------------------------------------------------------------------
# BOTTLENECK 7: Report built via repeated string concatenation
# ---------------------------------------------------------------------------

def generate_report(stats: dict, cat_rev: dict, reg_rev: dict,
                    top_products: list) -> str:
    """Build a text report — uses += string concatenation (slow for large output)."""
    report = ""
    report += "=" * 60 + "\n"
    report += "         SALES PERFORMANCE REPORT\n"
    report += "=" * 60 + "\n\n"

    report += "OVERALL STATISTICS\n"
    report += "-" * 40 + "\n"
    for k, v in stats.items():
        report += f"  {k:<12}: {v}\n"
    report += "\n"

    report += "REVENUE BY CATEGORY\n"
    report += "-" * 40 + "\n"
    for cat, rev in sorted(cat_rev.items(), key=lambda x: -x[1]):
        report += f"  {cat:<15}: ${rev:>12,.2f}\n"
    report += "\n"

    report += "REVENUE BY REGION\n"
    report += "-" * 40 + "\n"
    for reg, rev in sorted(reg_rev.items(), key=lambda x: -x[1]):
        report += f"  {reg:<15}: ${rev:>12,.2f}\n"
    report += "\n"

    report += "TOP 10 PRODUCTS BY REVENUE\n"
    report += "-" * 40 + "\n"
    for i, rec in enumerate(top_products, 1):
        report += f"  {i:>2}. {rec['name']:<25} ${compute_revenue(rec):>10,.2f}\n"
    report += "\n"
    report += "=" * 60 + "\n"
    return report


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def run_pipeline(n_records: int = 50_000) -> str:
    records = generate_sales_data(n_records)
    records = clean_product_names(records)
    _dup = find_duplicate_customers(records[:500])   # limit to 500 for O(n²) demo
    total = get_total_revenue(records)
    cat_rev = get_category_revenue(records)
    reg_rev = get_region_revenue(records)
    top10 = top_n_products_by_revenue(records[:2000], n=10)  # limit for bubble sort
    stats = compute_statistics(records)
    _ = search_products(records, r"product_[a-z]{3}")
    report = generate_report(stats, cat_rev, reg_rev, top10)
    return report


if __name__ == "__main__":
    t0 = time.perf_counter()
    report = run_pipeline()
    t1 = time.perf_counter()
    print(report)
    print(f"\n[Original] Total pipeline time: {t1 - t0:.3f}s")
