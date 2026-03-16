from playwright.sync_api import Page
import os
import time


# ── Load profile.txt ──────────────────────────────────────────────────────────

def _load_profile() -> dict:
    profile = {}
    path = os.path.join(os.path.dirname(__file__), "profile.txt")
    if not os.path.exists(path):
        print("[ERROR] profile.txt not found!")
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
    print(f"[✓] Loaded profile.txt — {len(profile)} fields found")
    return profile


PROFILE = _load_profile()


def _p(key: str) -> str:
    return PROFILE.get(key.lower(), "")


PROFICIENCY_MEDIUM_KEYWORDS = [
    "intermediate", "medium", "moderate", "professional",
    "limited working", "conversational", "basic",
]

LOCATION_LABELS = [
    "city", "location", "current location", "preferred location",
    "work location", "job location", "where", "place"
]

STUCK_TIMEOUT_SECONDS      = 45
STUCK_SIMILARITY_THRESHOLD = 0.80


# ─────────────────────────────────────────────────────────────────────────────

def apply_to_job(page: Page):
    try:
        page.wait_for_timeout(2000)
        apply_btn = _find_apply_button(page)
        if apply_btn is None:
            print("  ✗ No Apply button found for this job")
            return False

        apply_btn.scroll_into_view_if_needed()
        apply_btn.click()
        page.wait_for_timeout(3000)

        dismiss = page.locator("button[aria-label='Dismiss']").first
        if not dismiss.is_visible(timeout=3000):
            print("  ✗ Modal did not open")
            return False

        print("  [✓] Modal opened")
        return _walk_form(page)

    except Exception as e:
        print(f"  ✗ Error: {e}")
        _nuclear_discard(page)
        return False


def _find_apply_button(page: Page):
    selectors = [
        "button[aria-label*='Apply to']",
        "button[aria-label*='Apply now']",
        "button.jobs-apply-button",
        "a[aria-label*='Apply to']",
        "a.jobs-apply-button",
        "button[aria-label*='Easy Apply']",
        "button:has-text('Easy Apply')",
        ".jobs-unified-top-card button:has-text('Apply')",
        ".jobs-s-apply button:has-text('Apply')",
    ]
    skip_keywords = ["filter", "search", "sort", "alert", "job alert",
                     "easy apply filter", "all filters", "linkedin apply filter"]
    for sel in selectors:
        try:
            for btn in page.locator(sel).all():
                try:
                    if not btn.is_visible(timeout=500):
                        continue
                    if btn.is_disabled():
                        continue
                    aria = (btn.get_attribute("aria-label") or "").lower()
                    text = btn.inner_text(timeout=300).strip().lower()
                    if any(kw in aria for kw in skip_keywords):
                        continue
                    if any(kw in text for kw in skip_keywords):
                        continue
                    if "apply" not in aria and "apply" not in text:
                        continue
                    print(f"  [✓] Found Apply button | text='{text}' aria='{aria}'")
                    return btn
                except Exception:
                    continue
        except Exception:
            continue
    return None


# ── Stuck detection ───────────────────────────────────────────────────────────

def _page_snapshot(page: Page) -> str:
    try:
        for sel in [".jobs-easy-apply-modal", "[data-test-modal]", ".artdeco-modal"]:
            el = page.locator(sel).first
            if el.is_visible(timeout=300):
                return el.inner_text(timeout=800)[:500]
    except Exception:
        pass
    try:
        return page.locator("body").inner_text(timeout=800)[:500]
    except Exception:
        return str(time.time())


def _similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    shorter = min(len(a), len(b))
    longer  = max(len(a), len(b))
    matches = sum(1 for i in range(shorter) if a[i] == b[i])
    common_chars = sum(min(a.count(c), b.count(c)) for c in set(a))
    score = (matches * 0.5 + common_chars * 0.5) / longer
    return min(score, 1.0)


# ── Walk form ─────────────────────────────────────────────────────────────────

