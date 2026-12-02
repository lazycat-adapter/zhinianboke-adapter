"""Refresh the official LazyCat amd64 image lock after image-sources.json changes."""
import concurrent.futures
import getpass
import json
import os
from pathlib import Path
import time

import requests

ROOT = Path(__file__).resolve().parents[1]
API = "https://appstore.api.lazycat.cloud/sdk/v3/developer/app/docker/image/push/v3"


def copy_image(item, token):
    name, source = item
    if "@sha256:" not in source:
        raise ValueError(f"Unpinned image: {name}")
    headers = {"X-API-Token": token}
    query = {"image": source, "platform": "amd64"}

    def request(action):
        response = requests.get(f"{API}/{action}", params=query, headers=headers, timeout=60)
        response.raise_for_status()
        body = response.json()
        if body.get("errorCode") != 0:
            raise RuntimeError(f"{name}: {body.get('msg', 'copy service error')}")
        return body["data"]

    # Already copied refs can be reused, including after an interrupted refresh.
    progress = request("progress")
    if not progress.get("source_image") or progress.get("errmsg") or progress.get("error"):
        queued = request("copy")
        if isinstance(queued, dict) and (queued.get("error") or queued.get("errmsg")):
            refreshed = request("progress")
            if refreshed.get("errmsg") or refreshed.get("error"):
                raise RuntimeError(f"{name}: {queued.get('errmsg') or queued.get('error')}")
        progress = {}
    last = None
    started = time.monotonic()
    deadline = started + 3600
    while time.monotonic() < deadline:
        try:
            if not progress.get("finished"):
                progress = request("progress")
        except (requests.Timeout, requests.ConnectionError):
            time.sleep(8)
            continue
        error = progress.get("errmsg") or progress.get("error")
        if error == "record not found" and time.monotonic() - started < 180:
            time.sleep(6)
            continue
        if error:
            raise RuntimeError(f"{name}: {error}")
        if progress.get("finished"):
            ref = progress["lzc_image"]
            if not ref.startswith("registry.lazycat.cloud/"):
                raise ValueError(f"{name}: invalid official registry result")
            print(name, ref, flush=True)
            return name, {"source": source, "image": ref}
        layers = progress.get("layers") or []
        status = ", ".join(str(layer.get("progress", 0)) + "%" for layer in layers) or "waiting"
        if status != last:
            print(name, status, flush=True)
            last = status
        time.sleep(6)
    raise TimeoutError(name)


if __name__ == "__main__":
    token = os.environ.get("LZC_API_TOKEN") or getpass.getpass("LazyCat developer token: ")
    sources = json.loads((ROOT / "image-sources.json").read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        images = dict(pool.map(lambda item: copy_image(item, token), sources.items()))
    lock = ROOT / "images.lock.json"
    tmp = lock.with_suffix(".tmp")
    tmp.write_text(json.dumps(images, indent=2, sort_keys=True) + "\n")
    tmp.replace(lock)
