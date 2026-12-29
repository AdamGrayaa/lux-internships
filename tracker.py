"""Collects internships in Luxembourg from employers' public job feeds.

Standard library only, and nothing here knows about Vercel, so the same file
can run on Azure later.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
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
    "Inetum2": "Inetum",
    "Bertelsmann-Jobs": "RTL Group and Bertelsmann",
    "AccorHotel": "Accor",
}

# Employers that use Workday: {name: (company, server, site)}
WORKDAY = {
    "Accenture": ("accenture", "wd103", "AccentureCareers"),
    "ING": ("ing", "wd3", "ICSGBLCOR"),
    "Lombard Odier": ("lombardodier", "wd3", "Lombard_Odier_Careers"),
    "PwC": ("pwc", "wd3", "Global_Campus_Careers"),
    "Swiss Life": ("swisslife", "wd3", "swiss_life_international_division_career_site"),
}

INTERN = re.compile(r"\b(intern|interns|internship|internships|stage|stagiaire|"
                    r"trainee|traineeship|praktikum|praktikant|praktikantin)\b", re.I)

# Checked in this order: the first group that matches wins.
GROUPS = [
    ("cloud", re.compile(r"\b(cloud|devops|devsecops|sre|site reliability|kubernetes|"
                         r"platform engineer\w*|azure|aws)\b", re.I)),
    ("infrastructure", re.compile(r"\b(cyber\w*|information security|it security|security|"
                                  r"infrastructure|network|systems?|syst[èe]mes?)\b", re.I)),
    ("it", re.compile(r"\b(software|developer|d[ée]veloppeur|data|technology|informatique|"
                      r"machine learning|artificial intelligence|business intelligence|"
                      r"web|full.?stack|automation)\b|\b(?-i:IT|AI|IA|ICT|QA)\b", re.I)),
]
# In Luxembourg, "infrastructure" is often a kind of investment fund, not computers.
FINANCE = re.compile(r"\b(funds?|investments?|equity|real estate|assets?)\b", re.I)


def is_internship(title):
    return bool(INTERN.search(title))


def job_group(title):
    for name, words in GROUPS:
        if words.search(title) and not (name == "infrastructure" and FINANCE.search(title)):
            return name
    return "other"


def get_json(url, body=None):
    request = Request(url, data=json.dumps(body).encode() if body else None,
                      headers={"User-Agent": "lux-internship-tracker/1.0",
                               "Accept": "application/json",
                               "Content-Type": "application/json"})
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
            "group": job_group(title),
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
            found.append({
                "id": f"sr-{job['id']}",
                "title": title,
                "company": name,
                "city": location.get("city") or "Luxembourg",
                "posted": (job.get("releasedDate") or "")[:10] or None,
                "url": f"https://jobs.smartrecruiters.com/{quote(company_id)}/{job['id']}",
                "group": job_group(title),
            })
        offset += 100
        if offset >= page["totalFound"] or not page["content"]:
            return found, page["totalFound"]


def workday_date(text, today):
    """Workday says "Posted 12 Days Ago" instead of giving a date."""
    text = (text or "").lower()
    if "today" in text:
        return today.isoformat()
    if "yesterday" in text:
        return (today - timedelta(days=1)).isoformat()
    days = re.search(r"(\d+) days? ago", text)  # "30+ days ago" has no exact date
    return (today - timedelta(days=int(days[1]))).isoformat() if days else None


def fetch_workday(name, get=get_json):
    company, server, site = WORKDAY[name]
    host = f"https://{company}.{server}.myworkdayjobs.com"
    today = datetime.now(timezone.utc).date()
    found, listed = [], 0
    for offset in range(0, 100, 20):  # Workday gives 20 at a time, best matches first
        page = get(f"{host}/wday/cxs/{company}/{site}/jobs",
                   {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": "Luxembourg"})
        for job in page["jobPostings"]:
            path = job.get("externalPath") or ""
            if not path.lower().startswith("/job/luxembourg"):
                continue
            listed += 1
            title = job["title"].strip()
            if not is_internship(title):
                continue
            found.append({
                "id": f"wd-{company}-{path.rsplit('_', 1)[-1]}",
                "title": title,
                "company": name,
                "city": "Luxembourg",
                "posted": workday_date(job.get("postedOn"), today),
                "url": f"{host}/{site}{path}",
                "group": job_group(title),
            })
        if len(page["jobPostings"]) < 20:
            break
    return found, listed


def collect(get=get_json):
    """Read every source at the same time. One broken source never hides the rest."""
    sources = {"Amazon": lambda: fetch_amazon(get)}
    for company_id, name in SMARTRECRUITERS.items():
        sources[name] = lambda c=company_id, n=name: fetch_smartrecruiters(c, n, get)

    for name in WORKDAY:
        sources[name] = lambda n=name: fetch_workday(n, get)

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
