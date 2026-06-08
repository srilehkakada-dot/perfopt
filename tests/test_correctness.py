"""
tests/test_correctness.py
Verifies that the optimized version produces results identical
(within floating-point tolerance) to the original.
"""

import sys
import os
import math
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import original.data_processor as orig
import optimized.data_processor as opt

N = 5_000   # smaller dataset for fast test runs
SEED_RECORDS_ORIG = orig.generate_sales_data(N)
SEED_RECORDS_OPT  = opt.generate_sales_data(N)

TOL = 1e-6  # floating-point tolerance


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def orig_records():
    return orig.generate_sales_data(N)

@pytest.fixture(scope="module")
def opt_records():
    return opt.generate_sales_data(N)

@pytest.fixture(scope="module")
def orig_cleaned(orig_records):
    return orig.clean_product_names(orig_records)

@pytest.fixture(scope="module")
def opt_cleaned(opt_records):
    return opt.clean_product_names(opt_records)

@pytest.fixture(scope="module")
def opt_with_revenue(opt_cleaned):
    return opt.attach_revenue(list(opt_cleaned))


# ---------------------------------------------------------------------------
# Data generation — both use same seed so output is identical
# ---------------------------------------------------------------------------

class TestDataGeneration:
    def test_same_record_count(self, orig_records, opt_records):
        assert len(orig_records) == len(opt_records) == N

    def test_same_fields(self, orig_records, opt_records):
        assert set(orig_records[0].keys()) == set(opt_records[0].keys()) - {"revenue"}

    def test_same_prices(self, orig_records, opt_records):
        for o, p in zip(orig_records, opt_records):
            assert abs(o["price"] - p["price"]) < TOL

    def test_same_customer_ids(self, orig_records, opt_records):
        orig_ids = [r["customer_id"] for r in orig_records]
        opt_ids  = [r["customer_id"] for r in opt_records]
        assert orig_ids == opt_ids


# ---------------------------------------------------------------------------
# clean_product_names
# ---------------------------------------------------------------------------

class TestCleanProductNames:
    def test_same_length(self, orig_cleaned, opt_cleaned):
        assert len(orig_cleaned) == len(opt_cleaned)

    def test_names_are_lowercase(self, opt_cleaned):
        for rec in opt_cleaned:
            assert rec["name"] == rec["name"].lower()

    def test_no_underscores(self, opt_cleaned):
        for rec in opt_cleaned:
            assert "_" not in rec["name"]

    def test_same_cleaned_names(self, orig_cleaned, opt_cleaned):
        for o, p in zip(orig_cleaned, opt_cleaned):
            assert o["name"] == p["name"], f"Mismatch: {o['name']!r} vs {p['name']!r}"


# ---------------------------------------------------------------------------
# find_duplicate_customers
# ---------------------------------------------------------------------------

class TestFindDuplicateCustomers:
    def test_same_duplicates(self, orig_records, opt_records):
        orig_dups = set(orig.find_duplicate_customers(orig_records[:500]))
        opt_dups  = set(opt.find_duplicate_customers(opt_records[:500]))
        assert orig_dups == opt_dups

    def test_all_duplicates_appear_more_than_once(self, opt_records):
        from collections import Counter
        counts = Counter(r["customer_id"] for r in opt_records)
        dups = set(opt.find_duplicate_customers(opt_records))
        for cid in dups:
            assert counts[cid] > 1

    def test_no_false_positives(self, opt_records):
        from collections import Counter
        counts = Counter(r["customer_id"] for r in opt_records)
        dups = set(opt.find_duplicate_customers(opt_records))
        for cid, cnt in counts.items():
            if cnt == 1:
                assert cid not in dups


# ---------------------------------------------------------------------------
# Revenue computations
# ---------------------------------------------------------------------------

class TestRevenue:
    def test_attach_revenue_correct_formula(self, opt_with_revenue, opt_cleaned):
        for rec_rev, rec_clean in zip(opt_with_revenue, opt_cleaned):
            expected = rec_clean["price"] * rec_clean["quantity"] * (1 - rec_clean["discount"])
            assert abs(rec_rev["revenue"] - expected) < TOL

    def test_total_revenue_matches(self, orig_cleaned, opt_with_revenue):
        orig_total = orig.get_total_revenue(orig_cleaned)
        opt_total  = opt.get_total_revenue(opt_with_revenue)
        assert abs(orig_total - opt_total) < 1.0   # allow tiny float drift

    def test_category_revenue_same_keys(self, orig_cleaned, opt_with_revenue):
        orig_cats = set(orig.get_category_revenue(orig_cleaned).keys())
        opt_cats  = set(opt.get_category_revenue(opt_with_revenue).keys())
        assert orig_cats == opt_cats

    def test_category_revenue_same_values(self, orig_cleaned, opt_with_revenue):
        orig_cat = orig.get_category_revenue(orig_cleaned)
        opt_cat  = opt.get_category_revenue(opt_with_revenue)
        for cat in orig_cat:
            assert abs(orig_cat[cat] - opt_cat[cat]) < 1.0

    def test_region_revenue_same_values(self, orig_cleaned, opt_with_revenue):
        orig_reg = orig.get_region_revenue(orig_cleaned)
        opt_reg  = opt.get_region_revenue(opt_with_revenue)
        for reg in orig_reg:
            assert abs(orig_reg[reg] - opt_reg[reg]) < 1.0


