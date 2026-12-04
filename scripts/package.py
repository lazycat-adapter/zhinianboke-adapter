"""Build a versioned LPK from an exact upstream checkout and verified image lock."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "peter.lazycat.app.zhinianboke"
IMAGE_KEYS = {"mysql": "mysql", "redis": "redis", "frontend": "nginx",
              "backend-web": "python", "scheduler": "python", "websocket": "python"}
CONTENT = ROOT / "content"


def read_yaml(path):
    return yaml.safe_load(path.read_text())


def dump(path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))


def render_manifest():
    manifest = read_yaml(ROOT / "lzc-manifest.yml")
    images = json.loads((ROOT / "images.lock.json").read_text())
    sources = json.loads((ROOT / "image-sources.json").read_text())
    if set(sources) != set(images) or set(manifest["services"]) != set(IMAGE_KEYS):
        raise ValueError("Manifest services and image lock disagree")
    for name, key in IMAGE_KEYS.items():
        entry = images[key]
        if entry["source"] != sources[key] or not entry["image"].startswith("registry.lazycat.cloud/"):
            raise ValueError(f"{name}: refresh the official image lock first")
        if manifest["services"][name]["image"] != entry["image"]:
            raise ValueError(f"{name}: update lzc-manifest.yml to match the official image lock")
    app = manifest["application"]
    for rule in app["injects"]:
        if rule.get("auth_required") is not True:
            raise ValueError(f"{rule['id']}: user authentication must be required")
        for action in rule["do"]:
            prefix = "file:///lzcapp/pkg/content/"
            src = action["src"]
            if not src.startswith(prefix) or not (CONTENT / src[len(prefix):]).is_file():
                raise ValueError(f"Missing inject asset {src}")
    return manifest


def run():
    lock = json.loads((ROOT / "upstream.lock.json").read_text())
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkout", type=Path, help="Clean checkout of the specified upstream commit")
    cli.add_argument("--revision", default=lock["revision"])
    cli.add_argument("--version", default=lock["version"])
    args = cli.parse_args()
    source = args.checkout.resolve()
    if not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        cli.error("Provide a full, lowercase upstream Git commit SHA")
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", args.version):
        cli.error("Provide a three-part package version")
    def git(*cmd):
        return subprocess.check_output(["git", "-C", source, *cmd], text=True).strip()
    if git("rev-parse", "HEAD") != args.revision or git("status", "--porcelain", "--untracked-files=all"):
        cli.error("Upstream must be a clean checkout at the requested revision")
    subprocess.run([str(ROOT/"scripts/prepare-source.sh"), str(source), str(CONTENT/"runtime")], cwd=ROOT, check=True)
    assemble(args.version, args.revision)


def assemble(version, revision):
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    work = ROOT / ".build"
    work.mkdir(exist_ok=True)
    package = read_yaml(ROOT / "package.yml")
    assert package["package"] == PACKAGE
    package["version"] = version
    manifest = render_manifest()
    dump(work / "manifest.yml", manifest)
    provenance = {"source": revision, "package": PACKAGE, "version": version}
    (CONTENT / "source.json").write_text(json.dumps(provenance, indent=2) + "\n")
    if os.path.lexists(CONTENT / "runtime/python"):
        raise ValueError("Installed Python dependencies belong in the runtime image")
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp)
        dump(stage / "manifest.yml", manifest)
        dump(stage / "package.yml", package)
        # The CLI archives a symlinked content directory as one link. Stage real entries.
        shutil.copytree(CONTENT, stage / "content", symlinks=True, copy_function=os.link)
        (stage / "icon.png").symlink_to(ROOT / "icon.png")
        dump(stage / "lzc-build.yml", {"manifest": "./manifest.yml", "contentdir": "./content", "icon": "./icon.png"})
        subprocess.run(["lzc-cli", "project", "lint", str(stage)], check=True)
        built = stage / f"{PACKAGE}-v{version}.lpk"
        subprocess.run(["lzc-cli", "project", "build", str(stage), "-o", str(built)], check=True)
        if built.stat().st_size > 200_000_000:
            raise ValueError(f"LPK exceeds the 200 MB limit: {built.stat().st_size} bytes")
        with tarfile.open(built) as outer:
            names = {m.name.removeprefix("./"): m for m in outer}
            meta = yaml.safe_load(outer.extractfile(names["package.yml"]))
            assert (meta["package"], meta["version"]) == (PACKAGE, version)
            for language in ("zh", "en"):
                name = meta.get("locales", {}).get(language, {}).get("name")
                if not isinstance(name, str) or not name.strip():
                    raise ValueError(f"Missing package locales.{language}.name in built LPK")
            actual = yaml.safe_load(outer.extractfile(names["manifest.yml"]))
            assert actual["application"]["injects"] == manifest["application"]["injects"]
            assert actual["services"].keys() == IMAGE_KEYS.keys()
            assert all(s["image"].startswith("registry.lazycat.cloud/") for s in actual["services"].values())
            inner = names["content.tar"]
            with tarfile.open(fileobj=outer.extractfile(inner), mode="r|") as archive:
                provenance_present = False
                bundled = set()
                for member in archive:
                    path = member.name.removeprefix("./")
                    bundled.add(path)
                    if path == "source.json":
                        provenance_present = json.load(archive.extractfile(member)) == provenance
                assert provenance_present
                for required in ["runtime/backend-web/main.py", "runtime/websocket/main.py", "runtime/scheduler/main.py", "runtime/frontend-dist/index.html"]:
                    if required not in bundled:
                        raise ValueError(f"Missing application file {required}")
        target = dist / built.name
        os.replace(built, target)
        with target.open("rb") as f:
            print(f"{target}  sha256={hashlib.file_digest(f,'sha256').hexdigest()}", flush=True)


if __name__ == "__main__":
    run()
