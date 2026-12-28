"""Collects internships in Luxembourg from employers' public job feeds.

Standard library only, and nothing here knows about Vercel, so the same file
can run on Azure later.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

# Employers that publish jobs through SmartRecruiters: {id in the feed: name}
SMARTRECRUITERS = {
    "Wavestone1": "Wavestone",
    "ARHS": "ARHS",
    "SopraSteria1": "Sopra Steria",
    "Talan": "Talan",
    "SQLI1": "SQLI",
    "Devoteam": "Devoteam",
    "AccorHotel": "Accor",
}

INTERN = re.compile(r"\b(intern|interns|internship|internships|stage|stagiaire|"
                    r"trainee|traineeship|praktikum|praktikant|praktikantin)\b", re.I)
TECH = re.compile(r"\b(cloud|devops|sre|software|developer|d[ée]veloppeur|data|"
                  r"cyber\w*|security|network|infrastructure|information technology|"
                  r"informatique|machine learning|artificial intelligence|"
                  r"business intelligence|systems?|web|full.?stack|automation)\b", re.I)
TECH_SHORT = re.compile(r"\b(IT|AI|IA|ICT|QA)\b")  # capitals only, so "it" is ignored


def is_internship(title):
    return bool(INTERN.search(title))


def is_tech(text):
    return bool(TECH.search(text) or TECH_SHORT.search(text))


def get_json(url):
    request = Request(url, headers={"User-Agent": "lux-internship-tracker/1.0",
                                    "Accept": "application/json"})
    with urlopen(request, timeout=12) as response:
        return json.load(response)


def fetch_amazon(get=get_json):
    query = urlencode({"normalized_country_code[]": "LUX", "base_query": "intern",
                       "result_limit": 100})
    found = []
    listed = get("https://www.amazon.jobs/en/search.json?" + query)["jobs"]
    for job in listed:
        title = job["title"].strip()
        if job.get("country_code") not in ("LUX", "LU") or not is_internship(title):
            continue
        try:
            posted = datetime.strptime(job.get("posted_date") or "", "%B %d, %Y").date().isoformat()
        except ValueError:
            posted = None
        found.append({
            "id": f"amazon-{job['id_icims']}",
            "title": title,
            "company": "Amazon",
            "city": job.get("city") or "Luxembourg",
            "posted": posted,
            "url": "https://www.amazon.jobs" + job["job_path"],
            "tech": is_tech(f"{title} {job.get('job_category') or ''}"),
        })
    return found, len(listed)


def fetch_smartrecruiters(company_id, name, get=get_json):
    found, offset = [], 0
    while True:
        query = urlencode({"country": "lu", "limit": 100, "offset": offset})
        page = get(f"https://api.smartrecruiters.com/v1/companies/{quote(company_id)}/postings?{query}")
        for job in page["content"]:
            location = job.get("location") or {}
            contract = (job.get("typeOfEmployment") or {}).get("label") or ""
            title = job["name"].strip()
            if (location.get("country") or "").lower() != "lu":
                continue
            if not (is_internship(title) or is_internship(contract)):
                continue
            department = (job.get("department") or {}).get("label") or ""
            found.append({
                "id": f"sr-{job['id']}",
                "title": title,
                "company": name,
                "city": location.get("city") or "Luxembourg",
                "posted": (job.get("releasedDate") or "")[:10] or None,
                "url": f"https://jobs.smartrecruiters.com/{quote(company_id)}/{job['id']}",
                "tech": is_tech(f"{title} {department}"),
            })
        offset += 100
        if offset >= page["totalFound"] or not page["content"]:
            return found, page["totalFound"]


def collect(get=get_json):
    """Read every source at the same time. One broken source never hides the rest."""
    sources = {"Amazon": lambda: fetch_amazon(get)}
    for company_id, name in SMARTRECRUITERS.items():
        sources[name] = lambda c=company_id, n=name: fetch_smartrecruiters(c, n, get)

    def read(item):
        name, fetch = item
        try:
            jobs, listed = fetch()
            return jobs, {"name": name, "ok": True, "listed": listed, "internships": len(jobs)}
        except Exception as error:
            print(f"source failed: {name}: {error!r}")
            return [], {"name": name, "ok": False, "listed": 0, "internships": 0}

    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        results = list(pool.map(read, sources.items()))

    jobs = {job["id"]: job for found, _ in results for job in found}
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "jobs": sorted(jobs.values(), key=lambda j: j["posted"] or "", reverse=True),
        "sources": [status for _, status in results],
    }
