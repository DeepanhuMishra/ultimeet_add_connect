from typing import List, Dict, Any
import requests
from datetime import datetime, timezone
from src.ingestors.base_ingestor import BaseIngestor
import os
from src.utils.logger_utils import get_logger

logger = get_logger(__name__)

class HubSpotIngestor(BaseIngestor):
    def fetch_raw_data(self, credentials: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Fetch data from HubSpot (Engagements, Tickets, Contacts).
        """
        access_token = credentials.get("access_token") if isinstance(credentials, dict) else credentials
        refresh_token = credentials.get("refresh_token") if isinstance(credentials, dict) else None

        if not access_token:
            raise ValueError("HubSpot access_token is required")

        base_url = "https://api.hubapi.com"
        
        # Initial attempt
        try:
            return self._fetch_data_with_token(base_url, access_token)
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401 and refresh_token:
                logger.info("HubSpot access token expired, attempting to refresh...")
                new_token = self._refresh_token(refresh_token)
                if new_token:
                    logger.info("HubSpot token refreshed successfully")
                    return self._fetch_data_with_token(base_url, new_token)
            raise e

    def _fetch_data_with_token(self, base_url: str, access_token: str) -> List[Dict[str, Any]]:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        all_data = []

        # 1. Fetch Engagements
        engagements = self._fetch_all(base_url, "/crm/v3/objects/engagements", headers)
        for item in engagements:
            item["_type"] = "engagement"
        all_data.extend(engagements)

        # 2. Fetch Tickets
        tickets = self._fetch_all(base_url, "/crm/v3/objects/tickets", headers)
        for item in tickets:
            item["_type"] = "ticket"
        all_data.extend(tickets)

        # 3. Fetch Contacts
        contacts = self._fetch_all(base_url, "/crm/v3/objects/contacts", headers)
        for item in contacts:
            item["_type"] = "contact"
        all_data.extend(contacts)

        return all_data

    def _refresh_token(self, refresh_token: str) -> str:
        if not refresh_token: return None
        
        client_id = os.environ.get("HUBSPOT_CLIENT_ID")
        client_secret = os.environ.get("HUBSPOT_CLIENT_SECRET")
        
        if not client_id or not client_secret:
            logger.warning("HUBSPOT_CLIENT_ID or HUBSPOT_CLIENT_SECRET not set, cannot refresh token")
            return None

        # HubSpot OAuth token refresh endpoint
        url = "https://api.hubapi.com/oauth/v1/token"
        data = {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
        }
        
        try:
            resp = requests.post(url, data=data)
            resp.raise_for_status()
            token_data = resp.json()
            new_access_token = token_data.get("access_token")
            
            # Note: In a production app, you'd also want to save the new tokens back to MongoDB
            # to avoid refreshing on every single run.
            return new_access_token
        except Exception as e:
            logger.error(f"Error refreshing HubSpot token: {str(e)}")
            return None
    def _fetch_all(self, base_url: str, endpoint: str, headers: Dict[str, str]) -> List[Dict[str, Any]]:
        results = []
        after = None
        
        while True:
            params = {"limit": 100}
            if after:
                params["after"] = after
            
            try:
                response = requests.get(f"{base_url}{endpoint}", headers=headers, params=params)
                response.raise_for_status()
                data = response.json()
                
                results.extend(data.get("results", []))
                
                paging = data.get("paging")
                if not paging or "next" not in paging:
                    break
                
                after = paging["next"]["after"]
            except Exception as e:
                # Log error but don't stop everything? Or raise?
                # For now logging via print/logger would be good but relying on BaseIngestor to catch outer exceptions
                # We'll just break loop on error to avoid infinite loops or partial failures
                # Better to raise so it's caught by BaseIngestor's loop logic?
                # Let's let it propagate for now as it's a critical fetch failure
                raise e
        
        return results

    def normalize_doc(self, raw_doc: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize HubSpot data to standard schema.
        """
        props = raw_doc.get("properties", {})
        doc_type = raw_doc.get("_type", "unknown")
        
        # Extract Timestamp
        # HubSpot dates are usually timestamps in milliseconds or ISO strings
        # We'll look for standard createdate
        created_at_str = props.get("createdate")
        if created_at_str:
            try:
                # It's an ISO string usually
                ts = datetime.fromisoformat(created_at_str.replace("Z", "+00:00")).isoformat()
            except:
                ts = datetime.now(timezone.utc).isoformat()
        else:
            ts = datetime.now(timezone.utc).isoformat()

        # Extract Fields based on type
        sender_name = "Unknown"
        sender_email = ""
        subject = ""
        body = ""

        if doc_type == "contact":
            sender_name = f"{props.get('firstname', '')} {props.get('lastname', '')}".strip() or "Unknown"
            sender_email = props.get("email", "")
            subject = f"Contact: {sender_name}"
            body = f"Email: {sender_email}\nPhone: {props.get('phone', '')}\nCompany: {props.get('company', '')}"
        
        elif doc_type == "ticket":
            sender_name = "HubSpot Ticket"
            subject = f"Ticket: {props.get('subject', 'No Subject')}"
            body = props.get("content", "") or props.get("hs_ticket_priority", "") 
            # Tickets have varying fields based on pipeline, sticking to basics
        
        elif doc_type == "engagement":
            # Engagements are complex (notes, calls, emails)
            # We'll try to get generic info
            # Usually 'hs_note_body' for notes, etc.
            sender_name = "HubSpot Engagement"
            subject = "Engagement"
            # Try to find some body content
            body = props.get("hs_note_body") or props.get("hs_internal_meeting_notes") or props.get("hs_call_body") or str(props)

        return {
            "mail_id": raw_doc.get("id"), # Using ID as mail_id
            "user_id": self.user_id,
            "media_type": "hubspot",
            "timestamp": ts,
            "sender_name": sender_name,
            "sender_email": sender_email,
            "subject_or_channel": subject,
            "conversation_body": body,
            "raw": raw_doc
        }