def _walk_form(page: Page):
    last_snapshot    = _page_snapshot(page)
    last_change_time = time.time()

    for step in range(30):
        page.wait_for_timeout(2000)

        current_snapshot = _page_snapshot(page)
        sim = _similarity(last_snapshot, current_snapshot)

        if sim < STUCK_SIMILARITY_THRESHOLD:
            last_snapshot    = current_snapshot
            last_change_time = time.time()
        else:
            elapsed = time.time() - last_change_time
            if elapsed >= STUCK_TIMEOUT_SECONDS:
                reason = f"Stuck {int(elapsed)}s ({int(sim*100)}% unchanged) — discarding"
                print(f"\n  ⚠️  {reason}\n")
                _nuclear_discard(page)
                return reason

        result = _fill_form_fields(page)
        if result is not True:
            _nuclear_discard(page)
            return result

        page.wait_for_timeout(500)

        new_snap = _page_snapshot(page)
        if _similarity(last_snapshot, new_snap) < STUCK_SIMILARITY_THRESHOLD:
            last_snapshot    = new_snap
            last_change_time = time.time()

        try:
            visible_btns = []
            for btn in page.locator("button").all():
                try:
                    if btn.is_visible(timeout=200):
                        t = btn.inner_text(timeout=200).strip()
                        a = btn.get_attribute("aria-label") or ""
                        visible_btns.append(f"'{t}'(aria='{a}')")
                except Exception:
                    pass
            print(f"  [Step {step+1}] Buttons: {visible_btns}")
        except Exception:
            pass

        if _try_click(page, [
            "button[aria-label='Submit application']",
            "button:has-text('Submit application')",
        ]):
            print("  ✓ Application submitted!")
            page.wait_for_timeout(2000)
            _safe_dismiss(page)
            return True

        if _try_click(page, ["button:has-text('Review')"]):
            print(f"  [→] Step {step+1}: Clicked Review")
            last_snapshot    = _page_snapshot(page)
            last_change_time = time.time()
            continue

        if _try_click(page, [
            "button[aria-label='Continue to next step']",
            "button:has-text('Next')",
        ]):
            print(f"  [→] Step {step+1}: Clicked Next")
            last_snapshot    = _page_snapshot(page)
            last_change_time = time.time()
            continue

        print(f"  [Step {step+1}] Waiting...")

    reason = "Exceeded max steps"
    _nuclear_discard(page)
    return reason


# ── Nuclear discard — guaranteed to close any modal ──────────────────────────