# ---------------------------------------------------------------------------
# Top-N products
# ---------------------------------------------------------------------------

class TestTopNProducts:
    def test_returns_n_records(self, opt_with_revenue):
        top = opt.top_n_products_by_revenue(opt_with_revenue, n=10)
        assert len(top) == 10

    def test_top10_are_actually_top10(self, opt_with_revenue):
        top10 = opt.top_n_products_by_revenue(opt_with_revenue, n=10)
        top10_revs = sorted([r["revenue"] for r in top10], reverse=True)
        all_revs = sorted([r["revenue"] for r in opt_with_revenue], reverse=True)
        assert top10_revs == all_revs[:10]

    def test_same_top10_ids_as_original(self, orig_cleaned, opt_with_revenue):
        top_orig = set(r["id"] for r in orig.top_n_products_by_revenue(orig_cleaned[:2000], 10))
        top_opt  = set(r["id"] for r in opt.top_n_products_by_revenue(opt_with_revenue[:2000], 10))
        assert top_orig == top_opt


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

class TestSearchProducts:
    def test_returns_list(self, opt_with_revenue):
        result = opt.search_products(opt_with_revenue, r"product [a-z]{3}")
        assert isinstance(result, list)

    def test_all_matches_contain_pattern(self, opt_with_revenue):
        import re
        pattern = re.compile(r"product [a-z]{3}", re.IGNORECASE)
        results = opt.search_products(opt_with_revenue, r"product [a-z]{3}")
        for rec in results:
            assert pattern.search(rec["name"])

    def test_no_false_negatives(self, opt_with_revenue):
        import re
        pattern = re.compile(r"product [a-z]{3}", re.IGNORECASE)
        result_ids = {r["id"] for r in opt.search_products(opt_with_revenue, r"product [a-z]{3}")}
        for rec in opt_with_revenue:
            if pattern.search(rec["name"]):
                assert rec["id"] in result_ids


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

class TestStatistics:
    def test_same_keys(self, orig_cleaned, opt_with_revenue):
        orig_stats = orig.compute_statistics(orig_cleaned)
        opt_stats  = opt.compute_statistics(opt_with_revenue)
        assert set(orig_stats.keys()) == set(opt_stats.keys())

    def test_count_matches(self, orig_cleaned, opt_with_revenue):
        orig_stats = orig.compute_statistics(orig_cleaned)
        opt_stats  = opt.compute_statistics(opt_with_revenue)
        assert orig_stats["count"] == opt_stats["count"]

    def test_mean_close(self, orig_cleaned, opt_with_revenue):
        orig_stats = orig.compute_statistics(orig_cleaned)
        opt_stats  = opt.compute_statistics(opt_with_revenue)
        assert abs(orig_stats["mean"] - opt_stats["mean"]) < 1.0

    def test_std_dev_close(self, orig_cleaned, opt_with_revenue):
        orig_stats = orig.compute_statistics(orig_cleaned)
        opt_stats  = opt.compute_statistics(opt_with_revenue)
        assert abs(orig_stats["std_dev"] - opt_stats["std_dev"]) < 1.0

    def test_min_max_close(self, orig_cleaned, opt_with_revenue):
        orig_stats = orig.compute_statistics(orig_cleaned)
        opt_stats  = opt.compute_statistics(opt_with_revenue)
        assert abs(orig_stats["min"] - opt_stats["min"]) < 1.0
        assert abs(orig_stats["max"] - opt_stats["max"]) < 1.0


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

class TestReport:
    def test_report_contains_sections(self, opt_with_revenue):
        stats   = opt.compute_statistics(opt_with_revenue)
        cat_rev = opt.get_category_revenue(opt_with_revenue)
        reg_rev = opt.get_region_revenue(opt_with_revenue)
        top10   = opt.top_n_products_by_revenue(opt_with_revenue, 10)
        report  = opt.generate_report(stats, cat_rev, reg_rev, top10)

        assert "SALES PERFORMANCE REPORT" in report
        assert "OVERALL STATISTICS" in report
        assert "REVENUE BY CATEGORY" in report
        assert "REVENUE BY REGION" in report
        assert "TOP 10 PRODUCTS" in report

    def test_report_is_string(self, opt_with_revenue):
        stats   = opt.compute_statistics(opt_with_revenue)
        cat_rev = opt.get_category_revenue(opt_with_revenue)
        reg_rev = opt.get_region_revenue(opt_with_revenue)
        top10   = opt.top_n_products_by_revenue(opt_with_revenue, 10)
        report  = opt.generate_report(stats, cat_rev, reg_rev, top10)
        assert isinstance(report, str)
        assert len(report) > 200

    def test_full_pipeline_runs(self):
        report = opt.run_pipeline(1000)
        assert isinstance(report, str)
        assert "SALES PERFORMANCE REPORT" in report
