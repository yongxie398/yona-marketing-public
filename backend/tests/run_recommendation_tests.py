"""
Test Runner for Recommendation Engine

This script runs all recommendation engine tests and generates a summary report.

Usage:
    python tests/run_recommendation_tests.py

For real store testing:
    Set environment variables and run:
    TEST_STORE_DOMAIN=your-store.myshopify.com \
    TEST_STORE_ACCESS_TOKEN=your_token \
    TEST_PRODUCT_ID=12345 \
    python tests/run_recommendation_tests.py --real-store
"""

import subprocess
import sys
import argparse
from pathlib import Path


def run_tests(test_path=None, verbose=True, real_store=False):
    """Run pytest with the specified options"""
    cmd = ["python", "-m", "pytest"]
    
    if verbose:
        cmd.append("-v")
    
    cmd.extend(["--tb=short"])
    
    if test_path:
        cmd.append(test_path)
    else:
        # Run all recommendation tests
        cmd.extend([
            "tests/test_recommendation_service.py",
            "tests/test_template_service_recommendations.py",
            "tests/test_recommendation_edge_cases.py",
        ])
        
        if real_store:
            cmd.append("tests/test_recommendation_with_real_store.py")
    
    print(f"Running: {' '.join(cmd)}\n")
    print("=" * 80)
    
    result = subprocess.run(cmd, cwd=Path(__file__).parent.parent)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description="Run Recommendation Engine Tests")
    parser.add_argument(
        "--real-store",
        action="store_true",
        help="Include tests against real Shopify store (requires env vars)"
    )
    parser.add_argument(
        "--test-file",
        type=str,
        help="Run specific test file (e.g., tests/test_recommendation_service.py)"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Run with less output"
    )
    
    args = parser.parse_args()
    
    print("\n" + "=" * 80)
    print("RECOMMENDATION ENGINE TEST SUITE")
    print("=" * 80 + "\n")
    
    if args.real_store:
        print("⚠️  Including real store tests - make sure environment variables are set!")
        print("   Required: TEST_STORE_DOMAIN, TEST_STORE_ACCESS_TOKEN, TEST_PRODUCT_ID")
        print()
    
    exit_code = run_tests(
        test_path=args.test_file,
        verbose=not args.quiet,
        real_store=args.real_store
    )
    
    print("\n" + "=" * 80)
    if exit_code == 0:
        print("✅ All tests passed!")
    else:
        print(f"❌ Tests failed with exit code {exit_code}")
    print("=" * 80 + "\n")
    
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