def _nuclear_discard(page: Page):
    """
    Close the modal and confirm discard NO MATTER WHAT.
    Uses every possible method including direct JS DOM removal as last resort.
    """
    print("  [DISCARD] Starting discard sequence...")

    # Step 1: Try all possible X / close button selectors
    x_selectors = [
        "button[aria-label='Dismiss']",
        "button[aria-label='Close']",
        "button[aria-label='Cancel']",
        "[data-test-modal-close-btn]",
        ".artdeco-modal__dismiss",
        ".jobs-easy-apply-modal__close-btn",
        # The X button inside the easy apply modal header
        "[data-test-modal-id='easy-apply-modal'] button[aria-label='Dismiss']",
        "[data-test-modal-container] button[aria-label='Dismiss']",
        # Try any button with dismiss/close in aria anywhere on page
        "button[aria-label*='dismiss' i]",
        "button[aria-label*='close' i]",
    ]

    x_clicked = False
    for sel in x_selectors:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=500):
                # Use JS click to bypass any overlay interception
                btn.evaluate("el => el.click()")
                print(f"  [DISCARD] Clicked X via '{sel}'")
                x_clicked = True
                page.wait_for_timeout(1500)
                break
        except Exception:
            pass

    if not x_clicked:
        print("  [DISCARD] No X button found — trying Escape key")
        try:
            page.keyboard.press("Escape")
            page.wait_for_timeout(1500)
        except Exception:
            pass

    # Step 2: Click Discard on popup — retry 6 times
    discard_clicked = False
    discard_selectors = [
        "button[data-control-name='discard_application_confirm_btn']",
        "button:has-text('Discard')",
        "button:has-text('Discard application')",
        "button:has-text('Continue discarding')",
        "button[aria-label='Discard']",
        "button[aria-label='Discard application']",
        "[role='dialog'] button:has-text('Discard')",
        ".artdeco-modal button:has-text('Discard')",
    ]

    for attempt in range(1, 7):
        print(f"  [DISCARD] Attempt {attempt}/6...")
        for sel in discard_selectors:
            try:
                btn = page.locator(sel).first
                if btn.is_visible(timeout=800):
                    btn.evaluate("el => el.click()")
                    print(f"  [✓] Discard clicked via '{sel}' on attempt {attempt}")
                    page.wait_for_timeout(1000)
                    discard_clicked = True
                    break
            except Exception:
                pass
        if discard_clicked:
            break
        page.wait_for_timeout(800)

    if not discard_clicked:
        # Step 3: Nuclear option — remove the modal from the DOM via JS
        print("  [DISCARD] Popup not found — using JS to force-remove modal from DOM")
        try:
            page.evaluate("""
                // Remove any open modals / overlays
                const selectors = [
                    '[data-test-modal-container]',
                    '[data-test-modal-id="easy-apply-modal"]',
                    '.artdeco-modal-overlay',
                    '.artdeco-modal',
                    '#artdeco-modal-outlet > *',
                ];
                selectors.forEach(sel => {
                    document.querySelectorAll(sel).forEach(el => el.remove());
                });
                // Also remove any overflow:hidden on body that modals add
                document.body.style.overflow = '';
                document.documentElement.style.overflow = '';
            """)
            page.wait_for_timeout(1000)
            print("  [DISCARD] Modal force-removed from DOM")
        except Exception as e:
            print(f"  [DISCARD] JS removal failed: {e}")

    # Step 4: Final verification — make sure no modal is blocking
    _ensure_modal_gone(page)


def _ensure_modal_gone(page: Page):
    """
    Final check — if any modal overlay is still present, force remove it.
    This ensures the next job card click won't be intercepted.
    """
    try:
        overlay = page.locator(".artdeco-modal-overlay, [data-test-modal-container]").first
        if overlay.is_visible(timeout=1000):
            print("  [DISCARD] Modal overlay still visible — force removing...")
            page.evaluate("""
                document.querySelectorAll(
                    '.artdeco-modal-overlay, [data-test-modal-container], #artdeco-modal-outlet > *'
                ).forEach(el => el.remove());
                document.body.style.overflow = '';
            """)
            page.wait_for_timeout(500)
    except Exception:
        pass


def _safe_dismiss(page: Page):
    """Close the success screen after successful submission."""
    for aria in ["Dismiss", "Close"]:
        try:
            btn = page.locator(f"button[aria-label='{aria}']").first
            if btn.is_visible(timeout=800):
                btn.evaluate("el => el.click()")
                page.wait_for_timeout(500)
                return
        except Exception:
            pass


# ── Form filling ──────────────────────────────────────────────────────────────

