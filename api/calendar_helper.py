import os
import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
WIB = datetime.timezone(datetime.timedelta(hours=7))


def _get_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())

    return build("calendar", "v3", credentials=creds)


def get_upcoming_events_structured(max_results=100, days_ahead=90):
    """Mengembalikan (teks_untuk_gemini, list_event_dict_untuk_ui)."""
    service = _get_service()

    now = datetime.datetime.now(tz=datetime.timezone.utc)
    time_min = now.isoformat()
    time_max = (now + datetime.timedelta(days=days_ahead)).isoformat()

    calendar_list = service.calendarList().list().execute()
    calendars = calendar_list.get("items", [])

    all_events = []
    for cal in calendars:
        cal_id = cal["id"]
        cal_name = cal.get("summary", "Kalender")

        try:
            events_result = (
                service.events()
                .list(
                    calendarId=cal_id,
                    timeMin=time_min,
                    timeMax=time_max,
                    maxResults=max_results,
                    singleEvents=True,
                    orderBy="startTime",
                )
                .execute()
            )
        except Exception:
            continue

        for event in events_result.get("items", []):
            summary = event.get("summary", "Tanpa Judul")
            raw_start = event["start"].get("dateTime")
            raw_date = event["start"].get("date")

            if raw_start:
                dt = datetime.datetime.fromisoformat(
                    raw_start.replace("Z", "+00:00")
                ).astimezone(WIB)
                sort_key = dt.timestamp()
                date_label = dt.strftime("%a, %d %b %Y")
                time_label = dt.strftime("%H:%M WIB")
                text_line = f"- [{cal_name}] {summary} | {dt.strftime('%A, %d %b %Y jam %H:%M WIB')}"
            elif raw_date:
                dt = datetime.datetime.fromisoformat(raw_date).replace(tzinfo=WIB)
                sort_key = dt.timestamp()
                date_label = dt.strftime("%a, %d %b %Y")
                time_label = "Seharian"
                text_line = f"- [{cal_name}] {summary} | {raw_date} (seharian)"
            else:
                continue

            all_events.append((
                sort_key,
                text_line,
                {
                    "title": summary,
                    "calendar": cal_name,
                    "date": date_label,
                    "time": time_label,
                    "month": dt.strftime("%b").upper(),
                    "day": dt.strftime("%d"),
                }
            ))

    all_events.sort(key=lambda x: x[0])

    if not all_events:
        return "Tidak ada jadwal mendatang di Google Calendar.", []

    text_output = "\n".join(item[1] for item in all_events)
    ui_events = [item[2] for item in all_events]
    return text_output, ui_events


def get_upcoming_events(max_results=100, days_ahead=90):
    text_output, _ = get_upcoming_events_structured(max_results, days_ahead)
    return text_output


if __name__ == "__main__":
    print(get_upcoming_events())
