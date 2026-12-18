"""Do what `ollama pull NAME:TAG` does, for networks where Ollama's own download fails.

Some VPNs answer DNS with private "fake" addresses, and Ollama then refuses to follow the
download redirect ("redirect target not allowed ... non-public"). This script downloads the
same manifest and files from registry.ollama.ai with Python, checks every file's sha256
against the manifest, and saves them where Ollama keeps its models.

Usage:  python tools/fetch_model.py qwen3.5:4b
Then restart Ollama and check with `ollama list`.
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

MODELS = Path.home() / ".ollama" / "models"
HEADERS = {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}


def get(url: str):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60)


def fetch(name: str, tag: str) -> None:
    registry = f"https://registry.ollama.ai/v2/library/{name}"
    manifest_bytes = get(f"{registry}/manifests/{tag}").read()
    manifest = json.loads(manifest_bytes)
    for layer in [manifest["config"], *manifest["layers"]]:
        digest, size = layer["digest"], layer["size"]
        target = MODELS / "blobs" / digest.replace(":", "-")
        if target.exists() and target.stat().st_size == size:
            print(f"have   {digest[:19]}  {size / 1e6:8.1f} MB", flush=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        sha, done = hashlib.sha256(), 0
        with get(f"{registry}/blobs/{digest}") as response, open(partial, "wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if done % (200 << 20) < (1 << 20):
                    print(f"       {done / 1e6:8.0f} / {size / 1e6:.0f} MB", flush=True)
        if "sha256:" + sha.hexdigest() != digest:
            partial.unlink()
            sys.exit(f"hash mismatch for {digest}: download discarded")
        partial.replace(target)
        print(f"ok     {digest[:19]}  {size / 1e6:8.1f} MB  sha256 verified", flush=True)
    path = MODELS / "manifests" / "registry.ollama.ai" / "library" / name / tag
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(manifest_bytes)
    print("manifest saved:", path)


if __name__ == "__main__":
    if len(sys.argv) != 2 or ":" not in sys.argv[1]:
        sys.exit("usage: python tools/fetch_model.py NAME:TAG   (for example qwen3.5:4b)")
    fetch(*sys.argv[1].split(":", 1))
