"""
profiler.py — Profiles both versions and writes results to profiling/
"""

import cProfile
import pstats
import timeit
import io
import os
import sys
import time
import json

# Make both modules importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "original"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "optimized"))

import original.data_processor as orig
import optimized.data_processor as opt

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "profiling")
os.makedirs(OUTPUT_DIR, exist_ok=True)

N_RECORDS = 50_000
TIMEIT_REPEATS = 3


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def profile_function(func, label: str, *args, **kwargs):
    """Run cProfile on func(*args, **kwargs) and return (result, stats_string)."""
    pr = cProfile.Profile()
    pr.enable()
    result = func(*args, **kwargs)
    pr.disable()

    stream = io.StringIO()
    ps = pstats.Stats(pr, stream=stream).sort_stats("cumulative")
    ps.print_stats(20)
    stats_text = stream.getvalue()

    outpath = os.path.join(OUTPUT_DIR, f"cprofile_{label}.txt")
    with open(outpath, "w") as f:
        f.write(f"cProfile output — {label}\n{'='*60}\n")
        f.write(stats_text)
    print(f"  Saved: {outpath}")
    return result, stats_text


def timeit_pipeline(module, repeats: int = TIMEIT_REPEATS) -> list:
    """Time module.run_pipeline() N times and return list of durations."""
    times = []
    for i in range(repeats):
        t0 = time.perf_counter()
        module.run_pipeline(N_RECORDS)
        t1 = time.perf_counter()
        times.append(round(t1 - t0, 4))
        print(f"    run {i+1}/{repeats}: {times[-1]:.4f}s")
    return times


def timeit_function(func, label, *args):
    """Time a single function and return duration."""
    t0 = time.perf_counter()
    result = func(*args)
    t1 = time.perf_counter()
    elapsed = round(t1 - t0, 6)
    print(f"    {label}: {elapsed:.6f}s")
    return result, elapsed


# ---------------------------------------------------------------------------
# Per-function micro-benchmarks
# ---------------------------------------------------------------------------

def bench_individual_functions():
    print("\n" + "="*60)
    print("INDIVIDUAL FUNCTION BENCHMARKS")
    print("="*60)

    # Shared data
    records_orig = orig.generate_sales_data(N_RECORDS)
    records_opt  = opt.generate_sales_data(N_RECORDS)

    results = {}

    # --- clean_product_names ---
    print("\n1. clean_product_names")
    _, t_orig = timeit_function(orig.clean_product_names, "original", records_orig)
    _, t_opt  = timeit_function(opt.clean_product_names,  "optimized", records_opt)
    results["clean_product_names"] = {"original": t_orig, "optimized": t_opt,
                                       "speedup": round(t_orig / t_opt, 2)}

    # --- find_duplicate_customers (500 records for O(n²) demo) ---
    print("\n2. find_duplicate_customers (500 records)")
    small_orig = records_orig[:500]
    small_opt  = records_opt[:500]
    _, t_orig = timeit_function(orig.find_duplicate_customers, "original (500)", small_orig)
    _, t_opt  = timeit_function(opt.find_duplicate_customers,  "optimized (500)", small_opt)
    results["find_duplicate_customers_500"] = {"original": t_orig, "optimized": t_opt,
                                                "speedup": round(t_orig / t_opt, 2)}

    # --- find_duplicate_customers full dataset ---
    print("\n3. find_duplicate_customers (50,000 records)")
    _, t_opt_full = timeit_function(opt.find_duplicate_customers, "optimized (50k)", records_opt)
    results["find_duplicate_customers_50k_optimized"] = {"time": t_opt_full,
        "note": "original omitted — O(n²) on 50k would take ~hours"}

    # --- revenue computation ---
    print("\n4. Total revenue computation")
    cleaned_orig = orig.clean_product_names(records_orig)
    cleaned_opt  = opt.clean_product_names(records_opt)
    opt_with_rev = opt.attach_revenue(list(cleaned_opt))

    _, t_orig = timeit_function(orig.get_total_revenue, "original (recomputes)", cleaned_orig)
    _, t_opt  = timeit_function(opt.get_total_revenue,  "optimized (pre-cached)", opt_with_rev)
    results["get_total_revenue"] = {"original": t_orig, "optimized": t_opt,
                                     "speedup": round(t_orig / t_opt, 2)}

    # --- top_n_products_by_revenue ---
    print("\n5. top_n_products_by_revenue (2000 records)")
    small2_orig = cleaned_orig[:2000]
    small2_opt  = [r for r in opt_with_rev[:2000]]
    _, t_orig = timeit_function(orig.top_n_products_by_revenue, "original (bubble sort, 2k)", small2_orig)
    _, t_opt  = timeit_function(opt.top_n_products_by_revenue,  "optimized (heapq, 2k)", small2_opt)
    results["top_n_products_2k"] = {"original": t_orig, "optimized": t_opt,
                                     "speedup": round(t_orig / t_opt, 2)}

    # top-N full dataset
    print("\n6. top_n_products_by_revenue (50,000 records)")
    _, t_opt_full = timeit_function(opt.top_n_products_by_revenue, "optimized (heapq, 50k)", opt_with_rev)
    results["top_n_products_50k_optimized"] = {"time": t_opt_full,
        "note": "original omitted — O(n²) bubble sort on 50k would be impractical"}

    # --- search_products ---
    print("\n7. search_products")
    _, t_orig = timeit_function(orig.search_products, "original (re.compile in loop)",
                                 cleaned_orig, r"product_[a-z]{3}")
    _, t_opt  = timeit_function(opt.search_products,  "optimized (pre-compiled)",
                                 cleaned_opt, r"product [a-z]{3}")
    results["search_products"] = {"original": t_orig, "optimized": t_opt,
                                   "speedup": round(t_orig / t_opt, 2)}

    # --- compute_statistics ---
    print("\n8. compute_statistics")
    _, t_orig = timeit_function(orig.compute_statistics, "original (pure Python)", cleaned_orig)
    _, t_opt  = timeit_function(opt.compute_statistics,  "optimized (statistics module)", opt_with_rev)
    results["compute_statistics"] = {"original": t_orig, "optimized": t_opt,
                                      "speedup": round(t_orig / t_opt, 2)}

    return results