def _fill_form_fields(page: Page):
    try:
        _handle_radio_buttons(page)

        for inp in page.locator(
            "input[type='text']:visible,"
            "input[type='number']:visible,"
            "input[type='tel']:visible"
        ).all():
            try:
                if inp.is_disabled():
                    continue
                label       = _label_for(page, inp)
                label_lower = label.lower()

                if _is_already_filled(inp):
                    print(f"  [SKIP] '{label}' already filled")
                    continue

                if any(w in label_lower for w in LOCATION_LABELS):
                    result = _fill_location_autocomplete(page, inp, label)
                    if result is not True:
                        return result
                    continue

                if any(w in label_lower for w in ["year", "experience", "exp"]):
                    value = _p("years_experience") or "2"
                    inp.fill(value)
                    print(f"  [FILL] '{label}' → '{value}'")
                    continue

                profile_key = _match_key(label)
                if profile_key is None:
                    reason = f"Unknown question: '{label}'"
                    print(f"\n  ⚠️  MISSING INFO — Cannot answer: '{label}'")
                    print(f"      Fix    : Add the answer to profile.txt\n")
                    return reason

                value = _p(profile_key)
                if not value:
                    reason = f"'{label}' not set (key: {profile_key})"
                    print(f"\n  ⚠️  MISSING INFO — Add  {profile_key} = YOUR_VALUE  to profile.txt\n")
                    return reason

                print(f"  [FILL] '{label}' → '{value}'")
                inp.fill(value)

            except Exception as e:
                print(f"  [FILL] input err: {e}")

        for ta in page.locator("textarea:visible").all():
            try:
                if ta.is_disabled():
                    continue
                label = _label_for(page, ta)
                if _is_already_filled(ta):
                    print(f"  [SKIP] textarea '{label}' already filled")
                    continue
                value = _p("summary")
                if not value:
                    return f"Open text field '{label}' — add summary to profile.txt"
                print(f"  [FILL] textarea '{label}' → summary")
                ta.fill(value)
            except Exception:
                pass

        for sel in page.locator("select:visible").all():
            try:
                label = _label_for(page, sel)
                try:
                    selected_text = sel.evaluate(
                        "el => el.options[el.selectedIndex]?.text || ''"
                    ).strip().lower()
                    placeholders = ["select an option", "please select", "none", "", "select"]
                    if selected_text and selected_text not in placeholders:
                        print(f"  [SKIP] dropdown '{label}' already '{selected_text}'")
                        continue
                except Exception:
                    pass

                all_options = []
                for opt in sel.locator("option").all():
                    try:
                        opt_text = opt.inner_text(timeout=200).strip()
                        opt_val  = opt.get_attribute("value") or ""
                        if not opt_val or opt_text.lower() in [
                            "select an option", "please select", "none", "select", ""
                        ]:
                            continue
                        all_options.append((opt_val, opt_text))
                    except Exception:
                        pass

                if not all_options:
                    continue

                option_texts_lower = [o[1].lower() for o in all_options]
                print(f"  [DROPDOWN] '{label}' | options={[o[1] for o in all_options]}")

                if _is_yes_no(option_texts_lower):
                    for opt_val, opt_text in all_options:
                        if opt_text.lower() == "yes":
                            sel.select_option(value=opt_val)
                            print(f"  [FILL] dropdown '{label}' → 'Yes'")
                            break
                    continue

                if _is_proficiency_dropdown(label, option_texts_lower):
                    chosen = _pick_proficiency_option(all_options)
                    if chosen:
                        sel.select_option(value=chosen[0])
                        print(f"  [FILL] dropdown '{label}' → '{chosen[1]}' (proficiency)")
                        continue

                profile_key = _match_key(label)
                profile_val = _p(profile_key) if profile_key else ""
                best_val, best_text = _best_option_match(profile_val, all_options)

                if best_val:
                    sel.select_option(value=best_val)
                    print(f"  [FILL] dropdown '{label}' → '{best_text}'")
                else:
                    reason = f"Dropdown '{label}' no match. Options: {[o[1] for o in all_options]}"
                    print(f"\n  ⚠️  Cannot answer dropdown: '{label}'")
                    print(f"      Options : {[o[1] for o in all_options]}\n")
                    return reason

            except Exception as e:
                print(f"  [FILL] dropdown err: {e}")

    except Exception as e:
        print(f"  [FILL] outer error: {e}")

    return True


# ── Radio buttons ─────────────────────────────────────────────────────────────

