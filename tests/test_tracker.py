import unittest
from datetime import date
from tracker import (AMS, LUX, collect, fetch_amazon, fetch_ashby, fetch_greenhouse, fetch_recruitee, fetch_smartrecruiters,
                     fetch_workday, find_length, finish, is_internship, is_it, make_job, tidy, workday_date)


def amazon(**changes):
    return {"title": "Cloud Intern 2027", "posted_date": "September 21, 2026", "id_icims": "1",
            "job_path": "/en/jobs/1/x", "city": "Luxembourg", **changes}


def posting(**changes):
    return {"id": "9", "name": "Internship - Cybersecurity", "releasedDate": "2026-12-01T10:00:00Z",
            "location": {"country": "lu", "city": "Leudelange"}, **changes}


class TrackerTests(unittest.TestCase):
    def test_internship_words(self):
        for title in ("BI Intern", "Stagiaire Front Office", "Internship - Data", "Sales Stagiair",
                      "Afstudeerstage Cloud", "Trader Assistant (Working Student)"):
            self.assertTrue(is_internship(title), title)
        for title in ("Internal Auditor", "International Sales Manager"):
            self.assertFalse(is_internship(title), title)

    def test_it_words(self):
        for title in ("DevOps Internship", "IT Infrastructure Intern", "Data Engineer Internship",
                      "FPGA Internship", "Trainee IT support", "Infrastructure Support Intern",
                      "Stagiair Data Science & Pay Equity"):
            self.assertTrue(is_it(title), title)
        for title in ("Intern Infrastructure Funds", "Make it happen intern", "Audit Trainee"):
            self.assertFalse(is_it(title), title)

    def test_tidy(self):
        for before, after in {
            "INTERNSHIP - IT Infrastructure, Cybersecurity & Project Management":
                "IT Infrastructure, Cybersecurity & Project Management",
            "Internship Wavestone Luxembourg - Cybersecurity": "Cybersecurity",
            "Internship in Information Security Services ": "Internship in Information Security Services",
            "Business Innovation Trainee (m/f/d)": "Business Innovation Trainee",
            "Front Office Intern (M/F/NB)": "Front Office Intern",
            "ING INTERNSHIP - Finance": "Finance",
            "Data Engineer Internship": "Data Engineer Internship",
        }.items():
            self.assertEqual(tidy(before), after)

    def test_amazon_keeps_only_internships_in_the_city(self):
        jobs = fetch_amazon(LUX, lambda url: {"jobs": [
            amazon(), amazon(id_icims="2", city="Berlin"), amazon(id_icims="3", title="Internal Auditor")]})
        self.assertEqual([j["id"] for j in jobs], ["amazon-1"])
        self.assertEqual(jobs[0]["posted"], "2026-09-21")

    def test_amazon_web_services_counts_as_it(self):
        job = amazon(title="Consultant Intern", company_name="AWS EMEA SARL", description="Move customers to the cloud")
        self.assertTrue(fetch_amazon(LUX, lambda url: {"jobs": [job]})[0]["it"])
        self.assertFalse(fetch_amazon(LUX, lambda url: {"jobs": [{**job, "title": "Risk Intern"}]})[0]["it"])

    def test_smartrecruiters_reads_every_page(self):
        def get(url):
            return {"totalFound": 101, "content": [posting(id="a" if "offset=0" in url else "b")]}
        self.assertEqual([j["id"] for j in fetch_smartrecruiters("X", "X", LUX, get)], ["sr-a", "sr-b"])

    def test_smartrecruiters_skips_other_dutch_cities(self):
        def get(url):
            return {"totalFound": 2, "content": [posting(id=c, location={"country": "nl", "city": c})
                                                 for c in ("Amsterdam", "Utrecht")]}
        self.assertEqual([j["city"] for j in fetch_smartrecruiters("X", "X", AMS, get)], ["Amsterdam"])

    def test_workday(self):
        def get(url, body):
            return {"jobPostings": [
                {"title": "Cloud Intern", "externalPath": "/job/Luxembourg/Cloud-Intern_R1", "postedOn": "Posted Today"},
                {"title": "Cloud Intern", "externalPath": "/job/Geneva/Cloud-Intern-Luxembourg_R2"},
                {"title": "Manager", "externalPath": "/job/Luxembourg/Manager_R3"}]}
        jobs = fetch_workday("ING", "ing", "wd3", "S", LUX, get)
        self.assertEqual([j["id"] for j in jobs], ["wd-ing-R1"])
        today = date(2026, 12, 28)
        self.assertEqual(workday_date("Posted 12 Days Ago", today), "2026-12-16")
        self.assertIsNone(workday_date("Posted 30+ Days Ago", today))

    def test_greenhouse_and_ashby(self):
        board = {"jobs": [
            {"id": 1, "title": "Data Intern", "location": {"name": "Amsterdam, Netherlands"}, "absolute_url": "https://x"},
            {"id": 2, "title": "Data Intern", "location": {"name": "London"}, "absolute_url": "https://x"}]}
        self.assertEqual([j["id"] for j in fetch_greenhouse("x", "X", lambda url: board)], ["gh-1"])
        board = {"jobs": [{"id": "1", "title": "Data Intern", "location": "Amsterdam", "jobUrl": "https://x"}]}
        self.assertEqual(len(fetch_ashby("x", "X", lambda url: board)), 1)

    def test_recruitee_skips_the_belgian_province_of_luxembourg(self):
        def offer(key, country):
            return {"id": key, "title": "Cloud internship", "city": "Arlon", "country_code": country,
                    "location": "Luxembourg", "careers_url": "https://x", "published_at": "2026-12-01 10:00:00 UTC"}
        jobs = fetch_recruitee("x", "X", LUX, lambda url: {"offers": [offer(1, "LU"), offer(2, "BE")]})
        self.assertEqual([(j["id"], j["posted"]) for j in jobs], [("rec-1", "2026-12-01")])

    def test_cloud_is_found_in_the_advert(self):
        def check(advert):
            return finish(make_job("1", "IT Intern", "X", LUX, "", None, "", detail="d"), lambda url: advert)["cloud"]
        self.assertTrue(check({"jobPostingInfo": {"jobDescription": "<p>hybrid</p><p>Cloud</p>"}}))
        self.assertTrue(check({"content": "&lt;p&gt;Azure&lt;/p&gt;"}))
        self.assertFalse(check({"jobAd": {"sections": {"companyDescription": {"text": "cloud leader"},
                                                       "jobDescription": {"text": "Excel"}}}}))

    def test_length(self):
        for text, expected in {
            "a minimum 6-month internship": ("6 months", 26.0),
            "Periode: 4 – 6 maanden Uren per week: 40": ("4 to 6 months", 17.3),
            "ein sechsmonatiges Praktikum": ("6 months", 26.0),
            "stage de deux semaines": ("2 weeks", 2),
            "full-time (40 hours/week) for 12 consecutive weeks": ("12 weeks", 12),
            "a program that runs over the course of five days": ("5 days", 0.7),
            "Join our five-day program": ("5 days", 0.7),
        }.items():
            self.assertEqual(find_length(text), expected, text)
        for text in ("internship in the past 8 months", "the recruitment process takes 3 to 4 weeks",
                     "an internship with 3 days in the office", "interns with no more than 24 months of experience"):
            self.assertIsNone(find_length(text), text)

    def test_one_broken_source_does_not_hide_the_others(self):
        def get(url, body=None):
            if "amazon" in url:
                raise TimeoutError
            if "smartrecruiters" in url and "?" in url:
                return {"totalFound": 1, "content": [posting(id=url)]}
            return {"jobPostings": [], "jobs": [], "offers": []}
        result = collect(get)
        self.assertFalse(result["sources"][0]["ok"])
        self.assertTrue(result["jobs"])
        self.assertNotIn("text", result["jobs"][0])


if __name__ == "__main__":
    unittest.main()
