import os


def _load_filter_settings() -> tuple:
    """
    Read filter_enabled and job_keywords from profile.txt.
    Returns (filter_enabled: bool, keywords: list[str])
    """
    path = os.path.join(os.path.dirname(__file__), "profile.txt")

    filter_enabled = False   # default: apply to all jobs
    keywords       = []

    if not os.path.exists(path):
        print("[ai_filter] profile.txt not found — filter disabled, applying to all jobs")
        return filter_enabled, keywords

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key   = key.strip().lower()
            value = value.strip()

            if key == "filter_enabled":
                filter_enabled = value.lower() in ("yes", "true", "1")

            elif key == "job_keywords":
                # Split by comma, strip spaces, remove empty strings
                keywords = [k.strip() for k in value.split(",") if k.strip()]

    return filter_enabled, keywords


# Load once at import time
_FILTER_ENABLED, _KEYWORDS = _load_filter_settings()

if _FILTER_ENABLED:
    print(f"[ai_filter] Filter ON — keywords: {_KEYWORDS}")
else:
    print(f"[ai_filter] Filter OFF — will apply to all jobs")


def filter_job(job: dict) -> bool:
    """
    Returns True if the bot should apply to this job.

    - If filter_enabled = no  in profile.txt  → always returns True
    - If filter_enabled = yes in profile.txt  → returns True only if
      the job title contains at least one keyword from job_keywords
    """
    if not _FILTER_ENABLED:
        return True

    title = job.get("title", "").lower()

    for keyword in _KEYWORDS:
        if keyword.lower() in title:
            return True

    return False