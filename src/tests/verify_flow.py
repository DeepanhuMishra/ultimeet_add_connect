import os
import sys
from unittest.mock import MagicMock, patch

# Add src to path
sys.path.append(os.getcwd())

from src.pipeline import IngestionPipeline

def verify_pipeline_with_mock():
    print("🚀 Starting Rich Pipeline Verification with Mock Data...")
    
    user_id = "USR-001"
    creds = {
        "gmail": {"access_token": "mock_at", "email": "test@gmail.com"},
        "slack": "xoxp-mock-token",
        "outlook": "mock_graph_token"
    }

    # Mock services to avoid external calls
    with patch('src.services.opensearch_service.OpenSearchService.bulk_ingest') as mock_os, \
         patch('src.services.mongodb_service.MongoDBService.upsert_project') as mock_mongo_proj, \
         patch('src.services.mongodb_service.MongoDBService.upsert_people') as mock_mongo_people, \
         patch('src.services.mongodb_service.MongoDBService.fetch_projects_summary', return_value=[]), \
         patch('src.services.llm_service.LLMService.route_projects', return_value=["UltiMeeT Analytics"]), \
         patch('src.services.llm_service.LLMService.analyze_batch', return_value={
             "updated_existing_projects": [{
                 "project_name": "UltiMeeT Analytics",
                 "project_id": "PRJ-1002",
                 "project_progress": [{"progress_point": "New point", "date": "2025-12-30"}]
             }],
             "new_projects": [],
             "ignored_mails": []
         }), \
         patch('src.ingestors.gmail_ingestor.GmailIngestor.fetch_raw_data', return_value=[{"id": "msg1", "internalDate": "1735560000000", "payload": {}}]), \
         patch('src.ingestors.slack_ingestor.SlackIngestor.fetch_raw_data', return_value=[{"ts": "123456.789", "text": "hello"}]), \
         patch('src.ingestors.outlook_ingestor.OutlookIngestor.fetch_raw_data', return_value=[{"id": "out1", "subject": "test"}]):

        pipeline = IngestionPipeline(user_id=user_id)
        results = pipeline.run(creds)
        
        print("\n📊 Verification Results:")
        print(f"Gmail: {results.get('gmail')}")
        print(f"Slack: {results.get('slack')}")
        print(f"Outlook: {results.get('outlook')}")
        
        assert mock_os.called, "OpenSearch service should have been called"
        assert mock_mongo_proj.called, "MongoDB service (projects) should have been called"
        print("\n✅ Verification SUCCESS: Rich data flow correctly triggered and handled.")

if __name__ == "__main__":
    try:
        os.environ["OPENAI_API_KEY"] = "mock-key"
        verify_pipeline_with_mock()
    except Exception as e:
        print(f"\n❌ Verification FAILED: {str(e)}")
        sys.exit(1)
