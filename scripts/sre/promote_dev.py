#!/usr/bin/env python3
"""Promote a product image to the dev GitOps branch and verify it."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

REPO = "https://github.com/swathikumar-bolem/ecommerce-gitops.git"
VALUES = Path("charts/ecommerce-workload/values/dev/product-service.yaml")
IMAGE_PATTERN = re.compile(r"(?m)^(  reference: )([^\s]+)(\s*)$")
KUBECTL = "/usr/local/bin/kubectl-sre-1.34"
APP = "ecommerce-dev-product-service"

def run(*args, cwd=None):
    result = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed ({result.returncode}): {result.stdout.strip()}")
    return result.stdout.strip()

def current_image(path):
    matches = list(IMAGE_PATTERN.finditer(path.read_text()))
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one image reference in dev values")
    return matches[0].group(2)

def set_image(path, image):
    text = path.read_text()
    updated, count = IMAGE_PATTERN.subn(lambda match: match.group(1) + image + match.group(3), text)
    if count != 1:
        raise RuntimeError("Cannot safely update dev image")
    path.write_text(updated)

def live_state():
    app = json.loads(run(KUBECTL, "-n", "argocd", "get", "application", APP, "-o", "json"))
    dep = json.loads(run(KUBECTL, "-n", "ecommerce", "get", "deployment", "product-service", "-o", "json"))
    container = next(item for item in dep["spec"]["template"]["spec"]["containers"] if item["name"] == "product-service")
    status = app.get("status", {})
    return status.get("sync", {}).get("revision"), status.get("sync", {}).get("status"), status.get("health", {}).get("status"), container["image"]

def wait_for_release(revision, image, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        observed_revision, sync, health, actual_image = live_state()
        if (observed_revision, sync, health, actual_image) == (revision, "Synced", "Healthy", image):
            run(KUBECTL, "-n", "ecommerce", "rollout", "status", "deployment/product-service", "--timeout=60s")
            if live_state() == (revision, "Synced", "Healthy", image):
                return
        time.sleep(10)
    raise RuntimeError("Timed out waiting for the exact GitOps revision, healthy deployment, and image")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--failure-test", action="store_true")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    if not re.fullmatch(r"kumarbolem/product-service@sha256:[0-9a-f]{64}", args.image):
        raise RuntimeError("Candidate must be the product-service image digest")
    if args.timeout < 60:
        raise RuntimeError("Timeout must be at least 60 seconds")
    working = Path(os.environ["PROMOTION_WORKDIR"])
    checkout = working / "gitops"
    run("git", "clone", "--branch", "main", "--single-branch", REPO, str(checkout))
    run("git", "config", "user.name", "Jenkins SRE Lab", cwd=checkout)
    run("git", "config", "user.email", "jenkins-sre-lab@users.noreply.github.com", cwd=checkout)
    old_image = current_image(checkout / VALUES)
    if old_image == args.image:
        raise RuntimeError("Candidate is already in dev; choose a different digest for the drill")
    old_revision = run("git", "rev-parse", "HEAD", cwd=checkout)
    revision, sync, health, image = live_state()
    if (revision, sync, health, image) != (old_revision, "Synced", "Healthy", old_image):
        raise RuntimeError("Dev must be synced and healthy at the current GitOps revision and image")
    set_image(checkout / VALUES, args.image)
    run("git", "add", str(VALUES), cwd=checkout)
    run("git", "commit", "-m", "Promote product image to dev", cwd=checkout)
    promotion = run("git", "rev-parse", "HEAD", cwd=checkout)
    print(f"Previous image: {old_image}\nCandidate image: {args.image}\nPromotion commit: {promotion}", flush=True)
    # A normal push rejects a concurrent update. No force push is used.
    try:
        run("git", "push", "origin", "HEAD:refs/heads/main", cwd=checkout)
    except RuntimeError as error:
        print(f"Promotion push failed or its result is unknown: {error}", file=sys.stderr)
        print(f"Check origin/main for promotion commit {promotion} before retrying.", file=sys.stderr)
        return 1

    probe = str(Path(__file__).resolve().parent / "catalog_probe.py")
    try:
        wait_for_release(promotion, args.image, args.timeout)
        probe_url = args.url.rstrip("/") + ("/sre-invalid-route" if args.failure_test else "/products")
        print(run("python3", probe, probe_url, "--count", "5", "--interval", "2"))
        if live_state() != (promotion, "Synced", "Healthy", args.image):
            raise RuntimeError("Deployment changed during verification")
        print("PASS: candidate revision, image and product journey verified.")
        return 0
    except Exception as error:
        print(f"Candidate verification failed: {error}", file=sys.stderr)
        try:
            run("git", "fetch", "origin", "main", cwd=checkout)
            remote_head = run("git", "rev-parse", "FETCH_HEAD", cwd=checkout)
            if remote_head != promotion:
                raise RuntimeError("GitOps main advanced; refusing automatic rollback. Investigate the newer commit.")
            if current_image(checkout / VALUES) != args.image:
                raise RuntimeError("Local candidate changed; refusing automatic rollback")
            run("git", "revert", "--no-edit", promotion, cwd=checkout)
            rollback = run("git", "rev-parse", "HEAD", cwd=checkout)
            run("git", "push", "origin", "HEAD:refs/heads/main", cwd=checkout)
            print(f"Rollback commit: {rollback}", flush=True)
            wait_for_release(rollback, old_image, args.timeout)
            print(run("python3", probe, args.url.rstrip("/") + "/products", "--count", "5", "--interval", "2"))
            print("Recovery verified. Build remains failed because the candidate failed.", file=sys.stderr)
        except Exception as recovery_error:
            print(f"ROLLBACK OR RECOVERY NOT VERIFIED: {recovery_error}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
