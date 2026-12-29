"""Collects internships in Luxembourg and Amsterdam from employers' public job feeds.

Standard library only, and nothing here knows about Vercel, so the same file
can run on Azure later.
"""
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

LUX, AMS = "luxembourg", "amsterdam"
PLACES = {
    LUX: {"amazon": "LUX", "country": "lu", "area": re.compile("luxembourg", re.I), "search": "Luxembourg"},
    AMS: {"amazon": "NLD", "country": "nl", "area": re.compile("amsterdam|amstelveen|schiphol|diemen", re.I),
          "search": "Amsterdam intern"},
}

# Employers, grouped by the recruiting system that publishes their jobs.
SMARTRECRUITERS = [  # id in the feed, name, places
    ("Wavestone1", "Wavestone", [LUX]),
    ("ARHS", "ARHS", [LUX]),
    ("SopraSteria1", "Sopra Steria", [LUX, AMS]),
    ("Talan", "Talan", [LUX]),
    ("SQLI1", "SQLI", [LUX, AMS]),
    ("Devoteam", "Devoteam", [LUX, AMS]),
    ("Inetum2", "Inetum", [LUX]),
    ("Bertelsmann-Jobs", "RTL and Bertelsmann", [LUX, AMS]),
    ("KPMGNederland", "KPMG", [AMS]),
    ("AccorHotel", "Accor", [LUX, AMS]),
]
WORKDAY = [  # name, company, server, site, place
    ("Accenture", "accenture", "wd103", "AccentureCareers", LUX),
    ("Accenture", "accenture", "wd103", "AccentureCareers", AMS),
    ("ING", "ing", "wd3", "ICSGBLCOR", LUX),
    ("ING", "ing", "wd3", "ICSNLDGEN", AMS),
    ("Lombard Odier", "lombardodier", "wd3", "Lombard_Odier_Careers", LUX),
    ("PwC", "pwc", "wd3", "Global_Campus_Careers", LUX),
    ("Swiss Life", "swisslife", "wd3", "swiss_life_international_division_career_site", LUX),
    ("Philips", "philips", "wd3", "jobs-and-careers", AMS),
    ("Salesforce", "salesforce", "wd12", "External_Career_Site", AMS),
    ("Equinix", "equinix", "wd1", "External", AMS),
]
GREENHOUSE = [  # id in the feed, name (all Amsterdam)
    ("adyen", "Adyen"), ("databricks", "Databricks"), ("datadog", "Datadog"),
    ("optiverus", "Optiver"), ("imc", "IMC"), ("flowtraders", "Flow Traders"),
    ("jetbrains", "JetBrains"), ("catawiki", "Catawiki"), ("hellofresh", "HelloFresh"),
]
ASHBY = [("mollie", "Mollie")]  # Amsterdam

INTERN = re.compile(r"\b(interns?|internships?|stage|stagiaire|stagiair|afstudeer\w*|meewerkstage|"
                    r"trainee|traineeship|werkstudent|working student|praktikum|praktikant|praktikantin)\b", re.I)
CLOUD = re.compile(r"\b(cloud|aws|azure|gcp|kubernetes|terraform|devops|devsecops|sre|site reliability)\b", re.I)
IT = re.compile(r"\b(software|developer|d[ée]veloppeur|data|technology|informatique|machine learning|"
                r"deep learning|artificial intelligence|business intelligence|web|full.?stack|automation|"
                r"digital engineering|platform engineer\w*|fpga|cyber\w*|security|network|"
                r"systems?|syst[èe]mes?)\b|\b(?-i:IT|AI|IA|ICT|QA|ML)\b", re.I)
# In Luxembourg, "infrastructure" is often a kind of investment fund, not computers.
FINANCE = re.compile(r"\b(funds?|investments?|equity|real estate|assets?)\b", re.I)


def is_internship(title):
    return bool(INTERN.search(title))


def is_it(title):
    if re.search(r"\binfrastructure\b", title, re.I) and not FINANCE.search(title):
        return True
    return bool(CLOUD.search(title) or IT.search(title))


