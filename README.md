# FixOnce

A hostel maintenance desk that turns several student reports into one repair with a shared timeline. Built with Python, SQLite, and browser JavaScript. The sample hostel and complaints are fictional.

## Run locally

On Windows, double-click **Start FixOnce.cmd**. With Python 3.11 or newer, you can also run `python app.py --open`. The terminal prints the warden key and the local address.

## Two-minute demo

1. Choose **Report an issue**. Select **Block A** and **Plumbing**, enter “Dry taps in east washrooms,” and describe the missing water supply. Save the tracking code.
2. Open **Warden desk** and unlock it. Link the report to the suggested outage. To show the distinction, submit the same wording for Block B and look for the absence of a suggestion.
3. Open the linked repair under **Manage repairs**. Choose **Resolved** and post a note about the fix.
4. Open **Track a report** in a separate tab. Enter the tracking code to see the same repair status and note.

The sample complaints are stamped when the database is created. For a fresh local demo, run `python app.py --db data/fresh-demo.sqlite3 --open` with a new database filename.

## How it works

A **report** is one student’s submission. An **incident** is the repair job. Multiple report rows can reference the same incident ID. When students track their reports, the server looks up the shared incident and displays its timeline.

In `matching.py`, Python checks the block, category, status, and latest report time. An incident is eligible if it is unresolved and received a report in the past 72 hours. A small phrase dictionary maps “no water” and “dry taps” to the same symptom. For unfamiliar symptoms, the matcher compares the fraction of meaningful words shared. The warden sees the reason and decides whether to link the report.

Two different faults in one block can still sound similar. The suggested match is therefore a review step. The current dictionary focuses on English wording.

| File | What to look at |
|---|---|
| `matching.py` | Compare the phrases and word sets in `suggest()`. |
| `store.py` and `schema.sql` | Follow a report from submission to review and updates. |
| `web/app.js` | See how the browser sends a report and renders the tracking timeline. |
| `api/index.py` | See how the hosted version stores SQLite snapshots privately and checks the version before replacing a snapshot. |

## Interview pitch

> When a hostel loses its water supply, several students may report the same fault in different words. FixOnce suggests which reports refer to the same repair. The warden confirms the match, posts one update, and everyone linked to that repair can follow it with a tracking code.

The hosted demo uses a shared warden key and is intended for sample data. On Vercel, configure `FIXONCE_WARDEN_KEY` as a sensitive production variable and connect a private Blob store that provides `BLOB_READ_WRITE_TOKEN`.

## Matching by wing and floor

Students can optionally select a wing and floor. A repair starts at the reported location. Warden desk lets the warden change the affected area when posting an update. A whole-wing repair can match reports from other floors in that wing. A whole-block repair can match other wings in the same block. Older reports retain their tracking codes and use the location details available when they were submitted.
