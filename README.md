# ParkLevy — Capstone Web Application Security Lab

Built for Project Reference 02 (Web Application Security Assessment and
Penetration Testing), Tech4Youth Cybersecurity Operations track, ESUT
Agbani ICT HUB.

This is a deliberately-flawed training application, built from scratch,
simulating a motor park levy system with three roles: driver, clerk,
chairman. It runs locally only (127.0.0.1:5001) and was never deployed
publicly.

## How to run this locally

Requirements: Python 3, Flask, Werkzeug

    pip install -r requirements.txt

Run the FIXED (patched) version:

    python3 app.py

Run the VULNERABLE version (for comparison/demonstration only):

    python3 app_v4_before_methodflaw.py

Then open http://127.0.0.1:5001

## Lab/demo accounts (synthetic — not real, local-only)

| Username   | Password        | Role     |
|------------|-----------------|----------|
| chairman1  | Chair#LabOnly1  | chairman |
| clerk1     | Clerk#LabOnly1  | clerk    |
| driver1    | register your own via /register | driver |

To reproduce the privilege-escalation exploit described in the capstone
report: log in as driver1, capture a legitimate chairman role-change
request in Burp Suite, swap the session cookie to driver1's, change the
HTTP method from POST to GET, and resend with role=chairman. See the
full report for screenshots and the exact steps.

## Files

- app.py — fixed/current version
- app_v4_before_methodflaw.py — vulnerable version, kept for before/after comparison
- P02_WebApp_Assessment_Report.pdf — full capstone report

## Important: resetting between versions

Both app.py and app_v4_before_methodflaw.py share the same database
file (parklevy.db). If you test the vulnerable version first and then
switch to the fixed version (or vice versa) in the same folder, any
role changes made during the first test will persist into the second
test. Before switching versions, reset the database for a clean state:

    rm -f parklevy.db

This recreates it fresh (with chairman1 and clerk1 re-seeded) the next
time either script is run.