# ---------------------------------------------------------------------------
# Full pipeline benchmark
# ---------------------------------------------------------------------------

def bench_full_pipeline():
    print("\n" + "="*60)
    print(f"FULL PIPELINE BENCHMARK ({N_RECORDS:,} records, {TIMEIT_REPEATS} runs each)")
    print("="*60)

    print("\nOriginal pipeline:")
    orig_times = timeit_pipeline(orig)

    print("\nOptimized pipeline:")
    opt_times = timeit_pipeline(opt)

    orig_mean = sum(orig_times) / len(orig_times)
    opt_mean  = sum(opt_times)  / len(opt_times)
    speedup   = round(orig_mean / opt_mean, 2)

    return {
        "original_times": orig_times,
        "optimized_times": opt_times,
        "original_mean": round(orig_mean, 4),
        "optimized_mean": round(opt_mean, 4),
        "speedup": speedup,
    }


# ---------------------------------------------------------------------------
# cProfile runs
# ---------------------------------------------------------------------------

def run_cprofile():
    print("\n" + "="*60)
    print("cPROFILE RUNS")
    print("="*60)
    print("\nProfiling original pipeline...")
    profile_function(orig.run_pipeline, "original", N_RECORDS)
    print("\nProfiling optimized pipeline...")
    profile_function(opt.run_pipeline, "optimized", N_RECORDS)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("Python Performance Optimization — Profiler")
    print("=" * 60)

    run_cprofile()
    func_results = bench_individual_functions()
    pipeline_results = bench_full_pipeline()

    # Save JSON summary
    summary = {
        "n_records": N_RECORDS,
        "individual_functions": func_results,
        "full_pipeline": pipeline_results,
    }
    summary_path = os.path.join(OUTPUT_DIR, "benchmark_summary.json")
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSummary saved: {summary_path}")

    # Print summary table
    print("\n" + "="*60)
    print("SPEEDUP SUMMARY")
    print("="*60)
    print(f"  {'Function':<40} {'Speedup':>8}")
    print(f"  {'-'*40} {'-'*8}")
    for fn, data in func_results.items():
        if "speedup" in data:
            print(f"  {fn:<40} {data['speedup']:>7}×")
    print(f"  {'Full pipeline':<40} {pipeline_results['speedup']:>7}×")
    print()
    print(f"  Original  mean: {pipeline_results['original_mean']:.4f}s")
    print(f"  Optimized mean: {pipeline_results['optimized_mean']:.4f}s")
    print(f"  Overall speedup: {pipeline_results['speedup']}×")