def _handle_radio_buttons(page: Page):
    try:
        all_radios = page.locator("input[type='radio']").all()
        if not all_radios:
            return

        groups: dict = {}
        for radio in all_radios:
            try:
                name = radio.get_attribute("name") or radio.get_attribute("id") or "unknown"
                if name not in groups:
                    groups[name] = []
                groups[name].append(radio)
            except Exception:
                pass

        for name, radios in groups.items():
            try:
                already_checked = False
                for r in radios:
                    try:
                        if r.is_checked():
                            already_checked = True
                            break
                    except Exception:
                        pass
                if already_checked:
                    print(f"  [SKIP] radio group '{name[:50]}' already answered")
                    continue

                yes_radio_id  = None
                first_radio_id = None

                for radio in radios:
                    rid        = radio.get_attribute("id") or ""
                    label_text = _get_radio_label(page, radio).lower()
                    if first_radio_id is None:
                        first_radio_id = rid
                    if "yes" in label_text:
                        yes_radio_id = rid
                        break

                target_id = yes_radio_id or first_radio_id
                if not target_id:
                    continue

                clicked = _click_radio_label(page, target_id)
                label_type = "Yes" if yes_radio_id else "first option"
                if clicked:
                    print(f"  [FILL] radio '{name[:50]}' → '{label_type}'")
                else:
                    print(f"  [RADIO] Could not click '{name[:50]}'")

            except Exception as e:
                print(f"  [RADIO] group error: {e}")

    except Exception as e:
        print(f"  [RADIO] outer error: {e}")


def _click_radio_label(page: Page, radio_id: str) -> bool:
    if not radio_id:
        return False
    # Method 1: click the label
    try:
        label = page.locator(f"label[for='{radio_id}']").first
        if label.count() > 0:
            label.evaluate("el => el.click()")
            page.wait_for_timeout(300)
            return True
    except Exception:
        pass
    # Method 2: JS click on input
    try:
        page.evaluate(f"document.getElementById('{radio_id}')?.click()")
        page.wait_for_timeout(300)
        return True
    except Exception:
        pass
    return False


def _get_radio_label(page: Page, radio) -> str:
    try:
        rid = radio.get_attribute("id")
        if rid:
            lbl = page.locator(f"label[for='{rid}']").first
            if lbl.count() > 0:
                text = lbl.inner_text(timeout=300).strip()
                if text:
                    return text
    except Exception:
        pass
    try:
        text = radio.evaluate("""
            el => {
                let sib = el.nextElementSibling;
                while (sib) {
                    let t = (sib.innerText || sib.textContent || '').trim();
                    if (t) return t;
                    sib = sib.nextElementSibling;
                }
                let p = el.parentElement;
                return p ? (p.innerText || p.textContent || '').trim() : '';
            }
        """)
        if text and text.strip():
            return text.strip()
    except Exception:
        pass
    try:
        return radio.get_attribute("aria-label") or radio.get_attribute("value") or ""
    except Exception:
        return ""


# ── Location autocomplete ─────────────────────────────────────────────────────

