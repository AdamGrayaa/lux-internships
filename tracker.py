"""Collects internships in Luxembourg and Amsterdam from employers' public job feeds.

Standard library only, and nothing here knows about Vercel, so the same file
can run on Azure later.
"""
import html
import json
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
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
    ("schubergphilis", "Schuberg Philis"), ("workwize", "Workwize"),
]
ASHBY = [("mollie", "Mollie")]  # Amsterdam
RECRUITEE = [  # careers site, name, place
    ("careers.nsigroup.eu", "NSI", LUX),
    ("truefullstaq.recruitee.com", "TrueFullstaq", AMS),
    ("solvinity.recruitee.com", "Solvinity", AMS),
    ("xebiacareers.recruitee.com", "Xebia", AMS),
    ("rewire.recruitee.com", "Rewire", AMS),
    ("simvia.recruitee.com", "Simvia", AMS),
]

INTERN = re.compile(r"\b(interns?|internships?|stage|stagiaire|stagiair|afstudeer\w*|meewerkstage|"
                    r"trainee|traineeship|werkstudent|working student|praktikum|praktikant|praktikantin|"
                    # short programmes and work experience, which are often not called internships
                    r"kickstarter|futurefocus|launchpad|(?:insight|spring|discovery) (?:days?|weeks?|program\w*)|"
                    r"job shadowing|work experience|snuffelstage|meeloop\w*)\b", re.I)
CLOUD = re.compile(r"\b(cloud|aws|azure|gcp|kubernetes|terraform|devops|devsecops|sre|site reliability)\b", re.I)
IT = re.compile(r"\b(software|developer|d[ée]veloppeur|data|technology|informatique|machine learning|"
                r"deep learning|artificial intelligence|business intelligence|web|tech|full.?stack|automation|"
                r"digital engineering|platform engineer\w*|fpga|cyber\w*|security|network|"
                r"systems?|syst[èe]mes?)\b|\b(?-i:IT|AI|IA|ICT|QA|ML)\b", re.I)
# In Luxembourg, "infrastructure" is often a kind of investment fund, not computers.
FINANCE = re.compile(r"\b(funds?|investments?|equity|real estate|assets?)\b", re.I)

# How long an internship lasts, in the four languages the adverts use.
NUMBERS = {word: number for number, words in {
    1: "one un une een ein", 2: "two deux twee zwei", 3: "three trois drie drei", 4: "four quatre vier",
    5: "five cinq vijf fünf", 6: "six zes sechs", 7: "seven", 8: "eight huit acht", 9: "nine neuf negen neun",
    10: "ten dix tien zehn", 12: "twelve douze twaalf zwölf"}.items() for word in words.split()}
NUMBER = r"(\d{1,2}|" + "|".join(NUMBERS) + ")"
LENGTH = re.compile(
    rf"(?<![\w.,]){NUMBER}(?:\s*(?:[-–/]|to|or|and|à|ou|tot|of|bis|oder)\s*{NUMBER})?\s*\+?[\s-]*"
    r"(?:(?:consecutive|full|calendar)[\s-]+)?"
    r"(?:(days?|jours?|dagen|tage)|(weeks?|semaines?|weken|wochen?)|(months?|mois|maand(?:en)?|monate?n?|monatige[snr]?))\b", re.I)
# Words nearby that show a length is about the internship, and words that show it is not.
ABOUT_STAY = re.compile(r"intern|stage|stagiair|praktikum|trainee|period|duration|dur[ée]e|duur|looptijd|dauer|availab|"
                        r"beschikbaar|disponible|commit|minimum|minimaal|at least|full.?time|contract|program", re.I)
NOT_STAY = re.compile(r"\bago\b|\bpast\b|within|re-?apply|cool.?off|process|notice|respon|holiday|leave|vacation|"
                      r"experience|every|probation", re.I)


