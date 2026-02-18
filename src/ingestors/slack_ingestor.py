import requests
import time
from datetime import datetime, timezone
from typing import List, Dict, Any
from src.ingestors.base_ingestor import BaseIngestor
from dotenv import load_dotenv

load_dotenv()

class SlackIngestor(BaseIngestor):
    def ingest(self, batch_size: int = 5, **kwargs):
        from src.utils.logger_utils import get_logger
        logger = get_logger(__name__)
        
        logger.info(f"Starting ingestion for SlackIngestor (Grouped for OpenSearch)")
        
        try:
            # 1. Fetch
            raw_data = self.fetch_raw_data(**kwargs)
            if not raw_data:
                logger.info(f"No new Slack data fetched")
                return {"status": "success", "message": "No new data", "items_processed": 0}
            
            logger.info(f"Fetched {len(raw_data)} items from SlackIngestor")

            # 2. Normalize individual messages
            normalized_data = [self.normalize_doc(doc) for doc in raw_data]

            # 3. Group and Index in OpenSearch
            try:
                grouped_docs = self._prepare_grouped_docs(normalized_data)
                os_result = self.opensearch.bulk_ingest(grouped_docs)
                logger.info(f"OpenSearch Grouped Ingest Status: {os_result}")
            except Exception as e:
                logger.error(f"OpenSearch ingestion failed for grouped Slack data: {str(e)}")

            # 4. Analyze and store in MongoDB (using individual messages)
            return self._process_batches(normalized_data, batch_size)
            
        except Exception as e:
            logger.error(f"Critical error in SlackIngestor: {str(e)}", exc_info=True)
            return {
                "status": "error",
                "message": str(e),
                "items_processed": 0
            }

    def _prepare_grouped_docs(self, normalized_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Group normalized messages by channel specifically for this ingestion cycle.
        """
        from collections import defaultdict
        channel_groups = defaultdict(list)
        
        for doc in normalized_data:
            channel_id = doc['raw'].get('channel_id')
            channel_groups[channel_id].append(doc)
            
        grouped_docs = []
        for channel_id, messages in channel_groups.items():
            # Sort messages by timestamp
            messages.sort(key=lambda x: x['timestamp'])
            
            latest_msg = messages[-1]
            channel_name = latest_msg['subject_or_channel']
            
            # Combine bodies with metadata
            combined_body = ""
            for msg in messages:
                # Extract time from ISO timestamp for cleaner digest
                try:
                    time_part = msg['timestamp'].split('T')[1][:5]
                except:
                    time_part = msg['timestamp'][:10]
                
                name = msg.get('sender_name') or "Unknown"
                text = msg.get('conversation_body') or ""
                combined_body += f"[{time_part}] {name}: {text}\n"

            # Create a unique ID for this channel + cycle
            # Using channel_id + latest_ts should be unique enough per cycle
            group_id = f"slack_{channel_id}_{latest_msg['raw'].get('ts')}"
            
            grouped_doc = {
                "id": group_id,
                "user_id": self.user_id,
                "media_type": "slack",
                "timestamp": latest_msg['timestamp'],
                "sender_name": "Slack Aggregator",
                "sender_email": f"{channel_id}@slack.com",
                "subject_or_channel": channel_name,
                "conversation_body": combined_body.strip(),
                "raw": {
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "message_count": len(messages),
                    "cycle_timestamp": datetime.now(timezone.utc).isoformat()
                }
            }
            grouped_docs.append(grouped_doc)
            
        return grouped_docs

    def fetch_raw_data(self, access_token: str) -> List[Dict[str, Any]]:
        """
        Fetch Slack messages from all conversations in the last 1 hour.
        """
        self.access_token = access_token
        conversations = self._get_all_conversations()
        all_messages = []

        for conv in conversations:
            messages = self._get_channel_messages(conv['id'], last_hours=1)
            for msg in messages:
                msg['channel_id'] = conv['id']
                msg['channel_name'] = conv.get('name', conv['id'])
                all_messages.append(msg)
        
        return all_messages

    def normalize_doc(self, raw_doc: Dict[str, Any]) -> Dict[str, Any]:
        # Convert Slack timestamp (ts) to ISO format
        timestamp = ""
        if raw_doc.get('ts'):
            try:
                ts_float = float(raw_doc['ts'])
                timestamp = datetime.fromtimestamp(ts_float, tz=timezone.utc).isoformat()
            except (ValueError, TypeError):
                timestamp = datetime.now(timezone.utc).isoformat()
        else:
            timestamp = datetime.now(timezone.utc).isoformat()

        return {
            "id": raw_doc.get('ts'),
            "user_id": self.user_id,
            "media_type": "slack",
            "timestamp": timestamp,
            "sender_name": raw_doc.get('user_name') or raw_doc.get('user') or "",
            "subject_or_channel": raw_doc.get('channel_name') or "",
            "conversation_body": raw_doc.get('text') or "",
            "raw": raw_doc
        }

    def _slack_api_call(self, endpoint, params=None):
        url = f"https://slack.com/api/{endpoint}"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        response = requests.get(url, params=params, headers=headers)
        return response.json()

    def _get_all_conversations(self):
        conversations = []
        cursor = None
        while True:
            params = {'types': 'public_channel,private_channel,mpim,im', 'limit': 200}
            if cursor: params['cursor'] = cursor
            data = self._slack_api_call('conversations.list', params)
            conversations.extend(data.get('channels', []))
            cursor = data.get('response_metadata', {}).get('next_cursor')
            if not cursor: break
        return conversations

    def _get_channel_messages(self, channel_id, last_hours=1):
        cutoff_ts = time.time() - (last_hours * 3600)
        messages = []
        cursor = None
        while True:
            params = {"channel": channel_id, "limit": 200, "oldest": str(cutoff_ts)}
            if cursor: params["cursor"] = cursor
            data = self._slack_api_call("conversations.history", params)
            messages.extend(data.get("messages", []))
            cursor = data.get("response_metadata", {}).get("next_cursor")
            if not cursor: break
        return messages