def _fill_location_autocomplete(page: Page, inp, label: str):
    city = _p("city")
    if not city:
        print(f"\n  ⚠️  MISSING INFO — Add  city = YOUR_CITY  to profile.txt\n")
        return f"Location field '{label}' — city not set"

    print(f"  [LOCATION] Filling '{label}' with '{city}'...")

    try:
        # FIX: triple_click does not exist on Locator — use click 3 times
        # or use JS to select all text then replace
        inp.evaluate("el => { el.focus(); el.select(); }")
        page.wait_for_timeout(200)
        inp.fill("")
        page.wait_for_timeout(300)
        # Type slowly to trigger autocomplete
        inp.press_sequentially(city, delay=100)
        page.wait_for_timeout(2500)
    except Exception as e:
        print(f"  [LOCATION] type error: {e}")
        try:
            # Fallback: fill directly
            inp.fill(city)
            page.wait_for_timeout(2000)
        except Exception:
            pass

    suggestion_selectors = [
        ".basic-typeahead__selectable",
        ".location-typeahead-option",
        "[role='option']",
        "ul[role='listbox'] li",
        "div[role='listbox'] div[role='option']",
        ".typeahead-results li",
        ".basic-typeahead ul li",
        "ul.basic-typeahead__list li",
    ]

    suggestions = []
    for sel in suggestion_selectors:
        try:
            page.wait_for_selector(sel, timeout=2500)
            items = page.locator(sel).all()
            if items:
                suggestions = items
                print(f"  [LOCATION] Suggestions via '{sel}'")
                break
        except Exception:
            continue

    if not suggestions:
        inp.press("ArrowDown")
        page.wait_for_timeout(1000)
        for sel in suggestion_selectors:
            try:
                items = page.locator(sel).all()
                if items:
                    suggestions = items
                    break
            except Exception:
                continue

    if not suggestions:
        # Don't skip — just press Escape and continue without filling
        # Better to leave the field empty than to skip the whole job
        print(f"  [LOCATION] No suggestions found — leaving field empty and continuing")
        try:
            inp.press("Escape")
        except Exception:
            pass
        return True   # ← return True so we don't discard the job over location

    option_texts = []
    for item in suggestions:
        try:
            text = item.inner_text(timeout=500).strip()
            if text:
                option_texts.append((item, text))
        except Exception:
            pass

    print(f"  [LOCATION] Suggestions: {[t for _, t in option_texts]}")

    if not option_texts:
        print(f"  [LOCATION] Suggestions empty — leaving field and continuing")
        return True

    best_el, best_text = _best_suggestion_match(city, option_texts)
    if best_el is None:
        best_el, best_text = option_texts[0]

    print(f"  [LOCATION] Selecting: '{best_text}'")
    try:
        best_el.evaluate("el => el.click()")
    except Exception:
        try:
            best_el.click()
        except Exception:
            inp.press("ArrowDown")
            inp.press("Enter")

    page.wait_for_timeout(1000)
    try:
        print(f"  [FILL] location '{label}' → '{inp.input_value() or best_text}'")
    except Exception:
        pass
    return True


def _best_suggestion_match(city: str, suggestions: list) -> tuple:
    city_lower = city.lower().strip()
    stop_words = {"of", "the", "a", "an", "in", "at", "district", "division"}
    city_words = set(city_lower.split()) - stop_words
    best_el, best_text, best_score = None, "", -1
    for el, text in suggestions:
        text_lower = text.lower()
        score = 0
        if city_lower == text_lower:              score = 100
        elif city_lower in text_lower:            score = 80
        elif text_lower in city_lower:            score = 70
        else:
            text_words = set(text_lower.split()) - stop_words
            common = city_words & text_words
            if common:
                score = int((len(common) / max(len(city_words), 1)) * 60)
        if score > best_score:
            best_score = score
            best_el    = el
            best_text  = text
    return (best_el, best_text) if best_score >= 0 else (None, "")


# ── Proficiency ───────────────────────────────────────────────────────────────

def _is_yes_no(option_texts_lower: list) -> bool:
    texts = set(option_texts_lower)
    return texts <= {"yes", "no"} or (
        "yes" in texts and "no" in texts and len(option_texts_lower) == 2
    )


def _is_proficiency_dropdown(label: str, option_texts: list) -> bool:
    if any(w in label.lower() for w in [
        "proficiency", "level", "fluency", "language level",
        "skill level", "expertise", "competency"
    ]):
        return True
    for opt in option_texts:
        if any(w in opt for w in [
            "native", "fluent", "proficient", "intermediate", "beginner",
            "elementary", "advanced", "basic", "conversational", "professional"
        ]):
            return True
    return False


