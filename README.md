# 5 Points Lacrosse Attendance Bot

SMS bot for tracking lacrosse practice attendance. Coaches text a photo of a checked paper roster to a dedicated Twilio number. Claude reads the photo and logs attendance to a Google Sheet automatically.

## How it works

1. Coach texts a photo of the attendance roster to the club's Twilio number
2. Bot reads the team name and checkmarks using Claude's vision API
3. Attendance is logged in the Google Sheet (one tab per team, dates as columns, Y/N per player)
4. Coach gets a confirmation text back

## Setup

### Local development

```bash
cd ~/5p-attendance
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python app.py
```

### Environment variables

Copy `.env` and fill in values (see `.env` for keys needed). Never commit `.env` or `credentials.json`.

### Google Sheet format

- One tab per team (tab name = team name exactly as it appears on the printed roster)
- Column A: player names (starting row 2; row 1 is the header row)
- Dates are added automatically as new columns when attendance is logged

### Deploying to Render

1. Push to GitHub (credentials.json and .env are gitignored)
2. Create a new Web Service on Render pointing to the repo
3. Add all environment variables from `.env` as Render environment variables
4. Upload `credentials.json` as a secret file at path `credentials.json`
5. Set the webhook URL in Twilio: `https://your-render-url.onrender.com/sms`

## Session log

### 2026-03-15
- Initial build: Flask server, Claude vision for roster reading, Google Sheets integration
- Twilio SMS number: 412-789-1013 (A2P campaign submitted, pending approval)
- Google Sheet ID: 16X6PG-ECoCLawqAj9nA2oin71G2zAAOS1XLRwZ5UbPI
