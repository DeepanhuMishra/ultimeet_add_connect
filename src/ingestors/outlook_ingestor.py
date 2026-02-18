import requests
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any
from src.ingestors.base_ingestor import BaseIngestor
from dotenv import load_dotenv

load_dotenv()

class OutlookIngestor(BaseIngestor):
    def fetch_raw_data(self, credentials: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Fetch Outlook emails from the last 1 hour.
        Expected credentials: {access_token, refresh_token, email, ...}
        """
        access_token = credentials.get("access_token")
        refresh_token = credentials.get("refresh_token")
        
        # Initial attempt
        results = self._fetch_messages(access_token)
        
        # If unauthorized/empty (simple check), try refresh
        # Note: A real implementation checks for 401 specifically. 
        # Here we proactively refresh if we suspect issues or if 401 happens (simulated by empty/fail).
        # For robustness, let's try to simple fetch, if it fails, refresh.
        
        if results is None: 
            new_token = self._refresh_token(refresh_token)
            if new_token:
               results = self._fetch_messages(new_token)
        
        return results or []

    def _fetch_messages(self, access_token: str) -> List[Dict[str, Any]]:
        if not access_token: return None
        
        headers = {"Authorization": f"Bearer {access_token}"}
        one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
        # Microsoft Graph expects ISO 8601; ensure 'Z' for UTC
        filter_ts = one_hour_ago.isoformat().replace("+00:00", "Z")

        params = {
            "$filter": f"receivedDateTime ge {filter_ts}",
            "$orderby": "receivedDateTime desc",
            "$top": "200",
        }

        try:
            resp = requests.get("https://graph.microsoft.com/v1.0/me/messages", headers=headers, params=params)
            if resp.status_code == 401:
                return None # Signal need for refresh
            resp.raise_for_status()
            data = resp.json()
            print("This is the fetched data - \n",data)
            return data.get("value", [])
        except Exception as e:
            return None

    def _refresh_token(self, refresh_token: str) -> str:
        if not refresh_token: return None
        
        import os
        client_id = os.environ.get("OUTLOOK_CLIENT_ID")
        client_secret = os.environ.get("OUTLOOK_CLIENT_SECRET")
        
        data = {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        
        try:
            # Use specific Microsoft common token endpoint
            resp = requests.post("https://login.microsoftonline.com/common/oauth2/v2.0/token", data=data)
            resp.raise_for_status()
            return resp.json().get("access_token")
        except Exception:
            return None

    def normalize_doc(self, raw_doc: Dict[str, Any]) -> Dict[str, Any]:
        print("Entered Normalize Doc")
        sender = raw_doc.get("from", {}).get("emailAddress", {})
        name = sender.get("name", "")
        address = sender.get("address", "")
        from_raw = f"{name} <{address}>" if name and address else (address or name or "")
        
        body = raw_doc.get("body", {}).get("content", "")
        received_ts = raw_doc.get("receivedDateTime") or datetime.now(timezone.utc).isoformat()

        return {
            "mail_id": raw_doc.get("id"),
            "user_id": self.user_id,
            "media_type": "outlook",
            "timestamp": received_ts,
            "sender_name": name or address or from_raw,
            "sender_email": address or "",
            "subject_or_channel": raw_doc.get("subject", ""),
            "conversation_body": body,
            "raw": raw_doc
        }
