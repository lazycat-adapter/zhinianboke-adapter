"""Install the locked linux/amd64 CPython 3.12 wheel set, with no source builds."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

LOCK = Path(__file__).resolve().parent.parent / "patches/python-amd64.lock"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def get_wheel(line):
    name, separator, url, hash_flag = line.split()
    if separator != "@" or not url.startswith("https://files.pythonhosted.org/packages/"):
        raise ValueError(f"Invalid wheel source for {name}")
    expected = hash_flag.removeprefix("--hash=sha256:")
    filename = Path(urlparse(url).path).name
    if not filename.endswith(".whl") or len(expected) != 64:
        raise ValueError(f"Invalid wheel or checksum for {name}")
    wheel = cache / filename
    if wheel.is_file() and digest(wheel) == expected:
        return wheel
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as stage:
        partial = Path(stage.name)
    try:
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--retry", "3", "--connect-timeout", "15", "--max-time", "600",
                        "--output", str(partial), url], check=True)
        if digest(partial) != expected:
            raise ValueError(f"Checksum mismatch for {filename}")
        os.replace(partial, wheel)
    finally:
        partial.unlink(missing_ok=True)
    return wheel


if __name__ == "__main__":
    if (sys.version_info[:2], sys.platform, platform.machine()) != ((3, 12), "linux", "x86_64"):
        sys.exit("Build the wheel payload on Linux x86_64 with CPython 3.12.")
    cache = Path(os.environ.get("ZHINIAN_WHEEL_CACHE", Path.home() / ".cache/zhinianboke/wheels"))
    cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        wheels = list(pool.map(get_wheel, LOCK.read_text().splitlines()))
    # Select wheels by distribution and checksum to avoid embedding build-host paths
    # in direct_url.json. The installed tree is imported via PYTHONPATH.
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory)
        specs = []
        for wheel, line in zip(wheels, LOCK.read_text().splitlines(), strict=True):
            (source / wheel.name).symlink_to(wheel.resolve())
            name, version, _ = wheel.name.split("-", 2)
            specs.append(f"{name}=={version} {line.split()[-1]}")
        requirements = source / "requirements.txt"
        requirements.write_text("\n".join(specs) + "\n")
        subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", "install",
                        "--no-index", "--no-deps", "--no-compile", "--only-binary=:all:",
                        "--require-hashes", "--find-links", str(source), "--target", sys.argv[1],
                        "--requirement", str(requirements)], check=True)
    shutil.rmtree(Path(sys.argv[1]) / "bin", ignore_errors=True)
