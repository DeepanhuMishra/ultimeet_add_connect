from typing import List, Dict, Any
import requests
from datetime import datetime, timezone, timedelta
from src.ingestors.base_ingestor import BaseIngestor
import os
from src.utils.logger_utils import get_logger
from dotenv import load_dotenv

load_dotenv()
logger = get_logger(__name__)

class HubSpotIngestor(BaseIngestor):

    def fetch_raw_data(self, credentials: Dict[str, Any]) -> List[Dict[str, Any]]:
        access_token = credentials.get("access_token")
        refresh_token = credentials.get("refresh_token")

        if not access_token:
            raise ValueError("HubSpot access_token is required")

        base_url = "https://api.hubapi.com"

        try:
            return self._fetch_data_with_token(base_url, access_token)
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401 and refresh_token:
                logger.info("HubSpot token expired, refreshing...")
                new_token = self._refresh_token(refresh_token)
                if new_token:
                    return self._fetch_data_with_token(base_url, new_token)
            raise e

    def _fetch_data_with_token(self, base_url: str, access_token: str) -> List[Dict[str, Any]]:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        one_hour_ago_ms = int(
            (datetime.now(timezone.utc) - timedelta(hours=1)).timestamp() * 1000
        )

        all_data = []

        objects = {
            "contact": "/crm/v3/objects/contacts",
            "company": "/crm/v3/objects/companies",
            "deal": "/crm/v3/objects/deals",
            "ticket": "/crm/v3/objects/tickets",
            "task": "/crm/v3/objects/tasks",
        }

        for obj_type, endpoint in objects.items():
            items = self._fetch_all_recent(
                base_url, endpoint, headers, one_hour_ago_ms
            )
            for item in items:
                item["_type"] = obj_type
            all_data.extend(items)

        logger.info(f"HubSpot fetched {len(all_data)} items (last 1 hour)")
        return all_data

    def _fetch_all_recent(
        self,
        base_url: str,
        endpoint: str,
        headers: Dict[str, str],
        min_modified_ms: int
    ) -> List[Dict[str, Any]]:

        results = []
        after = None

        while True:
            params = {"limit": 100}
            if after:
                params["after"] = after

            response = requests.get(
                f"{base_url}{endpoint}",
                headers=headers,
                params=params
            )
            response.raise_for_status()
            data = response.json()

            for item in data.get("results", []):
                props = item.get("properties", {})
                modified = props.get("hs_lastmodifieddate")

                if modified and int(modified) >= min_modified_ms:
                    results.append(item)

            paging = data.get("paging")
            if not paging or "next" not in paging:
                break

            after = paging["next"]["after"]

        return results

    def _refresh_token(self, refresh_token: str) -> str:
        client_id = os.getenv("HUBSPOT_CLIENT_ID")
        client_secret = os.getenv("HUBSPOT_CLIENT_SECRET")

        if not client_id or not client_secret:
            logger.error("HubSpot client credentials missing")
            return None

        url = "https://api.hubapi.com/oauth/v1/token"
        data = {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
        }

        resp = requests.post(url, data=data)
        resp.raise_for_status()
        return resp.json().get("access_token")

    def normalize_doc(self, raw_doc: Dict[str, Any]) -> Dict[str, Any]:
        props = raw_doc.get("properties", {})
        doc_type = raw_doc.get("_type", "unknown")

        ts = self._parse_hubspot_timestamp(
            props.get("createdate") or props.get("hs_lastmodifieddate")
        )

        sender_name = "HubSpot"
        sender_email = ""
        subject = doc_type.capitalize()
        body = ""

        if doc_type == "contact":
            sender_name = f"{props.get('firstname','')} {props.get('lastname','')}".strip()
            sender_email = props.get("email", "")
            body = f"Email: {sender_email}\nPhone: {props.get('phone','')}"

        elif doc_type == "company":
            subject = f"Company: {props.get('name','')}"
            body = f"Domain: {props.get('domain','')}"

        elif doc_type == "deal":
            subject = f"Deal: {props.get('dealname','')}"
            body = f"Amount: {props.get('amount','')}"

        elif doc_type == "ticket":
            subject = f"Ticket: {props.get('subject','')}"
            body = props.get("content","")

        elif doc_type == "task":
            subject = f"Task: {props.get('hs_task_subject','')}"
            body = props.get("hs_task_body","")

        return {
            "mail_id": raw_doc.get("id"),
            "user_id": self.user_id,
            "media_type": "hubspot",
            "timestamp": ts,
            "sender_name": sender_name or "Unknown",
            "sender_email": sender_email,
            "subject_or_channel": subject,
            "conversation_body": body,
            "raw": raw_doc
        }

    def _parse_hubspot_timestamp(self, value):
        try:
            if isinstance(value, str):
                return datetime.fromisoformat(
                    value.replace("Z", "+00:00")
                ).isoformat()
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(
                    int(value) / 1000, timezone.utc
                ).isoformat()
        except Exception:
            pass

        return datetime.now(timezone.utc).isoformat()