def _pick_proficiency_option(options: list) -> tuple:
    for keyword in PROFICIENCY_MEDIUM_KEYWORDS:
        for opt_val, opt_text in options:
            if keyword in opt_text.lower():
                return (opt_val, opt_text)
    if options:
        return options[len(options) // 2]
    return ("", "")


# ── Utilities ─────────────────────────────────────────────────────────────────

def _best_option_match(profile_val: str, options: list) -> tuple:
    if not options or not profile_val:
        return ("", "")
    profile_lower = profile_val.lower().strip()
    stop_words = {"of", "the", "a", "an", "in", "at", "to", "and", "or", "for", "with"}
    profile_words = set(profile_lower.split()) - stop_words
    best_val, best_text, best_score = "", "", 0
    for opt_val, opt_text in options:
        opt_lower = opt_text.lower().strip()
        opt_words = set(opt_lower.split()) - stop_words
        score = 0
        if profile_lower == opt_lower:           score = 100
        elif profile_lower in opt_lower:         score = 80
        elif opt_lower in profile_lower:         score = 70
        elif profile_words and opt_words:
            common = profile_words & opt_words
            if common:
                score = int((len(common) / len(profile_words)) * 60)
        if score > best_score:
            best_score = score
            best_val   = opt_val
            best_text  = opt_text
    return (best_val, best_text) if best_score > 0 else ("", "")


def _is_already_filled(inp) -> bool:
    for method in [
        lambda: inp.input_value(),
        lambda: inp.inner_text(),
        lambda: inp.get_attribute("value"),
        lambda: inp.get_attribute("data-value"),
    ]:
        try:
            val = method()
            if val and val.strip():
                return True
        except Exception:
            pass
    return False


def _match_key(label: str) -> str | None:
    label = label.lower()
    if any(w in label for w in ["full name", "your name", "first name", "name"]):
        return "name"
    if any(w in label for w in ["phone", "mobile", "contact number"]):
        return "phone"
    if any(w in label for w in ["email"]):
        return "email"
    if any(w in label for w in ["city", "location", "current location"]):
        return "city"
    if any(w in label for w in ["state"]):
        return "state"
    if any(w in label for w in ["country"]):
        return "country"
    if any(w in label for w in ["year", "experience", "exp"]):
        return "years_experience"
    if any(w in label for w in ["notice", "period"]):
        return "notice_period"
    if any(w in label for w in ["current salary", "current ctc"]):
        return "current_salary"
    if any(w in label for w in ["expected", "salary", "ctc", "package"]):
        return "expected_salary"
    if any(w in label for w in ["linkedin"]):
        return "linkedin"
    if any(w in label for w in ["github"]):
        return "github"
    if any(w in label for w in ["portfolio", "website"]):
        return "portfolio"
    if any(w in label for w in ["authorized", "authorization", "visa", "work permit"]):
        return "authorized"
    if any(w in label for w in ["relocat"]):
        return "relocate"
    if any(w in label for w in ["gender"]):
        return "gender"
    if any(w in label for w in ["degree", "qualification", "education"]):
        return "degree"
    if any(w in label for w in ["college", "university", "institution"]):
        return "college"
    if any(w in label for w in ["graduation", "passing year", "pass out"]):
        return "graduation_year"
    if any(w in label for w in ["summary", "cover", "about", "describe", "yourself"]):
        return "summary"
    return None


def _try_click(page: Page, selectors: list) -> bool:
    for sel in selectors:
        try:
            for btn in page.locator(sel).all():
                try:
                    if not btn.is_visible(timeout=400):
                        continue
                    if btn.is_disabled():
                        continue
                    aria = btn.get_attribute("aria-label") or ""
                    if "next page" in aria.lower() or "view next page" in aria.lower():
                        continue
                    btn.evaluate("el => el.click()")
                    page.wait_for_timeout(800)
                    return True
                except Exception:
                    continue
        except Exception:
            continue
    return False


def _label_for(page: Page, element) -> str:
    try:
        fid = element.get_attribute("id")
        if fid:
            lbl = page.locator(f"label[for='{fid}']").first
            if lbl.count() > 0:
                text = lbl.inner_text(timeout=300).strip()
                if text:
                    return text
    except Exception:
        pass
    try:
        return element.get_attribute("placeholder") or element.get_attribute("aria-label") or ""
    except Exception:
        return ""