def tidy(title):
    """"INTERNSHIP - IT Infrastructure (m/f/d)" becomes "IT Infrastructure"."""
    title = re.sub(r"\s*\((?:[mfhvwxdon]|nb)(?:/(?:[mfhvwxdon]|nb))+\)", "", title, flags=re.I)
    title = re.sub(r"^(?:ING )?internship\b[^-–:]{0,22}[-–:]\s*", "", title.strip(), flags=re.I)
    title = re.sub(r"\s+", " ", title).strip()
    return title[:1].upper() + title[1:]


def make_job(key, title, company, place, city, posted, url, text="", detail=None):
    """text is the advert if the feed includes it. detail is where to read it if not."""
    return {"id": key, "title": tidy(title), "company": company, "place": place,
            "city": city, "posted": posted, "url": url, "it": is_it(title),
            "text": f"{title} {text}", "detail": detail}


def get_json(url, body=None):
    request = Request(url, data=json.dumps(body).encode() if body else None,
                      headers={"User-Agent": "internship-tracker/2.0",
                               "Accept": "application/json",
                               "Content-Type": "application/json"})
    with urlopen(request, timeout=12) as response:
        return json.load(response)


def fetch_amazon(place, get=get_json):
    query = urlencode({"normalized_country_code[]": PLACES[place]["amazon"],
                       "base_query": "intern", "result_limit": 100})
    found = []
    for job in get("https://www.amazon.jobs/en/search.json?" + query)["jobs"]:
        city = job.get("city") or ""
        if not PLACES[place]["area"].search(city) or not is_internship(job["title"]):
            continue
        try:
            posted = datetime.strptime(job.get("posted_date") or "", "%B %d, %Y").date().isoformat()
        except ValueError:
            posted = None
        text = " ".join(job.get(part) or "" for part in
                        ("description", "basic_qualifications", "preferred_qualifications"))
        item = make_job(f"amazon-{job['id_icims']}", job["title"], "Amazon", place, city, posted,
                        "https://www.amazon.jobs" + job["job_path"], text)
        # At Amazon Web Services, consultants and architects work on customers' cloud setups.
        if (re.search(r"\bAWS\b|Web Services", job.get("company_name") or "")
                and re.search(r"consultant|architect|engineer", job["title"], re.I)):
            item["it"] = True
        found.append(item)
    return found


def fetch_smartrecruiters(company_id, name, place, get=get_json):
    base = f"https://api.smartrecruiters.com/v1/companies/{quote(company_id)}/postings"
    found, offset = [], 0
    while True:
        page = get(f"{base}?" + urlencode({"country": PLACES[place]["country"], "limit": 100, "offset": offset}))
        for job in page["content"]:
            location = job.get("location") or {}
            city = location.get("city") or ""
            contract = (job.get("typeOfEmployment") or {}).get("label") or ""
            if (location.get("country") or "").lower() != PLACES[place]["country"]:
                continue
            if place == AMS and not PLACES[AMS]["area"].search(city):
                continue  # Luxembourg is small enough to keep the whole country
            if not (is_internship(job["name"]) or is_internship(contract)):
                continue
            found.append(make_job(f"sr-{job['id']}", job["name"], name, place, city or place.title(),
                                  (job.get("releasedDate") or "")[:10] or None,
                                  f"https://jobs.smartrecruiters.com/{quote(company_id)}/{job['id']}",
                                  detail=f"{base}/{job['id']}"))
        offset += 100
        if offset >= page["totalFound"] or not page["content"]:
            return found


def workday_date(text, today):
    """Workday says "Posted 12 Days Ago" instead of giving a date."""
    text = (text or "").lower()
    if "today" in text:
        return today.isoformat()
    if "yesterday" in text:
        return (today - timedelta(days=1)).isoformat()
    days = re.search(r"(\d+) days? ago", text)  # "30+ days ago" has no exact date
    return (today - timedelta(days=int(days[1]))).isoformat() if days else None


