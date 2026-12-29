# Luxembourg internship tracker

A website that lists open internships in Luxembourg and lets you mark the ones you saved or applied to.

**Live site:** https://lux-internships.vercel.app

## How it works

1. The page (`public/index.html`) asks `/api/jobs` for the list.
2. `api/jobs.py` runs on Vercel only when it's needed (a "serverless function").
3. It calls `tracker.py`, which reads each employer's public job feed, keeps internships in Luxembourg and sorts them into cloud, infrastructure and security, other IT, and the rest.
4. Vercel keeps the answer for 6 hours, then refreshes it the next time someone visits.

Saved and applied marks stay in the visitor's browser. There is no database.

## Run the tests

    python -m unittest discover -s tests -t .

## Add an employer

If it uses SmartRecruiters, add its feed id to `SMARTRECRUITERS` in `tracker.py`. If it uses Workday, add it to `WORKDAY`.
