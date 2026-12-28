"""Checks the public documents against samples.json, or downloads them again.

    python samples/sources.py              # check the copies in this folder
    python samples/sources.py --download   # fetch from the official sites

They are works of the US government. The clinic documents are made up (see build_clinic.py).
"""

import argparse
import hashlib
import json
from pathlib import Path

import httpx

HERE = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    download = parser.parse_args().download
    for item in json.loads((HERE / "samples.json").read_text()):
        if "source" not in item:
            continue
        path = HERE / item["file"]
        if download:
            response = httpx.get(item["source"], follow_redirects=True, timeout=60)
            response.raise_for_status()
            content = response.content
        else:
            content = path.read_bytes()
        same = hashlib.sha256(content).hexdigest() == item["sha256"]
        # A changed file is never saved. The test questions point to exact pages of this version.
        if same and download:
            path.write_bytes(content)
        print(f"{'same   ' if same else 'CHANGED'} {item['title']}  {item['source']}")


if __name__ == "__main__":
    main()
