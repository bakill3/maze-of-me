"""Google login and data collection: profile, calendar, YouTube, contacts, tasks and (optionally) Gmail.

Only what the game uses is stored: names and titles, never email addresses or
message bodies.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import Config
from utils.logs import describe

log = logging.getLogger(__name__)

BASE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/contacts.readonly",
    "https://www.googleapis.com/auth/tasks.readonly",
]
GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"


class GoogleCollector:
    def __init__(self, include_gmail: bool | None = None, token_path: Path | None = None):
        self.include_gmail = Config.GOOGLE_ENABLE_GMAIL if include_gmail is None else include_gmail
        self.token_path = token_path or Config.TOKENS_DIR / "google.json"
        self.creds: Credentials | None = None

    @property
    def scopes(self) -> list[str]:
        return BASE_SCOPES + ([GMAIL_SCOPE] if self.include_gmail else [])

    @staticmethod
    def is_configured() -> bool:
        return Config.GOOGLE_CLIENT_SECRETS_FILE.exists()

    def load_saved(self) -> bool:
        """Use a saved login if it's still valid (refreshing it if needed)."""
        if not self.token_path.exists():
            return False
        try:
            creds = Credentials.from_authorized_user_file(str(self.token_path))
            if not creds.has_scopes(self.scopes):
                return False
            if not creds.valid:
                if not creds.refresh_token:
                    return False
                creds.refresh(Request())
        except (RefreshError, ValueError, OSError) as exc:
            log.info("Saved Google login unusable: %s", describe(exc))
            return False
        self.creds = creds
        self._save_token()
        return True

    def login(self) -> None:
        """Open the browser for Google's consent screen and wait for the result."""
        flow = InstalledAppFlow.from_client_secrets_file(
            str(Config.GOOGLE_CLIENT_SECRETS_FILE), scopes=self.scopes
        )
        self.creds = flow.run_local_server(
            host=Config.OAUTH_HOST,
            port=Config.OAUTH_PORT,
            open_browser=True,
            authorization_prompt_message="If the browser didn't open, visit: {url}",
            success_message="Done. You can close this tab and go back to the maze.",
            timeout_seconds=300,
            access_type="offline",
            prompt="consent",
        )
        if not self.creds:
            raise RuntimeError("Google login timed out.")
        self._save_token()

    def _save_token(self) -> None:
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(self.creds.to_json(), encoding="utf-8")

    # ------------------------------------------------------------------ fetching
    def _service(self, name: str, version: str):
        return build(name, version, credentials=self.creds, cache_discovery=False)

    def _safe(self, label: str, fn, default):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - one failing API shouldn't block the others
            log.warning("Google %s fetch failed: %s", label, describe(exc))
            return default

    def _profile(self) -> dict:
        info = self._service("oauth2", "v2").userinfo().get().execute()
        return {"name": info.get("name", ""), "given_name": info.get("given_name", ""),
                "picture": info.get("picture", "")}

    def _events(self, start: datetime, end: datetime, limit: int) -> list[dict]:
        items = (
            self._service("calendar", "v3").events()
            .list(calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(),
                  maxResults=limit, singleEvents=True, orderBy="startTime")
            .execute().get("items", [])
        )
        return [
            {"summary": ev.get("summary", ""),
             "start": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date", "")}
            for ev in items if ev.get("summary")
        ]

    def _calendar(self) -> list[dict]:
        now = datetime.now(UTC)
        return self._events(now, now + timedelta(days=30), 30)

    def _calendar_past(self) -> list[dict]:
        """The last 30 days, oldest first (we keep the most recent 30)."""
        now = datetime.now(UTC)
        return self._events(now - timedelta(days=30), now, 100)[-30:]

    def _liked_videos(self) -> list[dict]:
        items = (
            self._service("youtube", "v3").videos()
            .list(part="snippet", myRating="like", maxResults=25)
            .execute().get("items", [])
        )
        return [{"title": v["snippet"].get("title", ""),
                 "channel": v["snippet"].get("channelTitle", "")} for v in items]

    def _subscriptions(self) -> list[str]:
        items = (
            self._service("youtube", "v3").subscriptions()
            .list(part="snippet", mine=True, maxResults=25, order="relevance")
            .execute().get("items", [])
        )
        return [s["snippet"].get("title", "") for s in items]

    def _contacts(self) -> list[dict]:
        rows = (
            self._service("people", "v1").people().connections()
            .list(resourceName="people/me", pageSize=50, personFields="names,birthdays",
                  sortOrder="LAST_MODIFIED_DESCENDING")
            .execute().get("connections", [])
        )
        out = []
        for c in rows:
            names = c.get("names") or [{}]
            name = names[0].get("displayName", "")
            if not name:
                continue
            bday = ((c.get("birthdays") or [{}])[0]).get("date", {})
            out.append({"name": name, "birthday": {"month": bday.get("month"),
                                                   "day": bday.get("day")} if bday else None})
        return out

    def _tasks(self) -> list[str]:
        svc = self._service("tasks", "v1")
        titles = []
        for tl in svc.tasklists().list(maxResults=5).execute().get("items", []):
            tasks = svc.tasks().list(tasklist=tl["id"], maxResults=20,
                                     showCompleted=False).execute().get("items", [])
            titles += [t.get("title", "") for t in tasks]
        return [t for t in titles if t.strip()][:20]

    def _gmail_subjects(self) -> list[str]:
        svc = self._service("gmail", "v1")
        msgs = svc.users().messages().list(
            userId="me", maxResults=10, q="category:primary in:inbox"
        ).execute().get("messages", [])
        subjects = []
        for m in msgs:
            meta = svc.users().messages().get(
                userId="me", id=m["id"], format="metadata", metadataHeaders=["Subject"]
            ).execute()
            for h in meta.get("payload", {}).get("headers", []):
                if h.get("name") == "Subject" and h.get("value"):
                    subjects.append(h["value"])
        return subjects

    def fetch(self) -> dict:
        if not self.creds:
            raise RuntimeError("Log in first.")
        return {
            "profile": self._safe("profile", self._profile, {}),
            "calendar_events": self._safe("calendar", self._calendar, []),
            "calendar_past": self._safe("past calendar", self._calendar_past, []),
            "liked_videos": self._safe("YouTube likes", self._liked_videos, []),
            "youtube_channels": self._safe("YouTube subscriptions", self._subscriptions, []),
            "contacts": self._safe("contacts", self._contacts, []),
            "tasks": self._safe("tasks", self._tasks, []),
            "gmail_subjects": (self._safe("Gmail", self._gmail_subjects, [])
                               if self.include_gmail else []),
            "fetched_at": datetime.now(UTC).isoformat(),
        }
