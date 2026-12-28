"""Checks a running copy from the outside, the way a visitor uses it. Needs only Python.

python smoke.py https://YOUR-API.onrender.com --site https://YOUR-SITE.onrender.com
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any

QUESTION = "How often should a backup generator be tested?"


def call(
    url: str, method: str = "GET", body: object = None, headers: dict[str, str] | None = None
) -> tuple[int, Any, Any]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, headers or {}, method=method)  # noqa: S310
    if data:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=90) as reply:  # noqa: S310
            status, raw, got = reply.status, reply.read(), reply.headers
    except urllib.error.HTTPError as error:
        status, raw, got = error.code, error.read(), error.headers
    try:
        return status, json.loads(raw), got
    except ValueError:
        return status, None, got


def wait(api: str, seconds: int = 180) -> bool:
    """A free server can be asleep, so this keeps trying."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            if call(f"{api}/api/health")[1] == {"status": "ok"}:
                return True
        except OSError:
            pass
        time.sleep(3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("api")
    parser.add_argument("--site", help="address of the front end, when it is hosted on its own")
    args = parser.parse_args()
    api, failed = args.api.rstrip("/"), 0

    def check(name: str, passed: bool, detail: object = "") -> None:
        nonlocal failed
        failed += not passed
        print("ok  " if passed else "FAIL", name, "" if passed else detail)

    def visitor(role: str) -> dict[str, str]:
        status, body, _ = call(f"{api}/api/guest", "POST", {"role": role})
        check(f"visitor can enter as {role}", status == 200, (status, body))
        return {"Authorization": f"Bearer {body['access_token']}"} if status == 200 else {}

    if not wait(api):
        check("server answers", False)
        return 1
    check("server answers", True)
    staff, manager = visitor("staff"), visitor("manager")

    seen: dict[str, list[str]] = {}
    for name, headers, expected in (("staff", staff, 9), ("manager", manager, 10)):
        _, documents, _ = call(f"{api}/api/documents", headers=headers)
        ready = [d["id"] for d in documents if d["status"] == "ready"] if headers else []
        seen[name] = ready
        check(f"{name} sees {expected} documents", len(ready) == expected, len(ready))
    status, _, _ = call(f"{api}/api/documents")
    check("strangers see nothing", status == 401, status)
    for hidden in set(seen["manager"]) - set(seen["staff"]):
        status, _, _ = call(f"{api}/api/documents/{hidden}/pages/1", headers=staff)
        check("staff can't open the managers' document", status == 404, status)

    status, reply, _ = call(f"{api}/api/ask", "POST", {"question": QUESTION}, staff)
    pages = [(c["title"], c["page"]) for c in reply["claims"]] if status == 200 else []
    check("a question is answered with a page", bool(pages), (status, reply))
    if seen["manager"]:
        target = f"{api}/api/documents/{seen['manager'][0]}"
        status, _, _ = call(target, "DELETE", headers=manager)
        check("visitors can't delete a document", status == 403, status)
    for headers in (staff, manager):
        status, _, _ = call(f"{api}/api/me", "DELETE", headers=headers)
        check("a visitor can delete themselves", status == 204, status)

    if args.site:
        site = args.site.rstrip("/")
        for origin, wanted in ((site, site), ("https://stranger.example", None)):
            preflight = {"Origin": origin, "Access-Control-Request-Method": "POST"}
            _, _, got = call(f"{api}/api/ask", "OPTIONS", headers=preflight)
            allowed = got.get("Access-Control-Allow-Origin")
            check(f"browser rule for {origin}", allowed == wanted, allowed)
        for path in ("/", "/how-it-works"):
            status, _, _ = call(site + path)
            check(f"page {path} opens", status == 200, status)
    print("All good." if not failed else f"{failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
