import os
from typing import Dict, Any
from src.ingestors.gmail_ingestor import GmailIngestor
from src.ingestors.slack_ingestor import SlackIngestor
from src.ingestors.outlook_ingestor import OutlookIngestor
from src.ingestors.hubspot_ingestor import HubSpotIngestor
from src.utils.logger_utils import get_logger
from dotenv import load_dotenv

load_dotenv()

logger = get_logger(__name__)

class IngestionPipeline:
    def __init__(self, user_id: str):
        self.user_id = user_id
        
        # Initialize services once to share across all ingestors
        from src.services.opensearch_service import OpenSearchService
        from src.services.mongodb_service import MongoDBService
        from src.services.llm_service import LLMService
        
        self.opensearch = OpenSearchService()
        self.mongodb = MongoDBService()
        self.llm = LLMService()
        
        self.gmail = GmailIngestor(user_id, opensearch=self.opensearch, mongodb=self.mongodb, llm=self.llm)
        self.slack = SlackIngestor(user_id, opensearch=self.opensearch, mongodb=self.mongodb, llm=self.llm)
        self.outlook = OutlookIngestor(user_id, opensearch=self.opensearch, mongodb=self.mongodb, llm=self.llm)
#        self.hubspot = HubSpotIngestor(user_id, opensearch=self.opensearch, mongodb=self.mongodb, llm=self.llm)

    def run(self, user_creds: Dict[str, Any]):
        logger.info(f"Triggering pipeline for user: {self.user_id}")
        results = {}
        errors = {}

        # Gmail
        if "gmail" in user_creds:
            logger.info(f"Running Gmail ingestion for {self.user_id}")
            try:
                results["gmail"] = self.gmail.ingest(credentials=user_creds["gmail"])
            except Exception as e:
                logger.error(f"Gmail ingestion failed: {str(e)}", exc_info=True)
                errors["gmail"] = str(e)
                results["gmail"] = None
        
        # Slack
        if "slack" in user_creds:
            logger.info(f"Running Slack ingestion for {self.user_id}")
            try:
                token = user_creds["slack"]
                if isinstance(token, dict): token = token.get("access_token")
                results["slack"] = self.slack.ingest(access_token=token)
            except Exception as e:
                logger.error(f"Slack ingestion failed: {str(e)}", exc_info=True)
                errors["slack"] = str(e)
                results["slack"] = None

        # Outlook
        if "outlook" in user_creds:
            logger.info(f"Running Outlook ingestion for {self.user_id}")
            try:
                results["outlook"] = self.outlook.ingest(credentials=user_creds["outlook"])
            except Exception as e:
                logger.error(f"Outlook ingestion failed: {str(e)}", exc_info=True)
                errors["outlook"] = str(e)
                results["outlook"] = None

#        if "hubspot" in user_creds:
#            logger.info(f"Running HubSpot ingestion for {self.user_id}")
#            try:
#                results["hubspot"] = self.hubspot.ingest(credentials=user_creds["hubspot"])
#            except Exception as e:
#                logger.error(f"HubSpot ingestion failed: {str(e)}", exc_info=True)
#                errors["hubspot"] = str(e)
#                results["hubspot"] = None
#        else:
#            results["hubspot"] = {"status": "skipped", "message": "No credentials found", "items_processed": 0}

        # Add error summary to results
        if errors:
            results["errors"] = errors
            logger.warning(f"Pipeline completed with {len(errors)} error(s): {list(errors.keys())}")
        else:
            logger.info(f"Pipeline completed successfully for all services")

        return results
