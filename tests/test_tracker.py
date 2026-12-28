import unittest
from tracker import collect, fetch_amazon, fetch_smartrecruiters, is_internship, is_tech


def amazon(**changes):
    return {"title": "Cloud Intern 2027", "country_code": "LUX", "posted_date": "September 21, 2026",
            "id_icims": "1", "job_path": "/en/jobs/1/x", "city": "Luxembourg", **changes}


def posting(**changes):
    return {"id": "9", "name": "Internship - Cybersecurity", "releasedDate": "2026-12-01T10:00:00Z",
            "location": {"country": "lu", "city": "Leudelange"}, **changes}


class TrackerTests(unittest.TestCase):
    def test_words(self):
        for title in ("BI Intern", "Stagiaire Front Office", "Internship - Data"):
            self.assertTrue(is_internship(title), title)
        for title in ("Internal Auditor", "International Sales Manager"):
            self.assertFalse(is_internship(title), title)
        self.assertTrue(is_tech("Trainee IT support"))
        self.assertFalse(is_tech("Make it happen intern"))

    def test_amazon_keeps_only_luxembourg_internships(self):
        jobs, _ = fetch_amazon(lambda url: {"jobs": [
            amazon(), amazon(id_icims="2", country_code="DEU"), amazon(id_icims="3", title="Internal Auditor")]})
        self.assertEqual([j["id"] for j in jobs], ["amazon-1"])
        self.assertEqual(jobs[0]["posted"], "2026-09-21")

    def test_smartrecruiters_reads_every_page(self):
        def get(url):
            first = "offset=0" in url
            return {"totalFound": 101, "content": [posting(id="a" if first else "b")]}
        jobs, listed = fetch_smartrecruiters("X", "X", get)
        self.assertEqual([j["id"] for j in jobs], ["sr-a", "sr-b"])
        self.assertEqual(listed, 101)

    def test_one_broken_source_does_not_hide_the_others(self):
        def get(url):
            if "amazon" in url:
                raise TimeoutError
            return {"totalFound": 1, "content": [posting(id=url)]}
        result = collect(get)
        self.assertFalse(result["sources"][0]["ok"])
        self.assertTrue(result["jobs"])


if __name__ == "__main__":
    unittest.main()
