import base64
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import List, Dict, Any
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from src.ingestors.base_ingestor import BaseIngestor
from dotenv import load_dotenv

load_dotenv()

class GmailIngestor(BaseIngestor):
    def fetch_raw_data(self, credentials: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Fetch Gmail emails from the last 1 hour.
        Expected credentials format: {access_token, refresh_token, client_id, client_secret, email}
        """
        import os
        creds = Credentials(
            token=credentials["access_token"],
            refresh_token=credentials.get("refresh_token"),
            token_uri="https://oauth2.googleapis.com/token",
            client_id=credentials.get("client_id") or os.environ.get("GMAIL_CLIENT_ID"),
            client_secret=credentials.get("client_secret") or os.environ.get("GMAIL_CLIENT_SECRET")
        )

        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        result = service.users().messages().list(
            userId="me",
            q="newer_than:1h",
            maxResults=200
        ).execute()

        messages = result.get("messages", []) or []
        raw_mails = []

        for m in messages:
            msg = service.users().messages().get(
                userId="me", id=m["id"], format="full"
            ).execute()
            raw_mails.append(msg)
        
        return raw_mails

    def normalize_doc(self, raw_doc: Dict[str, Any]) -> Dict[str, Any]:
        headers_list = raw_doc.get("payload", {}).get("headers", []) or []
        headers = {h.get("name", ""): h.get("value", "") for h in headers_list}

        subject = headers.get("Subject", headers.get("subject", ""))
        from_raw = headers.get("From", headers.get("from", ""))
        sender_name, sender_email = parseaddr(from_raw)

        internal_ms = raw_doc.get("internalDate")
        ts = (
            datetime.fromtimestamp(int(internal_ms) / 1000, tz=timezone.utc)
            if internal_ms
            else datetime.now(timezone.utc)
        ).isoformat()

        body = self._extract_body(raw_doc.get("payload", {}) or {})

        return {
            "mail_id": raw_doc["id"],
            "user_id": self.user_id,
            "media_type": "gmail",
            "timestamp": ts,
            "sender_name": sender_name or sender_email or from_raw,
            "sender_email": sender_email or "",
            "subject_or_channel": subject,
            "conversation_body": body,
            "raw": raw_doc
        }

    def _extract_body(self, payload: Dict[str, Any]) -> str:
        def walk_parts(part: Dict[str, Any]) -> str:
            mime = part.get("mimeType", "")
            body = part.get("body", {}) or {}

            if mime == "text/plain" and body.get("data"):
                try:
                    return base64.urlsafe_b64decode(body["data"]).decode("utf-8", errors="ignore")
                except Exception:
                    return ""

            for sub in part.get("parts", []) or []:
                got = walk_parts(sub)
                if got: return got
            return ""

        return walk_parts(payload) or ""
