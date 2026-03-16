from linkedin_scraper import get_jobs, close_browser
from apply_bot import apply_to_job, _nuclear_discard, _ensure_modal_gone
from save_jobs import save_job

MAX_JOBS = 20


def _clean_job_url(raw: str) -> str:
    """
    Converts a relative LinkedIn href to a clean permanent full URL.
    e.g. /jobs/view/4377802452/?eBP=...&trackingId=...
      → https://www.linkedin.com/jobs/view/4377802452/
    """
    if not raw:
        return ""
    # Add domain if missing
    if raw.startswith("http"):
        url = raw
    elif raw.startswith("/"):
        url = "https://www.linkedin.com" + raw
    else:
        url = "https://www.linkedin.com/" + raw
    # Strip all tracking query params — job ID is in the path itself
    if "?" in url:
        url = url.split("?")[0]
    # Ensure trailing slash
    if not url.endswith("/"):
        url += "/"
    return url


def run():
    page = get_jobs()
    print("\n=== Starting job loop (max {} jobs) ===\n".format(MAX_JOBS))

    applied = 0
    skipped = 0

    for i in range(MAX_JOBS):
        try:
            # Clear any leftover modal before touching job cards
            _ensure_modal_gone(page)
            page.wait_for_timeout(800)

            job_cards = page.locator(".job-card-container")
            total = job_cards.count()

            if total == 0:
                print("No job cards found. Stopping.")
                break
            if i >= total:
                print(f"Only {total} jobs loaded. Stopping.")
                break

            card = job_cards.nth(i)

            title   = _get_text(card, [".job-card-list__title",
                                       ".artdeco-entity-lockup__title", "a"])
            company = _get_text(card, [".job-card-container__primary-description",
                                       ".artdeco-entity-lockup__subtitle",
                                       ".job-card-container__subtitle"])

            # Get raw href and clean it into a full permanent URL
            raw_link = ""
            try:
                raw_link = card.locator("a").first.get_attribute("href") or ""
            except Exception:
                pass
            link = _clean_job_url(raw_link)

            print(f"[{i+1}/{MAX_JOBS}] {title or 'Unknown'} @ {company or 'Unknown'}")
            print(f"  [URL] {link}")

            card.scroll_into_view_if_needed()
            # JS click bypasses any lingering overlay interception
            try:
                card.evaluate("el => el.click()")
            except Exception:
                card.click(timeout=5000)

            page.wait_for_timeout(3000)

            result = apply_to_job(page)
            job    = {"title": title, "company": company, "link": link}

            if result is True:
                print(f"  ✓ Applied!\n")
                applied += 1
                save_job({**job, "status": "Applied"})
            elif result is False:
                print(f"  ✗ Skipped\n")
                skipped += 1
                save_job({**job, "status": "Skipped (No Easy Apply or modal failed)"})
            else:
                print(f"  ✗ Skipped — {result}\n")
                skipped += 1
                save_job({**job, "status": f"Skipped ({result})"})

        except Exception as e:
            print(f"  ! Error on job {i+1}: {e}\n")
            try:
                _nuclear_discard(page)
            except Exception:
                pass
            continue

    print(f"\n=== Done! Applied: {applied} | Skipped: {skipped} ===")
    close_browser()


def _get_text(card, selectors):
    for sel in selectors:
        try:
            el = card.locator(sel).first
            if el.count() > 0:
                t = el.inner_text(timeout=1000).strip()
                if t:
                    return t   # ← was "return" (bug) — fixed to "return t"
        except Exception:
            pass
    return ""


if __name__ == "__main__":
    run()