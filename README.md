# Internship tracker: Luxembourg and Amsterdam

A website that lists open internships in Luxembourg and Amsterdam, puts cloud and IT roles first, can show only those of 3 weeks or less, and lets you save the ones you like and mark the ones you applied to.

**Live site:** https://lux-internships.vercel.app

## How it works

1. The page (`public/`) asks `/api/jobs` for the list.
2. `api/jobs.py` runs on Vercel only when it's needed (a "serverless function").
3. It calls `tracker.py`, which reads every employer's public job feed at the same time, keeps the internships in the two cities, and opens each advert to find how long the internship lasts and whether an IT role mentions cloud.
4. Vercel keeps the answer for 6 hours, then refreshes it the next time someone visits.

If one employer's feed breaks, the others still show.

Saved and applied marks stay in the visitor's browser. There is no database.

## Run the tests

    python -m unittest discover -s tests -t .

## Add an employer

Find which system publishes its jobs (SmartRecruiters, Workday, Greenhouse or Ashby) and add a line to that list at the top of `tracker.py`.
