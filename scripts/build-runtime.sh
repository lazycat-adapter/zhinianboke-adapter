#!/usr/bin/env bash
# Build only when the base image or the locked Python wheels change.
set -euo pipefail
: "${1:?usage: build-runtime.sh IMAGE_TAG}"
root=$(cd "$(dirname "$0")/.." && pwd)
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
python3 "$root/scripts/prepare-source-wheels.py" "$stage/python"
docker build --platform linux/amd64 -f "$root/image/Dockerfile" -t "$1" "$stage"
# Test the final image in isolation, using the same import path as the services.
docker run --rm --network none -i "$1" python3 - <<'PY'
from importlib.util import find_spec
from pathlib import Path
import asyncmy, cv2, numpy, uvloop
from playwright.sync_api import sync_playwright

for module in (asyncmy, cv2, numpy, uvloop):
    assert Path(module.__file__).is_relative_to("/opt/zhinianboke/python")
for excluded in ("patchright", "DrissionPage", "pyautogui"):
    assert find_spec(excluded) is None, excluded
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    try:
        page = browser.new_page()
        page.set_content("<title>Runtime OK</title>")
        assert page.title() == "Runtime OK"
    finally:
        browser.close()
PY
