import os
import json
import base64
import requests
from datetime import date
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client
import gspread
from google.oauth2.service_account import Credentials
import anthropic
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

TWILIO_ACCOUNT_SID = os.environ['TWILIO_ACCOUNT_SID']
TWILIO_AUTH_TOKEN = os.environ['TWILIO_AUTH_TOKEN']
ANTHROPIC_API_KEY = os.environ['ANTHROPIC_API_KEY']
GOOGLE_SHEET_ID = os.environ['GOOGLE_SHEET_ID']

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
creds = Credentials.from_service_account_file('credentials.json', scopes=SCOPES)
gc = gspread.authorize(creds)
anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def get_rosters(sheet):
    """Return dict of {team_name: [player names]} from all tabs.
    Sheet structure: row 1 = headers (col A empty, then player names), col A = dates."""
    rosters = {}
    for worksheet in sheet.worksheets():
        values = worksheet.get_all_values()
        if not values or not values[0]:
            continue
        # Player names are in row 1, starting from column B (index 1)
        players = [name.strip() for name in values[0][1:] if name.strip()]
        rosters[worksheet.title] = players
    return rosters


def extract_attendance(image_url, rosters):
    """Send image to Claude, return {team, present, confidence}."""
    response = requests.get(image_url, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN))
    image_data = base64.standard_b64encode(response.content).decode('utf-8')
    content_type = response.headers.get('Content-Type', 'image/jpeg')

    roster_context = "\n".join(
        f"{team}: {', '.join(players)}" for team, players in rosters.items()
    )

    prompt = f"""You are reading a photo of a lacrosse attendance roster. The known teams and players are:

{roster_context}

From the photo:
1. Identify the team name — match it exactly to one of the team names listed above.
2. Identify which players have a checkmark, X, circle, or any mark indicating they were present.

Return ONLY a JSON object in this format:
{{
  "team": "exact team name from the list",
  "present": ["Player Name 1", "Player Name 2"],
  "confidence": "high" or "low"
}}

Use exact player names from the roster list above. If the photo is unclear, set confidence to "low" and do your best."""

    message = anthropic_client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": content_type,
                        "data": image_data,
                    }
                },
                {
                    "type": "text",
                    "text": prompt
                }
            ]
        }]
    )

    text = message.content[0].text.strip()
    if text.startswith('```'):
        text = text.split('```')[1]
        if text.startswith('json'):
            text = text[4:]
    return json.loads(text.strip())


def update_sheet(team_name, present_players, rosters, sheet):
    """Write Y/N into the correct team tab.
    Sheet structure: row 1 = player names (cols), col A = dates (rows)."""
    try:
        worksheet = sheet.worksheet(team_name)
    except gspread.WorksheetNotFound:
        return False, f"Team '{team_name}' not found in spreadsheet."

    all_values = worksheet.get_all_values()
    if not all_values:
        return False, "Worksheet is empty."

    # Find today's date row — col A has dates like "Sun 03/15"
    today = date.today().strftime('%m/%d')  # e.g. "03/15"
    date_row = None
    for i, row in enumerate(all_values):
        if row and today in row[0]:
            date_row = i + 1  # 1-indexed
            break

    if date_row is None:
        return False, f"No row found for today ({today}). Is today a scheduled practice?"

    # Player names are in row 1, starting at column B
    header_row = all_values[0]
    present_lower = [p.lower() for p in present_players]
    roster = rosters[team_name]

    for j, player in enumerate(roster):
        col = j + 2  # column B onward (1-indexed)
        worksheet.update_cell(date_row, col, 'Y' if player.lower() in present_lower else 'N')

    present_count = sum(1 for p in roster if p.lower() in present_lower)
    absent_count = len(roster) - present_count
    return True, f"{team_name} — {present_count} present, {absent_count} absent."


@app.route('/sms', methods=['POST'])
def sms_reply():
    num_media = int(request.form.get('NumMedia', 0))
    resp = MessagingResponse()

    if num_media == 0:
        resp.message("Please send a photo of the attendance roster.")
        return str(resp)

    try:
        media_url = request.form.get('MediaUrl0')
        sheet = gc.open_by_key(GOOGLE_SHEET_ID)
        rosters = get_rosters(sheet)

        if not rosters:
            resp.message("Could not read the spreadsheet. Contact Kate.")
            return str(resp)

        result = extract_attendance(media_url, rosters)
        team = result.get('team', '').strip()
        present = result.get('present', [])
        confidence = result.get('confidence', 'high')

        if not team:
            resp.message("Could not identify the team from the photo. Please retake and resend.")
            return str(resp)

        success, message = update_sheet(team, present, rosters, sheet)

        if success:
            suffix = " (photo was unclear — please double-check)" if confidence == 'low' else ""
            resp.message(f"✓ Attendance logged: {message}{suffix}")
        else:
            resp.message(f"Error: {message}")

    except Exception as e:
        print(f"Error: {e}")
        resp.message("Something went wrong. Please try again or contact Kate.")

    return str(resp)


if __name__ == '__main__':
    app.run(debug=True)
