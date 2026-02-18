from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import os
import requests
import time
from src.services.opensearch_service import OpenSearchService
from src.services.mongodb_service import MongoDBService
from src.services.llm_service import LLMService
from src.utils.logger_utils import get_logger
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

logger = get_logger(__name__)
client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
access_tokens_col = db["access_tokens"]

class BaseIngestor(ABC):
    def __init__(self, user_id: str, opensearch=None, mongodb=None, llm=None):
        self.user_id = user_id
        self.opensearch = opensearch or OpenSearchService()
        self.mongodb = mongodb or MongoDBService()
        self.llm = llm or LLMService()
        self.HUBSPOT_BASE_URL = os.getenv("HUBSPOT_BASE_URL")

    @abstractmethod
    def fetch_raw_data(self, **kwargs) -> List[Dict[str, Any]]:
        """Fetch data from the source (Gmail, Slack, Outlook)"""
        pass

    @abstractmethod
    def normalize_doc(self, raw_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize raw doc to standard schema"""
        pass

    def ingest(self, batch_size: int = 5, **kwargs):
        logger.info(f"Starting ingestion for {self.__class__.__name__}")
        
        try:
            # 1. Fetch
            raw_data = self.fetch_raw_data(**kwargs)
            if not raw_data:
                logger.info(f"No new data fetched for {self.__class__.__name__}")
                return {"status": "success", "message": "No new data", "items_processed": 0}
            
            logger.info(f"Fetched {len(raw_data)} items from {self.__class__.__name__}")

            # 2. Normalize
            normalized_data = [self.normalize_doc(doc) for doc in raw_data]

            # 3. Index in OpenSearch
            try:
                os_result = self.opensearch.bulk_ingest(normalized_data)
                logger.info(f"OpenSearch Ingest Status: {os_result}")
            except Exception as e:
                logger.error(f"OpenSearch ingestion failed, continuing with MongoDB: {str(e)}")

            # 4. Analyze and store in MongoDB
            return self._process_batches(normalized_data, batch_size)
            
        except Exception as e:
            logger.error(f"Critical error in {self.__class__.__name__}: {str(e)}", exc_info=True)
            return {
                "status": "error",
                "message": str(e),
                "items_processed": 0
            }

    def refresh_hubspot_access_token(self, refresh_token):
        payload = {
            "grant_type": "refresh_token",
            "client_id": os.environ["HUBSPOT_CLIENT_ID"],
            "client_secret": os.environ["HUBSPOT_CLIENT_SECRET"],
            "refresh_token": refresh_token
        }

        response = requests.post("https://api.hubapi.com/oauth/v1/token", data=payload)
        response.raise_for_status()

        data = response.json()

        return {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token", refresh_token),
            "expires_at": int(time.time()) + data["expires_in"]
        }

    def hubspot_post_with_refresh(self, url, payload, user_id, mongodb):
        """
        mongodb is expected to expose a pymongo collection:
        mongodb.users (or adjust collection name)
        """

        # Fetch credentials
        user_doc = access_tokens_col.find_one(
            {"user_id": user_id},
            {"hubspot": 1}
        )

        if not user_doc or "hubspot" not in user_doc:
            raise Exception("HubSpot credentials not found for user")

        hubspot_creds = user_doc["hubspot"]
        access_token = hubspot_creds["access_token"]
        refresh_token = hubspot_creds["refresh_token"]

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        response = requests.post(url, json=payload, headers=headers)

        # 🔁 Token expired → refresh + retry once
        if response.status_code == 401:
            new_tokens = self.refresh_hubspot_access_token(refresh_token)

            # ✅ DIRECT MongoDB update
            access_tokens_col.update_one(
                {"user_id": user_id},
                {
                    "$set": {
                        "hubspot.access_token": new_tokens["access_token"],
                        "hubspot.refresh_token": new_tokens["refresh_token"],
                        "hubspot.expires_at": new_tokens["expires_at"],
                        "hubspot.updated_at": int(time.time())
                    }
                }
            )

            headers["Authorization"] = f"Bearer {new_tokens['access_token']}"
            response = requests.post(url, json=payload, headers=headers)

        response.raise_for_status()
        return response.json()

    def create_hubspot_task(self, task, user_id):
        url = "https://api.hubapi.com/crm/v3/objects/tasks"

        access_token = self.mongodb.fetch_user_credentials(user_id).get("hubspot", {}).get("access_token")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        priority_map = {
            "High": "HIGH",
            "Medium": "MEDIUM",
            "Low": "LOW"
        }

        payload = {
            "properties": {
                "hs_task_subject": task["task_description"],
                "hs_task_body": (
                    f"Project ID: {task['project_id']}\n"
                    f"Assignee: {task['assignee']}\n\n"
                    f"{task['task_description']}"
                ),
                "hs_task_priority": priority_map.get(
                    task.get("employee_priority"), "LOW"
                ),
                # MUST be integer milliseconds
                "hs_timestamp": int(time.time() * 1000)
            }
        }

        return self.hubspot_post_with_refresh(
            url=url,
            payload=payload,
            user_id=user_id,
            mongodb=self.mongodb
        )


    def _process_batches(self, normalized_data: List[Dict[str, Any]], batch_size: int):
        for i in range(0, len(normalized_data), batch_size):
            batch = normalized_data[i : i + batch_size]
            
            try:
                # Routing - Legacy uses project summaries for routing
                summaries = self.mongodb.fetch_projects_summary()
                project_names = self.llm.route_projects(batch, summaries)
                
                # Fetch details
                existing_projects = self.mongodb.fetch_projects_by_names(project_names)
                
                # Analyze - Legacy two-stage analysis
                llm_result = self.llm.analyze_batch(batch, existing_projects)
                
                # Apply - Legacy application logic
                self._apply_updates(llm_result)
            except Exception as e:
                logger.error(f"Batch processing failed for batch {i//batch_size + 1}: {str(e)}", exc_info=True)
                # Continue with next batch even if this one fails
                continue
        
        return {
            "status": "success",
            "message": f"Processed {len(normalized_data)} items",
            "items_processed": len(normalized_data)
        }

    def _apply_updates(self, result: Dict[str, Any]):
        import uuid
        tasks = []
        projects = []
        # Handle existing project updates
        for upd in result.get("updated_existing_projects", []):
            print("New Project - ",upd)
            pname = upd.get("project_name", "").strip()
            if not pname: continue
            
            existing = self.mongodb.fetch_project_by_name(pname) or {
                "project_id": upd.get("project_id") or str(uuid.uuid4()),
                "project_name": pname,
                "project_type": upd.get("project_type", "other"),
                "summary": "",
                "people_involved": [],
                "departments_involved": [],
                "project_progress": [],
                "suggestions": []
            }

            if upd.get("tasks"):
                for task in upd["tasks"]:
                    task_doc = {
                        "assigned_at": datetime.now(timezone.utc).isoformat(),
                        "project_id": existing["project_id"],
                        "task_description": task.get("task_description", ""),
                        "assigned_to": task.get("assigned_to", []),
                        "assignee": task.get("assignee", ""),
                        "due_date": task.get("due_date", ""),
                        "project_priority": "",
                        "status": "In Progress"
                    }
                    tasks.append(task_doc)
                projects.append(existing)


            # Update according to new schema
            if upd.get("updated_summary"):
                existing["summary"] = upd["updated_summary"]
            
            if upd.get("project_type"):
                existing["project_type"] = upd["project_type"]
            
            if upd.get("updated_people"):
                existing["people_involved"] = list(set(existing.get("people_involved", []) + upd["updated_people"]))
            
            if upd.get("updated_departments"):
                existing["departments_involved"] = list(set(existing.get("departments_involved", []) + upd.get("updated_departments", [])))

            if upd.get("updated_ai_suggestions"):
                for sug in upd["updated_ai_suggestions"]:
                    suggestions_entry = {
                       "suggestion_id": str(uuid.uuid4()), 
                       "point": sug.get("point", sug) if isinstance(sug, dict) else sug, 
                       "priority": sug.get("priority", "Medium") if isinstance(sug, dict) else "Medium",
                       "created_at": datetime.now(timezone.utc).isoformat()}
                    existing["suggestions"].append(suggestions_entry)

            # Handle progress logs with IDs
            if upd.get("new_progress_logs"):
                for log in upd["new_progress_logs"]:
                    progress_entry = {
                        "progress_id": str(uuid.uuid4()),
                        "progress_point": log.get("progress_point", log) if isinstance(log, dict) else log,
                        "date": log.get("date", "") if isinstance(log, dict) else ""
                    }
                    existing["project_progress"].append(progress_entry)
            
            # Handle suggestions with IDs
            if upd.get("new_suggestions"):
                for sug in upd["new_suggestions"]:
                    suggestion_entry = {
                        "suggestion_id": str(uuid.uuid4()),
                        "point": sug.get("point", sug) if isinstance(sug, dict) else sug,
                        "priority": sug.get("priority", "Medium") if isinstance(sug, dict) else "Medium",
                        "created_at": datetime.now(timezone.utc).isoformat()
                    }
                    existing["suggestions"].append(suggestion_entry)
            
            self.mongodb.upsert_project(existing)
            self.mongodb.upsert_people(existing.get("people_involved", []), existing["project_id"], pname)

        # Handle new projects
        for npj in result.get("new_projects", []):
            pname = npj.get("project_name", "").strip()
            if not pname: continue
            
            project_id = str(uuid.uuid4())
            
            # Process progress logs with IDs
            progress_logs = []
            for log in npj.get("project_progress", []):
                progress_entry = {
                    "progress_id": str(uuid.uuid4()),
                    "progress_point": log.get("progress_point", log) if isinstance(log, dict) else log,
                    "date": log.get("date", "") if isinstance(log, dict) else ""
                }
                progress_logs.append(progress_entry)
            
            # Process suggestions with IDs
            suggestions = []
            for sug in npj.get("ai_suggestions", []):
                suggestion_entry = {
                    "suggestion_id": str(uuid.uuid4()),
                    "point": sug.get("point", sug) if isinstance(sug, dict) else sug,
                    "priority": sug.get("priority", "Medium") if isinstance(sug, dict) else "Medium",
                    "created_at": datetime.now(timezone.utc).isoformat()
                }
                suggestions.append(suggestion_entry)
            
            project_doc = {
                "project_id": project_id,
                "project_type": npj.get("project_type", "other"),
                "project_name": pname,
                "summary": npj.get("summary", ""),
                "people_involved": npj.get("people_involved", []),
                "departments_involved": npj.get("departments_involved", []),
                "project_progress": progress_logs,
                "suggestions": suggestions
            }

            if npj.get("tasks"):
                for task in npj["tasks"]:
                    task_doc = {
                        "assigned_at": datetime.now(timezone.utc).isoformat(),
                        "project_id": project_id,
                        "task_description": task.get("task_description", ""),
                        "assigned_to": task.get("assigned_to", []),
                        "assignee": task.get("assignee", ""),
                        "due_date": task.get("due_date", ""),
                        "project_priority": "",
                        "status": "In Progress"
                    }
                    tasks.append(task_doc)
                projects.append(project_doc)

            self.mongodb.upsert_project(project_doc)
            self.mongodb.upsert_people(project_doc.get("people_involved", []), project_id, pname)

        tasks_with_priority = self.llm.prioritize_tasks(projects, tasks)
        for task in tasks:
            try:
                task["task_id"] = (self.create_hubspot_task(task, self.user_id)).get("id", str(uuid.uuid4()))
            except Exception as e:
                print(f"Error creating HubSpot task: {e}")
            self.mongodb.upsert_task(task)
