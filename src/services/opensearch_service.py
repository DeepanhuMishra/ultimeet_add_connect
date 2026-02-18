import os
from opensearchpy import OpenSearch
from opensearchpy.connection import RequestsHttpConnection
from requests_aws4auth import AWS4Auth
from typing import List, Dict, Any
from src.utils.logger_utils import get_logger
from dotenv import load_dotenv

load_dotenv()

logger = get_logger(__name__)

class OpenSearchService:
    """
    OpenSearch service for connecting to AWS OpenSearch instance.
    Uses AWS4Auth for authentication with AWS credentials.
    """
    
    def __init__(self):
        # AWS Credentials
        self.aws_access_key = os.environ.get("AWS_OPENSEARCH_ACCESS_KEY")
        self.aws_secret_key = os.environ.get("AWS_OPENSEARCH_SECRET_KEY")
        self.aws_session_token = os.environ.get("AWS_OPENSEARCH_SESSION_TOKEN")  # Optional for temporary credentials
        
        # AWS OpenSearch Configuration
        self.region = os.environ.get("AWS_OPENSEARCH_REGION", "ap-south-1")
        self.service = "es"
        self.host = os.environ.get("AWS_OPENSEARCH_HOST")
        self.port = int(os.environ.get("AWS_OPENSEARCH_PORT", 443))
        self.index_name = os.environ.get("OPENSEARCH_INDEX", "conversations")
        
        # Validate required credentials
        if not self.aws_access_key or not self.aws_secret_key:
            raise ValueError("AWS_OPENSEARCH_ACCESS_KEY and AWS_OPENSEARCH_SECRET_KEY must be set in environment variables")
        
        if not self.host:
            raise ValueError("AWS_OPENSEARCH_HOST must be set in environment variables")
        
        # Create AWS4Auth instance
        self.awsauth = AWS4Auth(
            self.aws_access_key,
            self.aws_secret_key,
            self.region,
            self.service,
            session_token=self.aws_session_token
        )
        
        # Initialize OpenSearch client
        self.client = OpenSearch(
            hosts=[{"host": self.host, "port": self.port}],
            http_auth=self.awsauth,
            use_ssl=True,
            verify_certs=True,
            http_compress=True,
            timeout=30,
            connection_class=RequestsHttpConnection
        )
        
        logger.info(f"OpenSearch client initialized for host: {self.host}")
    
    def ensure_index(self):
        """
        Create the index if it doesn't exist with the appropriate mapping.
        """
        mapping = {
            "settings": {
                "number_of_shards": 1,
                "number_of_replicas": 1
            },
            "mappings": {
                "properties": {
                    "user_id": {"type": "keyword"},
                    "media_type": {"type": "keyword"},
                    "timestamp": {"type": "date"},
                    "sender_name": {"type": "keyword"},
                    "subject_or_channel": {"type": "text"},
                    "conversation_body": {"type": "text"},
                    "raw": {"type": "object", "enabled": False}
                }
            }
        }
        
        try:
            if not self.client.indices.exists(index=self.index_name):
                self.client.indices.create(index=self.index_name, body=mapping)
                logger.info(f"Created index: {self.index_name}")
            else:
                logger.info(f"Index already exists: {self.index_name}")
        except Exception as e:
            logger.error(f"Error ensuring index: {str(e)}")
            raise
    
    def bulk_ingest(self, docs: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Bulk ingest documents into OpenSearch.
        
        Args:
            docs: List of documents to ingest
            
        Returns:
            Dictionary with ingestion statistics
        """
        if not docs:
            logger.info("No documents to ingest to OpenSearch")
            return {"ingested": 0, "errors": False}
        
        bulk_body = []
        for doc in docs:
            # Try to extract a unique ID from the document
            doc_id = doc.get("mail_id") or doc.get("id") or doc.get("ts")
            action = {"index": {"_index": self.index_name}}
            if doc_id:
                action["index"]["_id"] = str(doc_id)
            
            bulk_body.append(action)
            bulk_body.append(doc)
        
        try:
            response = self.client.bulk(body=bulk_body, refresh=True)
            ingested_count = len(docs)
            has_errors = response.get("errors", False)
            
            if has_errors:
                logger.warning(f"Bulk ingestion completed with errors. Ingested: {ingested_count}")
            else:
                logger.info(f"Successfully ingested {ingested_count} documents to OpenSearch")
            
            return {
                "ingested": ingested_count,
                "errors": has_errors
            }
        except Exception as e:
            logger.error(f"Error during bulk ingestion: {str(e)}")
            raise
    
    def search(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute a search query on the OpenSearch index.
        
        Args:
            query: OpenSearch query DSL
            
        Returns:
            Search results
        """
        try:
            response = self.client.search(index=self.index_name, body=query)
            logger.info(f"Search executed successfully. Found {response['hits']['total']['value']} results")
            return response
        except Exception as e:
            logger.error(f"Error during search: {str(e)}")
            raise
    
    def close(self):
        """
        Close the OpenSearch client connection.
        """
        if self.client:
            self.client.close()
            logger.info("OpenSearch client connection closed")