def fetch_workday(name, company, server, site, place, get=get_json):
    host = f"https://{company}.{server}.myworkdayjobs.com"
    feed = f"{host}/wday/cxs/{company}/{site}"
    today = datetime.now(timezone.utc).date()
    found = []
    for offset in range(0, 100, 20):  # Workday gives 20 at a time, best matches first
        jobs = get(f"{feed}/jobs", {"appliedFacets": {}, "limit": 20, "offset": offset,
                                    "searchText": PLACES[place]["search"]})["jobPostings"]
        for job in jobs:
            path, title = job.get("externalPath") or "", job.get("title") or ""
            where = (path.split("/") + ["", "", ""])[2]  # /job/<place>/<title>_<id>
            if PLACES[place]["area"].search(where) and is_internship(title):
                found.append(make_job(f"wd-{company}-{path.rsplit('_', 1)[-1]}", title, name, place,
                                      place.title(), workday_date(job.get("postedOn"), today),
                                      f"{host}/{site}{path}", detail=feed + path))
        if len(jobs) < 20:
            break
    return found


def fetch_greenhouse(board, name, get=get_json):
    base = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
    return [make_job(f"gh-{job['id']}", job["title"], name, AMS, "Amsterdam",
                     (job.get("first_published") or job.get("updated_at") or "")[:10] or None,
                     job["absolute_url"], detail=f"{base}/{job['id']}")
            for job in get(base)["jobs"]
            if PLACES[AMS]["area"].search(job["location"]["name"] or "") and is_internship(job["title"])]


def fetch_ashby(board, name, get=get_json):
    return [make_job(f"ashby-{job['id']}", job["title"], name, AMS, "Amsterdam",
                     (job.get("publishedAt") or "")[:10] or None, job["jobUrl"],
                     job.get("descriptionPlain") or "")
            for job in get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")["jobs"]
            if PLACES[AMS]["area"].search(job.get("location") or "") and is_internship(job["title"])]


def finish(job, get):
    """Check whether an IT advert mentions cloud, then drop the long text."""
    text, detail = job.pop("text"), job.pop("detail")
    if job["it"] and detail:
        try:
            advert = get(detail)  # leave out the "about our company" part where it is separate
            sections = ((advert.get("jobAd") or {}).get("sections") or {})
            sections.pop("companyDescription", None)
            text += " " + json.dumps(sections or advert.get("jobPostingInfo", {}).get("jobDescription")
                                     or advert.get("content") or "", ensure_ascii=False)
        except Exception as error:
            print(f"advert not read: {job['id']}: {error!r}")
    job["cloud"] = job["it"] and bool(CLOUD.search(re.sub(r"<[^>]+>|\\n", " ", html.unescape(text))))
    return job


def collect(get=get_json):
    """Read every source at the same time. One broken source never hides the rest."""
    sources = [("Amazon", place, lambda p=place: fetch_amazon(p, get)) for place in PLACES]
    sources += [(name, place, lambda i=key, n=name, p=place: fetch_smartrecruiters(i, n, p, get))
                for key, name, places in SMARTRECRUITERS for place in places]
    sources += [(row[0], row[4], lambda r=row: fetch_workday(*r, get)) for row in WORKDAY]
    sources += [(name, AMS, lambda b=board, n=name: fetch_greenhouse(b, n, get)) for board, name in GREENHOUSE]
    sources += [(name, AMS, lambda b=board, n=name: fetch_ashby(b, n, get)) for board, name in ASHBY]

    def read(source):
        name, place, fetch = source
        try:
            return fetch(), {"name": name, "place": place, "ok": True}
        except Exception as error:
            print(f"source failed: {name} {place}: {error!r}")
            return [], {"name": name, "place": place, "ok": False}

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(read, sources))
        unique = {job["id"]: job for found, _ in results for job in found}
        jobs = list(pool.map(lambda job: finish(job, get), unique.values()))
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "jobs": sorted(jobs, key=lambda j: j["posted"] or "", reverse=True),
        "sources": [status for _, status in results],
    }
