import os
from pymongo import MongoClient
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
import uuid
from src.utils.logger_utils import get_logger
from dotenv import load_dotenv

load_dotenv()

logger = get_logger(__name__)

class MongoDBService:
    def __init__(self):
        self.uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
        self.db_name = os.environ.get("DB_NAME", "ULTIMEET")
        self.client = MongoClient(self.uri)
        self.db = self.client[self.db_name]
        self.projects_col = self.db[os.environ.get("PROJECTS_COLLECTION", "projects")]
        self.people_col = self.db[os.environ.get("PEOPLE_COLLECTION", "people")]
        self.summary_col = self.db[os.environ.get("PROJECTS_SUMMARY_COLLECTION", "project_summary")]
        self.login_col = self.db[os.environ.get("LOGIN_COLLECTION", "login_credentials")]
        self.access_tokens_col = self.db[os.environ.get("ACCESS_TOKENS_COLLECTION", "access_tokens")]
        self.tasks_col = self.db[os.environ.get("TASKS_COLLECTION", "tasks")]

    def fetch_last_updated_at(self, user_id: str) -> Optional[datetime]:
        """Fetch the last updated timestamp for a user from login credentials"""
        user = self.access_tokens_col.find_one(
            {"user_id": user_id},
            {"_id": 0, "ingested_at": 1}
        )
        if user and "ingested_at" in user:
            return user["ingested_at"]
        return None

    def update_ingestion_timestamp(self, user_id: str, timestamp: datetime) -> None:
        """Update the ingestion timestamp for a user"""
        self.access_tokens_col.update_one(
            {"user_id": user_id},
            {"$set": {"ingested_at": timestamp}},
            upsert=True
        )

    def fetch_user_credentials(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch access tokens for a user (OAuth credentials for Gmail, Slack, Outlook)"""
        return self.access_tokens_col.find_one({"user_id": user_id}, {"_id": 0})

    def upsert_project(self, project: Dict[str, Any]) -> None:
        pname = project.get("project_name")
        if not pname:
            return
        
        # Sanitize data for update
        update_data = project.copy()
        now = datetime.now(timezone.utc)
        update_data["last_updated_at"] = now
        update_data.pop("created_at", None)
        update_data.pop("_id", None)
        
        # If project_id is None/null, remove it to avoid sparse unique index conflicts
        if update_data.get("project_id") is None:
            update_data.pop("project_id", None)
        
        # Perform update
        self.projects_col.update_one(
            {"project_name": pname},
            {
                "$set": update_data, 
                "$setOnInsert": {"created_at": now}
            },
            upsert=True
        )
        logger.info(f"Upserted project to MongoDB: {pname}")
        self._upsert_project_summary(update_data)

    def _upsert_project_summary(self, project: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        summary_doc = {
            "project_id": project.get("project_id"),
            "project_name": project["project_name"],
            "last_updated": now.isoformat(),
            "people_involved": project.get("people_involved", []),
            "summary": project.get("project_summary", project.get("summary", ""))
        }
        self.summary_col.update_one(
            {"project_name": project["project_name"]},
            {
                "$set": summary_doc,
                "$setOnInsert": {"created_at": now.isoformat()}
            },
            upsert=True
        )

    def fetch_projects_summary(self) -> List[Dict[str, Any]]:
        return list(self.summary_col.find({}, {"_id": 0}))

    def upsert_people(self, people_data: List[Any], project_id: str, project_name: str) -> None:
        """Update people with new nested project structure"""
        now = datetime.now(timezone.utc)
        for p in people_data:
            if isinstance(p, str):
                eid = p
                update_fields = {}
            elif isinstance(p, dict):
                eid = p.get("employee_id")
                update_fields = {
                    "employee_name": p.get("employee_name"),
                    "department": p.get("department")
                }
            else:
                continue

            if not eid: continue

            # Clean None values
            update_fields = {k: v for k, v in update_fields.items() if v is not None}

            # Create nested project entry
            project_entry = {
                "project_id": project_id,
                "project_name": project_name,
                "involved_at": now.isoformat()
            }

            update_doc = {
                "$set": update_fields,
                "$setOnInsert": {
                    "employee_id": eid
                },
                "$addToSet": {"projects_involved": project_entry}
            }

            self.people_col.update_one(
                {"employee_id": eid},
                update_doc,
                upsert=True
            )

    def fetch_project_by_name(self, project_name: str) -> Optional[Dict[str, Any]]:
        return self.projects_col.find_one({"project_name": project_name}, {"_id": 0})

    def fetch_projects_by_names(self, project_names: List[str]) -> List[Dict[str, Any]]:
        if not project_names:
            return []
        return list(self.projects_col.find({"project_name": {"$in": project_names}}, {"_id": 0}))

    def upsert_task(self, task: Dict[str, Any]) -> None:
        """Insert or update a task"""
        task_id = task.get("task_id")
        if not task_id:
            task_id = str(uuid.uuid4())
            task["task_id"] = task_id
        
        now = datetime.now(timezone.utc)
        task["assigned_at"] = task.get("assigned_at", now.isoformat())
        
        self.tasks_col.update_one(
            {"task_id": task_id},
            {"$set": task},
            upsert=True
        )
        logger.info(f"Upserted task to MongoDB: {task_id}")

    def fetch_tasks_by_project(self, project_id: str) -> List[Dict[str, Any]]:
        """Fetch all tasks for a specific project"""
        return list(self.tasks_col.find({"project_id": project_id}, {"_id": 0}))

    def fetch_tasks_by_assignee(self, employee_id: str) -> List[Dict[str, Any]]:
        """Fetch all tasks assigned to a specific employee"""
        return list(self.tasks_col.find(
            {"assigned_to.employee_id": employee_id},
            {"_id": 0}
        ))
