"""Playwright full-stack browser E2E verification for StrangerSpace Stage 4."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="ss_pw_"))
    db_file = tmp_dir / "pw_e2e.db"
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    python_exe = str(ROOT / ".venv" / "Scripts" / "python.exe")

    env = os.environ.copy()
    env["FLASK_ENV"] = "development"
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["BACKGROUND_AI_ASYNC"] = "false"
    env["AUTO_SEED_ON_EMPTY"] = "false"

    # Initialize schema & create test superadmin via Flask CLI
    subprocess.run([python_exe, "-m", "flask", "--app", "app", "init-db"], cwd=ROOT, env=env, check=True)
    subprocess.run(
        [python_exe, "-m", "flask", "--app", "app", "create-admin", "--username", "pw_admin", "--password", "PwAdminPass123!", "--role", "superadmin"],
        cwd=ROOT,
        env=env,
        check=True,
    )

    server_log = open(tmp_dir / "flask.log", "w", encoding="utf-8")
    server = subprocess.Popen(
        [python_exe, "-m", "flask", "--app", "app", "run", "--no-reload", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=server_log,
        stderr=subprocess.STDOUT,
    )

    try:
        server_ready = False
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{base_url}/api/messages/stats", timeout=1) as r:
                    if r.status == 200:
                        server_ready = True
                        break
            except Exception:
                time.sleep(0.25)
        assert server_ready, f"Flask server failed to start:\n{(tmp_dir / 'flask.log').read_text(encoding='utf-8', errors='ignore')}"

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            errors: list[str] = []

            # Context 1: Visitor A
            ctx_a = browser.new_context(viewport={"width": 1280, "height": 800})
            page_a = ctx_a.new_page()
            page_a.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))

            # Check all public pages render without horizontal overflow
            for route in ("/", "/receive.html", "/send.html", "/bottle.html", "/universe.html", "/about.html", "/privacy.html", "/guidelines.html"):
                page_a.goto(f"{base_url}{route}", wait_until="domcontentloaded")
                page_a.wait_for_timeout(150)
                overflow = page_a.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                assert not overflow, f"Desktop horizontal overflow on {route}"

            # Mobile viewport responsiveness check
            page_a.set_viewport_size({"width": 390, "height": 844})
            for route in ("/", "/receive.html", "/send.html", "/bottle.html", "/universe.html", "/privacy.html"):
                page_a.goto(f"{base_url}{route}", wait_until="domcontentloaded")
                page_a.wait_for_timeout(150)
                overflow = page_a.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                assert not overflow, f"Mobile horizontal overflow on {route}"
            page_a.set_viewport_size({"width": 1280, "height": 800})

            # Visitor A submits message on /send.html
            page_a.goto(f"{base_url}/send.html", wait_until="domcontentloaded")
            page_a.fill("#message-input", "Always remember to breathe calmly and rest tonight.")
            page_a.click('[data-mood="Life Advice"]')
            page_a.click("#release-btn")
            page_a.wait_for_selector("#send-confirmation.is-visible", timeout=6000)
            retrieval_code = page_a.inner_text("#retrieval-code-value").strip()
            assert retrieval_code.startswith("SS-")
            print("PASS Playwright send.html submission + retrieval code:", retrieval_code)

            # Context 2: Admin logs into /admin/login and approves message
            ctx_admin = browser.new_context(viewport={"width": 1280, "height": 800})
            page_admin = ctx_admin.new_page()
            page_admin.on("pageerror", lambda exc: errors.append(f"admin pageerror: {exc}"))
            page_admin.goto(f"{base_url}/admin", wait_until="domcontentloaded")
            assert "/admin/login" in page_admin.url

            page_admin.fill("#admin-username", "pw_admin")
            page_admin.fill("#admin-password", "PwAdminPass123!")
            page_admin.click("#admin-login-btn")
            page_admin.wait_for_url(f"{base_url}/admin", timeout=6000)
            page_admin.wait_for_selector("#admin-queue-list article", timeout=6000)
            page_admin.click("#admin-queue-list article button:has-text('Approve')")
            page_admin.wait_for_timeout(500)
            assert page_admin.inner_text("#a-approved").strip() == "1"
            print("PASS Playwright /admin login, analytics, and approval")

            # Context 3: Visitor B discovers via Recommended Match, reacts, replies, and chains
            ctx_b = browser.new_context(viewport={"width": 1280, "height": 800})
            page_b = ctx_b.new_page()
            page_b.on("pageerror", lambda exc: errors.append(f"visitor B pageerror: {exc}"))
            page_b.goto(f"{base_url}/receive.html", wait_until="domcontentloaded")
            page_b.click('[data-mode="recommended"]')
            page_b.click("#open-envelope-btn")
            page_b.wait_for_selector("#revealed-card.is-visible", timeout=6000)
            assert "breathe calmly" in page_b.inner_text("#message-text")

            # Smile reaction
            page_b.locator("#reactions-bar .reaction-btn").nth(4).click()
            page_b.wait_for_timeout(350)
            assert page_b.locator("#reactions-bar .reaction-btn .reaction-count").nth(4).inner_text() == "1"

            # Anonymous reply
            page_b.click("button:has-text('Send an Anonymous Reply')")
            page_b.locator(".inline-journey-panel.is-open textarea").fill("Thank you for this calm reminder!")
            page_b.click(".submit-reply-btn")
            page_b.wait_for_timeout(450)
            assert "review" in page_b.inner_text(".reply-status").lower()
            print("PASS Playwright receive.html Recommended Match, Smile reaction & Anonymous Reply")

            # Admin approves pending reply
            page_admin.click('[data-queue="replies"]')
            page_admin.wait_for_selector("button:has-text('Approve Reply')", timeout=5000)
            page_admin.click("button:has-text('Approve Reply')")
            page_admin.wait_for_timeout(450)

            # Visitor A retrieves approved reply on /send.html
            page_a.goto(f"{base_url}/send.html", wait_until="domcontentloaded")
            page_a.fill("#retrieval-code-input", retrieval_code)
            page_a.click('#retrieve-replies-form button[type="submit"]')
            page_a.wait_for_selector("#retrieved-replies-list article", timeout=5000)
            assert "Thank you for this calm reminder!" in page_a.inner_text("#retrieved-replies-list")
            print("PASS Playwright reply retrieval by original sender")

            # Visitor A releases a bottle -> Admin approves -> Visitor B uncorks on /bottle.html
            page_a.goto(f"{base_url}/bottle.html", wait_until="domcontentloaded")
            page_a.click('[data-bottle-mode="release"]')
            page_a.fill("#bottle-input", "Bottle drifting under starry skies.")
            page_a.click("#bottle-submit-btn")
            page_a.wait_for_selector("#bottle-release-confirmation:not([hidden])", timeout=5000)

            page_admin.click('[data-queue="pending"]')
            page_admin.wait_for_selector("#admin-queue-list article", timeout=5000)
            page_admin.click("#admin-queue-list article button:has-text('Approve')")
            page_admin.wait_for_timeout(450)

            page_b.goto(f"{base_url}/bottle.html", wait_until="domcontentloaded")
            page_b.click("#open-bottle-btn")
            page_b.wait_for_selector("#bottle-scroll-card.is-visible", timeout=6000)
            assert "Bottle drifting under starry skies." in page_b.inner_text("#bottle-text")
            print("PASS Playwright bottle.html release, approval & uncork")

            # Visitor B visits Stranger Universe and views aggregate stats
            page_b.goto(f"{base_url}/universe.html", wait_until="domcontentloaded")
            page_b.wait_for_timeout(400)
            assert int(page_b.inner_text("#u-stat-approved")) >= 2
            print("PASS Playwright universe.html stats & rendering")

            assert not errors, f"Runtime page errors: {errors}"
            browser.close()
            print("\nPLAYWRIGHT STAGE 4 FULL-STACK E2E PASSED WITH 0 RUNTIME ERRORS!")
    finally:
        server.kill()
        server.wait(timeout=5)
        server_log.close()
        for item in tmp_dir.glob("*"):
            try:
                item.unlink()
            except OSError:
                pass
        try:
            tmp_dir.rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    main()
