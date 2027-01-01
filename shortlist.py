"""Find new internships using public lists and local preferences, without a model call."""
from itertools import chain
from urllib.parse import urlsplit

import sources
import store
from config import PROFILE
from filters import blocked, keep, relevance, words


def valid_url(url):
    """Accept web links without embedded credentials. Check before urlsplit strips control characters."""
    if not isinstance(url, str) or not url.isprintable() or any(c.isspace() for c in url) or "\\" in url:
        return False
    try:
        parts = urlsplit(url)
        return bool(parts.scheme in ("http", "https") and parts.hostname and parts.username is None
                    and not parts.netloc.endswith(":") and parts.port != 0)
    except ValueError:  # malformed IPv6 address or port
        return False


def discover(limit=10, *, include_jobspy=False):
    """Save the shortlist without marking anything shown, reviewed or applied."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Limit must be an integer from 1 to 100")
    countries, blocks = store.get_setting("countries"), store.get_setting("blocked")
    jobs = sources.github_repos()
    if include_jobspy:
        jobs += sources.jobspy_jobs(countries)

    roles, urls, ids = set(), set(), set()
    applied = (row for row in store.applied_rows() if row["status"] in store.DONE)
    for row in chain(applied, store.seen_or_tracked_jobs()):
        # A short link can keep its original id after the bot resolves it to another URL.
        if "id" in row:
            ids.add(row["id"])
        roles.add(store._key(row["company"], row["title"]))
        urls.add(store.canonical(row["url"]))

    eligible = [j for j in jobs if valid_url(j["url"]) and not blocked(j, blocks)
                and keep(j, countries, PROFILE.get("needs_us_sponsorship", True),
                         PROFILE.get("degree_level"), PROFILE.get("terms") or ())]
    # Pick the employer link over a LinkedIn repost before ranking the distinct roles.
    unique = []
    for job in sorted(eligible, key=lambda j: ("linkedin.com/" in j["url"].lower(), -j["posted"])):
        role, url = store._key(job["company"], job["title"]), store.canonical(job["url"])
        if role not in roles and url not in urls and job["id"] not in ids:
            roles.add(role)
            urls.add(url)
            ids.add(job["id"])
            unique.append(job)
    resume = words(PROFILE.get("resume_text", ""))
    picks = []
    for job in sorted(unique, key=lambda j: (relevance(j, resume), j["posted"]), reverse=True):
        # A reused URL can point at a different role than the bot saved under the same ID.
        # Never ask the agent to review one listing while show / draft refer to another.
        existing = store.get_job(job["id"])
        if existing and store._key(existing["company"], existing["title"]) != store._key(job["company"], job["title"]):
            continue
        store.save_job(job)
        picks.append(job)
        if len(picks) == limit:
            break
    return picks