def find_length(text):
    """Return ("6 months", 26.0), the length as text and its shortest version in weeks, or None."""
    for match in LENGTH.finditer(text):
        low, high, day, week, month = match.groups()
        before, after = text[max(0, match.start() - 60):match.start()], text[match.end():match.end() + 35]
        if day and not before.endswith("over the course of ") and not re.match(r"[\s,-]*(?:\w+[\s-]+){0,3}(?:program|event|course|internship|stage)", after, re.I):
            continue  # "3 days in the office" is not a length
        if NOT_STAY.search(before[-30:] + " | " + after[:28]) or not ABOUT_STAY.search(before + " | " + after):
            continue
        low, high = (NUMBERS.get(n.lower()) or int(n) if n else None for n in (low, high))
        if not low or (high and high <= low):
            continue
        unit = "day" if day else "week" if week else "month"
        count = f"{low} to {high}" if high else str(low)
        return (f"{count} {unit}{'' if count == '1' else 's'}",
                round(low * {"day": 1 / 7, "week": 1, "month": 52 / 12}[unit], 1))
    return None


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


WORKDAY_TURNS = threading.Semaphore(4)  # Workday refuses more than a few requests at once


def get_json(url, body=None):
    request = Request(url, data=json.dumps(body).encode() if body else None,
                      headers={"User-Agent": "internship-tracker/2.0",
                               "Accept": "application/json",
                               "Content-Type": "application/json"})
    turn = WORKDAY_TURNS if ".myworkdayjobs.com/" in url else nullcontext()
    for wait in (1, 3, 6, None):
        try:
            with turn, urlopen(request, timeout=12) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code != 429 or wait is None:
                raise
            error.close()
        # Too many requests. Wait a little, each request for a different time,
        # so they don't all come back together.
        time.sleep(wait * random.uniform(1, 2))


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


def fetch_recruitee(site, name, place, get=get_json):
    return [make_job(f"rec-{job['id']}", job["title"], name, place, job.get("city") or place.title(),
                     (job.get("published_at") or "")[:10] or None, job["careers_url"],
                     f"{job.get('description') or ''} {job.get('requirements') or ''}")
            for job in get(f"https://{site}/api/offers/")["offers"]
            if (job.get("country_code") or "").lower() == PLACES[place]["country"]
            and (place == LUX or PLACES[place]["area"].search(job.get("location") or job.get("city") or ""))
            and is_internship(job["title"])]


def finish(job, get):
    """Read the advert for its length and any mention of cloud, then drop the long text."""
    text, detail = job.pop("text"), job.pop("detail")
    if detail:
        try:
            advert = get(detail)  # leave out the "about our company" part where it is separate
            sections = ((advert.get("jobAd") or {}).get("sections") or {})
            sections.pop("companyDescription", None)
            text += " " + json.dumps(sections or advert.get("jobPostingInfo", {}).get("jobDescription")
                                     or advert.get("content") or "", ensure_ascii=False)
        except Exception as error:
            print(f"advert not read: {job['id']}: {error!r}")
    text = html.unescape(html.unescape(text))  # some feeds escape the advert twice
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|\\n", " ", text))
    job["cloud"] = job["it"] and bool(CLOUD.search(text))
    job["length"], job["weeks"] = find_length(f"internship {job['title']}") or find_length(text) or (None, None)
    return job


def collect(get=get_json):
    """Read every source at the same time. One broken source never hides the rest."""
    sources = [("Amazon", place, lambda p=place: fetch_amazon(p, get)) for place in PLACES]
    sources += [(name, place, lambda i=key, n=name, p=place: fetch_smartrecruiters(i, n, p, get))
                for key, name, places in SMARTRECRUITERS for place in places]
    sources += [(row[0], row[4], lambda r=row: fetch_workday(*r, get)) for row in WORKDAY]
    sources += [(name, AMS, lambda b=board, n=name: fetch_greenhouse(b, n, get)) for board, name in GREENHOUSE]
    sources += [(name, AMS, lambda b=board, n=name: fetch_ashby(b, n, get)) for board, name in ASHBY]
    sources += [(row[1], row[2], lambda r=row: fetch_recruitee(*r, get)) for row in RECRUITEE]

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
