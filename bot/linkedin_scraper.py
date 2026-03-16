from playwright.sync_api import sync_playwright
import os
import urllib.parse
import time

_playwright = None
_browser    = None


def _load_profile() -> dict:
    profile = {}
    path = os.path.join(os.path.dirname(__file__), "profile.txt")
    if not os.path.exists(path):
        return profile
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            profile[key.strip().lower()] = value.strip()
    return profile


def _build_search_url(profile: dict):
    raw_keywords = profile.get("job_keywords", "").strip()
    if raw_keywords:
        keyword_list = [k.strip() for k in raw_keywords.split(",") if k.strip()]
        search_query = keyword_list[0] if keyword_list else "Software Developer"
    else:
        search_query = "Software Developer"

    city    = profile.get("city", "").strip()
    country = profile.get("country", "").strip()

    if city and country:
        location = f"{city}, {country}"
    elif city:
        location = city
    elif country:
        location = country
    else:
        location = "India"

    params = urllib.parse.urlencode({
        "keywords": search_query,
        "location": location,
        "f_AL":     "true",
    })
    url = f"https://www.linkedin.com/jobs/search/?{params}"
    return url, search_query, location


def _is_logged_in(page) -> bool:
    """
    Returns True if we are already on LinkedIn and logged in.
    Checks for elements that only appear when authenticated.
    """
    try:
        current_url = page.url
        # If we're on login page we're definitely not logged in
        if "login" in current_url or "checkpoint" in current_url:
            return False
        # If we're on feed or jobs page we're logged in
        if "feed" in current_url or "jobs" in current_url or "linkedin.com/in/" in current_url:
            return True
        # Check for nav elements that only appear when logged in
        nav = page.locator("nav.global-nav, .global-nav__me, #global-nav").first
        if nav.is_visible(timeout=3000):
            return True
    except Exception:
        pass
    return False


def _auto_login(page, profile: dict) -> bool:
    """
    Automatically fills in email and password from profile.txt and submits.
    Returns True if login succeeded, False otherwise.
    """
    email    = profile.get("email", "").strip()
    password = profile.get("linkedin_password", "").strip()

    if not email or not password:
        print("[LOGIN] email or linkedin_password missing in profile.txt")
        print("[LOGIN] Add these two lines to profile.txt:")
        print("        email             = your@email.com")
        print("        linkedin_password = yourpassword")
        return False

    print(f"[LOGIN] Logging in as {email}...")

    try:
        # Fill email
        page.locator("#username").fill(email)
        page.wait_for_timeout(500)

        # Fill password
        page.locator("#password").fill(password)
        page.wait_for_timeout(500)

        # Click Sign in
        page.locator("button[type='submit']").click()
        print("[LOGIN] Credentials submitted — waiting for LinkedIn to load...")

        # Wait up to 15 seconds for redirect away from login page
        for _ in range(15):
            page.wait_for_timeout(1000)
            url = page.url
            if "feed" in url or "jobs" in url or "checkpoint/lg/login-submit" not in url:
                if "login" not in url and "checkpoint" not in url:
                    print("[LOGIN] ✓ Logged in successfully")
                    return True
                # Could be a CAPTCHA or verification page
                if "checkpoint" in url or "challenge" in url or "verify" in url:
                    print("[LOGIN] ⚠ LinkedIn is asking for verification (CAPTCHA/2FA)")
                    print("[LOGIN] Please complete it manually in the browser window...")
                    # Wait up to 60 seconds for manual completion
                    for _ in range(60):
                        time.sleep(1)
                        if "feed" in page.url or "jobs" in page.url:
                            print("[LOGIN] ✓ Verification completed")
                            return True
                    print("[LOGIN] Verification timed out")
                    return False

        print("[LOGIN] ✗ Login may have failed — check credentials in profile.txt")
        return False

    except Exception as e:
        print(f"[LOGIN] Error during login: {e}")
        return False


def get_jobs():
    global _playwright, _browser

    profile = _load_profile()
    url, query, location = _build_search_url(profile)

    print(f"\n[Search] Query    : '{query}'")
    print(f"[Search] Location : '{location}'")
    print(f"[Search] URL      : {url}\n")

    _playwright = sync_playwright().start()
    _browser = _playwright.chromium.launch_persistent_context(
        user_data_dir="linkedin_profile",
        headless=False,
        args=["--disable-extensions", "--start-maximized"],
        viewport=None
    )

    page = _browser.new_page()

    # ── Check login state ─────────────────────────────────────────────────────
    print("[LOGIN] Opening LinkedIn...")
    page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
    page.wait_for_timeout(3000)

    if _is_logged_in(page):
        print("[LOGIN] ✓ Already logged in — skipping login step")
    else:
        print("[LOGIN] Not logged in — going to login page...")
        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)

        success = _auto_login(page, profile)
        if not success:
            print("[LOGIN] ✗ Could not log in — stopping")
            close_browser()
            raise RuntimeError(
                "LinkedIn login failed. Check email and linkedin_password in profile.txt"
            )

    page.wait_for_timeout(2000)

    # ── Navigate to job search ────────────────────────────────────────────────
    print(f"[SEARCH] Navigating to jobs...")
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_timeout(8000)

    page.mouse.wheel(0, 3000)
    page.wait_for_timeout(3000)

    count = page.locator(".job-card-container").count()
    print(f"[SEARCH] Jobs loaded: {count}")
    print(f"[SEARCH] URL: {page.url}\n")

    return page


def close_browser():
    global _playwright, _browser
    if _browser:
        _browser.close()
        _browser = None
    if _playwright:
        _playwright.stop()
        _playwright = None