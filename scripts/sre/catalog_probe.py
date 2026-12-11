#!/usr/bin/env python3
"""Validate a product-service response for a release gate."""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

def check(url, timeout):
    start = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = json.load(response)
            if response.status != 200 or not isinstance(data, list):
                raise ValueError("expected HTTP 200 and a JSON array")
            return True, (time.monotonic() - start) * 1000, f"HTTP 200, {len(data)} products"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        return False, (time.monotonic() - start) * 1000, str(error)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--interval", type=float, default=2)
    parser.add_argument("--timeout", type=float, default=5)
    args = parser.parse_args()
    if args.count < 1 or args.interval < 0 or args.timeout <= 0:
        parser.error("count must be positive, interval non-negative, and timeout positive")
    failures = 0
    for number in range(1, args.count + 1):
        passed, elapsed, detail = check(args.url, args.timeout)
        failures += not passed
        print(f"{number:02d} {'PASS' if passed else 'FAIL'} {elapsed:.1f} ms - {detail}", flush=True)
        if number < args.count:
            time.sleep(args.interval)
    print(f"Successful checks: {args.count - failures}")
    print(f"Failed checks: {failures}")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
