# Monthly email report with Google Apps Script

This script reads `data/aggregates/monthly_summary.csv` from the public GitHub repository,
copies it into a Google Sheet and emails you a short comparison of the latest month with the
month before. It runs once a month and never sends the same month twice.

You need a Google account and the repository pushed to GitHub as a **public** repository.
Setup takes about 15 minutes.

## 1. Create the sheet and the script

1. Open <https://sheets.google.com> and create an empty spreadsheet. Name it
   `Hamburg rail report`.
2. In the sheet, click **Extensions → Apps Script**. A new tab opens with a file `Code.gs`.
3. Delete everything in `Code.gs`, paste the full content of
   [`apps_script/Code.gs`](Code.gs) from this repository, and click the save icon.

## 2. Add the settings (Script Properties)

Your email address goes here and never into the code.

1. In the Apps Script editor, click the gear icon **Project Settings** on the left.
2. Scroll to **Script Properties** and click **Add script property** twice:

| Property | Value |
|---|---|
| `CSV_URL` | `https://raw.githubusercontent.com/<your-github-user>/hamburg-rail-delays/main/data/aggregates/monthly_summary.csv` |
| `RECIPIENT_EMAIL` | your own email address |

3. Click **Save script properties**.

Check the URL first: open it in your browser. You should see the CSV text, starting with
`month,planned_stops,...`.

## 3. Send a test email

1. Back in the editor, choose `sendTestEmail` in the function dropdown at the top and click
   **Run**.
2. Google asks for permission the first time. The script needs to read your spreadsheet,
   fetch a URL and send email as you. Choose your account, click **Advanced → Go to project
   (unsafe)** (Google shows this for every personal script that is not published), then
   **Allow**.
3. Check your inbox for an email titled `[TEST] Hamburg rail report 2026-11`, and check that
   the sheet now has a tab `monthly_summary` with 12 rows.

`sendTestEmail` does not set `LAST_SENT_MONTH`, so you can run it as often as you like.

## 4. Turn on the monthly run

1. Choose `setupMonthlyTrigger` in the dropdown and click **Run** once.
2. Click the clock icon **Triggers** on the left. You should see one trigger for
   `runMonthlyReport`, time-driven, monthly on day 5.

Running `setupMonthlyTrigger` again replaces the trigger instead of adding a second one.

## How the safety checks work

| Problem | What the script does |
|---|---|
| A Script Property is missing | Stops with a message naming the property |
| GitHub is down or the URL is wrong | Stops with the HTTP status code |
| The CSV is empty or a column is missing | Stops and names the missing columns |
| The same month was already sent | Logs it and sends nothing |
| Two runs start at the same time | The second one waits up to 30 seconds, then skips |
| Any error | Emails you "Hamburg rail report FAILED" with the error, then fails so the trigger reports it too |

`LAST_SENT_MONTH` is stored in Script Properties after each successful send. Delete it there
if you ever want the latest month sent again.

## Where new data comes from

The script only reports what is in the CSV on GitHub. The dataset gets a new file each month;
to include it, update `last_month` in `config/settings.toml`, then run:

```bash
uv run hamburg-rail ingest
uv run hamburg-rail all
git add data/aggregates docs/analysis_results.md && git commit -m "data: add <month>" && git push
```

On the next trigger run the email for the new month goes out. If nothing was pushed, the
latest month is unchanged and no email is sent.

## Test the email logic without Google

`apps_script/test_code.js` checks the CSV parsing and the email text against the real
`monthly_summary.csv`, and writes `apps_script/sample_email.html` so you can open the email
in a browser:

```bash
node apps_script/test_code.js
```
