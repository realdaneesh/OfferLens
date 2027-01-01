"""Provision official, pinned model assets at build time. Serving is offline."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
REPOSITORY = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
ASSETS = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "1_Pooling/config.json": "4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23",
    "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
}


def digest(path: Path) -> str:
    with path.open("rb") as asset:
        return hashlib.file_digest(asset, "sha256").hexdigest()


def download(destination: Path) -> None:
    manifest = {}
    for name, expected in ASSETS.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or digest(target) != expected:
            url = f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{name}?download=true"
            partial = target.with_suffix(target.suffix + ".partial")
            try:
                with urlopen(url, timeout=60) as response, partial.open("wb") as output:
                    while chunk := response.read(1024 * 1024):
                        output.write(chunk)
                if digest(partial) != expected:
                    raise ValueError(f"Checksum mismatch for official model asset: {name}")
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)
        manifest[name] = {"bytes": target.stat().st_size, "sha256": expected}

    (destination / "manifest.json").write_text(
        json.dumps({"repository": REPOSITORY, "revision": REVISION, "files": manifest}, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "assets" / "minilm")
    download(parser.parse_args().output)
