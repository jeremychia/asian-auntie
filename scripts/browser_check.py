"""Open every page in a headless browser and report script errors and leftover inline scripts.

Usage:
  uv run --with playwright python scripts/browser_check.py [--strict-csp] [--shots DIR] [--only PATH ...]

--strict-csp serves every page with 'unsafe-inline' removed from script-src, to preview
the policy once all inline scripts are gone. The run exits 1 when any page logs an error.
"""

import argparse
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("BROWSER_CHECK_PORT", "5057"))
BASE = f"http://127.0.0.1:{PORT}"
USERNAME, PASSWORD = "browsercheck", "browsercheck-password"
# a headless browser has no camera, so the camera script always logs this
HEADLESS_ONLY_ERRORS = ("[camera] getCameras() failed",)


def _env(database: str) -> dict:
    return {
        **os.environ,
        "FLASK_ENV": "development",
        "FLASK_SECRET_KEY": "browser-check-secret-key",
        "JWT_SECRET_KEY": "browser-check-jwt-secret-key-32-bytes",
        "DATABASE_URL": f"sqlite:///{database}",
        "FLASK_RUN_MAIN": "false",
        "GROQ_API_KEY": "",
        "OPENAI_API_KEY": "",
    }


SEED = """
from datetime import date, timedelta
from PIL import Image
import io
from app import create_app
from app.extensions import bcrypt, db
from app.models import Item, ItemPhoto, User
from app.storage import save_photo_file

app = create_app()
with app.app_context():
    user = User(username="{username}", onboarding_done=True,
                password_hash=bcrypt.generate_password_hash("{password}").decode())
    db.session.add(user)
    db.session.flush()
    today = date.today()
    items = [
        Item(user_id=user.id, name="Fish sauce", standard_name="Fish sauce", item_type="condiment",
             expiry_date=today + timedelta(days=120), location="pantry", barcode="8850000000001"),
        Item(user_id=user.id, name="Tofu", standard_name="Firm tofu", item_type="tofu",
             expiry_date=today + timedelta(days=2), location="fridge"),
        Item(user_id=user.id, name="Old coconut milk", standard_name="Coconut milk", item_type="other",
             expiry_date=today - timedelta(days=3), location="cupboard"),
    ]
    db.session.add_all(items)
    db.session.flush()
    buffer = io.BytesIO()
    Image.new("RGB", (40, 40), (200, 80, 40)).save(buffer, format="JPEG")
    path = save_photo_file(buffer.getvalue(), f"users/{{user.id}}/browsercheck.jpg")
    db.session.add(ItemPhoto(item_id=items[0].id, photo_path=path, photo_type="appearance"))
    db.session.commit()
    print(items[0].id, items[0].photos[0].id if items[0].photos else 0)
"""


def _seed(env: dict) -> int:
    subprocess.run(
        ["uv", "run", "-q", "flask", "--app", "wsgi", "db", "upgrade"],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
    )
    out = subprocess.run(
        [
            "uv",
            "run",
            "-q",
            "python",
            "-c",
            SEED.format(username=USERNAME, password=PASSWORD),
        ],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    return int(out[-2])


def _wait_for_server():
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{BASE}/login", timeout=1)
            return
        except Exception:
            time.sleep(0.5)
    sys.exit("server did not start")


def _pages(item_id: int) -> list[tuple[str, bool]]:
    """(path, needs login)."""
    return [
        ("/", False),
        ("/login", False),
        ("/register", False),
        ("/dashboard", True),
        ("/items/add", True),
        ("/items/add?skip=1", True),
        (f"/items/{item_id}", True),
        (f"/items/{item_id}/edit", True),
        (f"/items/{item_id}/photos", True),
        ("/items/group/8850000000001", True),
        ("/audit", True),
        ("/audit?mode=batch", True),
        ("/audit?zone=pantry", True),
        ("/recipes", True),
        ("/recipes/char-kway-teow", True),
        ("/settings", True),
        ("/settings/delete-account", True),
        ("/onboarding", True),
    ]


COUNT_INLINE = """() => {
  const executable = [...document.querySelectorAll('script:not([src])')].filter(
    s => !['application/json', 'application/ld+json'].includes(s.type));
  const handlers = [...document.querySelectorAll('*')].reduce(
    (n, el) => n + [...el.attributes].filter(a => a.name.startsWith('on')).length, 0);
  return {scripts: executable.length, handlers};
}"""


def _strict(route):
    response = route.fetch(max_redirects=0)
    headers = dict(response.headers)
    policy = headers.get("content-security-policy", "")
    headers["content-security-policy"] = re.sub(
        r"(script-src[^;]*?)\s*'unsafe-inline'", r"\1", policy
    )
    route.fulfill(response=response, headers=headers)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict-csp", action="store_true")
    parser.add_argument("--shots", type=pathlib.Path)
    parser.add_argument("--only", nargs="*", default=None)
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright

    workdir = pathlib.Path(tempfile.mkdtemp(prefix="browser-check-"))
    env = _env(str(workdir / "check.db"))
    item_id = _seed(env)
    server = subprocess.Popen(
        ["uv", "run", "-q", "flask", "--app", "wsgi", "run", "--port", str(PORT)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    failures = 0
    try:
        _wait_for_server()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 390, "height": 844})
            if args.strict_csp:
                page.route("**/*", _strict)
            errors: list[str] = []
            page.on(
                "console",
                lambda m: m.type == "error"
                and not m.text.startswith(HEADLESS_ONLY_ERRORS)
                and errors.append(m.text),
            )
            page.on("pageerror", lambda e: errors.append(f"uncaught: {e}"))

            logged_in = False
            for path, needs_login in _pages(item_id):
                if args.only is not None and path not in args.only:
                    continue
                if needs_login and not logged_in:
                    page.goto(f"{BASE}/login")
                    page.fill("input[name=username]", USERNAME)
                    page.fill("input[name=password]", PASSWORD)
                    page.click("button[type=submit], input[type=submit]")
                    page.wait_for_load_state("networkidle")
                    logged_in = True
                errors.clear()
                response = page.goto(f"{BASE}{path}")
                page.wait_for_load_state("networkidle")
                inline = page.evaluate(COUNT_INLINE)
                status = response.status if response else 0
                ok = status < 400 and not errors
                failures += not ok
                print(
                    f"{'ok  ' if ok else 'FAIL'} {status} {path:32} "
                    f"inline scripts={inline['scripts']} handlers={inline['handlers']}"
                )
                for error in errors:
                    print(f"       {error[:200]}")
                if args.shots:
                    args.shots.mkdir(parents=True, exist_ok=True)
                    name = (
                        re.sub(r"[^a-z0-9]+", "_", path.lower()).strip("_") or "landing"
                    )
                    page.screenshot(
                        path=str(args.shots / f"{name}.png"), full_page=True
                    )
            browser.close()
    finally:
        server.terminate()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
