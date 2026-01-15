import os
import asyncio
import uuid
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timezone
from dotenv import load_dotenv
from src.utils.logger_utils import get_logger

# Load environment variables from .env
load_dotenv()

logger = get_logger(__name__)

# Config
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.environ.get("MONGO_DB", "ultimeet_test")

async def seed_data():
    logger.info(f"Seeding data with new schema into database: {MONGO_DB_NAME}")
    client = AsyncIOMotorClient(MONGO_URI)
    db = client[MONGO_DB_NAME]

    # Retrieve collection names from env
    login_col = os.environ.get("LOGIN_COLLECTION", "login_credentials")
    access_tokens_col = os.environ.get("ACCESS_TOKENS_COLLECTION", "access_tokens")
    people_col = os.environ.get("PEOPLE_COLLECTION", "people")
    projects_col = os.environ.get("PROJECTS_COLLECTION", "projects")
    summary_col = os.environ.get("PROJECTS_SUMMARY_COLLECTION", "project_summary")
    tasks_col = os.environ.get("TASKS_COLLECTION", "tasks")

    user_id = "USR-001"
    
    # 1. Login Credentials (username/password only)
    login_doc = {
        "user_id": user_id,
        "user_name": "deepanshu",
        "password": "hashed_password_here",  # In production, use proper hashing
        "created_at": datetime(2025, 1, 1, 9, 0, 0, tzinfo=timezone.utc).isoformat()
    }
    result = await db[login_col].update_one({"user_id": user_id}, {"$set": login_doc}, upsert=True)
    logger.info(f"Login credentials: matched={result.matched_count}, modified={result.modified_count}, upserted={result.upserted_id}")

    # 2. Access Tokens (OAuth credentials)
    access_tokens_doc = {
        "user_id": user_id,
        "gmail": {
            "email": "deepspn18h@gmail.com",
            "access_token": "ya29.a0AfH6SMBEXAMPLE_ACCESS",
            "refresh_token": "1//0gEXAMPLE_REFRESH",
            "expiry": datetime(2025, 2, 1, 10, 0, 0, tzinfo=timezone.utc).isoformat()
        },
        "slack": {
            "user_id": "U07ABCDE1",
            "user_name": "deepanshu",
            "access_token": "xoxb-1234567890-abcdef",
            "team_name": "UltiMeeT"
        },
        "outlook": {
            "email": "deepanshu@outlook.com",
            "access_token": "EwB4A8l6BAEXAMPLE",
            "refresh_token": "OAQABAAAAAEXAMPLE",
            "expiry": datetime(2025, 2, 5, 12, 0, 0, tzinfo=timezone.utc).isoformat()
        }
    }
    result = await db[access_tokens_col].update_one({"user_id": user_id}, {"$set": access_tokens_doc}, upsert=True)
    logger.info(f"Access tokens: matched={result.matched_count}, modified={result.modified_count}, upserted={result.upserted_id}")

    # 3. Project
    project_id = "PRJ-1002"
    project_doc = {
        "project_id": project_id,
        "project_name": "UltiMeeT Analytics",
        "project_type": "engineering",
        "summary": "Analytics dashboard for project health and productivity",
        "people_involved": ["EMP-001", "EMP-003"],
        "departments_involved": ["Engineering", "Data"],
        "project_progress": [
            {
                "progress_id": str(uuid.uuid4()),
                "progress_point": "Analytics requirements finalized",
                "date": "2025-01-10"
            },
            {
                "progress_id": str(uuid.uuid4()),
                "progress_point": "Database schema designed by Rahul",
                "date": "2025-01-15"
            }
        ],
        "suggestions": [
            {
                "suggestion_id": str(uuid.uuid4()),
                "point": "Add task burn-down charts",
                "priority": "High",
                "created_at": datetime(2025, 1, 12, tzinfo=timezone.utc).isoformat()
            },
            {
                "suggestion_id": str(uuid.uuid4()),
                "point": "Integrate real-time notifications",
                "priority": "Medium",
                "created_at": datetime(2025, 1, 14, tzinfo=timezone.utc).isoformat()
            }
        ],
        "created_at": datetime(2025, 1, 5, 9, 0, 0, tzinfo=timezone.utc),
        "last_updated_at": datetime.now(timezone.utc)
    }
    await db[projects_col].update_one({"project_id": project_id}, {"$set": project_doc}, upsert=True)

    # 4. Project Summary
    summary_doc = {
        "project_id": project_id,
        "project_name": "UltiMeeT Analytics",
        "people_involved": ["EMP-001", "EMP-003"],
        "summary": "Analytics dashboard for project health and productivity",
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "created_at": datetime(2025, 1, 5, 9, 0, 0, tzinfo=timezone.utc).isoformat()
    }
    await db[summary_col].update_one({"project_id": project_id}, {"$set": summary_doc}, upsert=True)

    # 5. People
    person_doc = {
        "employee_id": "EMP-003",
        "employee_name": "Rahul Verma",
        "department": "Data",
        "projects_involved": [
            {
                "project_id": project_id,
                "project_name": "UltiMeeT Analytics",
                "involved_at": datetime(2025, 1, 5, tzinfo=timezone.utc).isoformat()
            }
        ]
    }
    await db[people_col].update_one({"employee_id": "EMP-003"}, {"$set": person_doc}, upsert=True)

    # 6. Tasks
    task_doc = {
        "task_id": "TASK-401",
        "task_description": "Design analytics schema",
        "project_id": project_id,
        "assignee": "EMP-003",
        "assigned_to": [
            {
                "employee_id": "EMP-003",
                "employee_priority": "High"
            }
        ],
        "project_priority": "High",
        "status": "In Progress",
        "assigned_at": datetime(2025, 1, 11, tzinfo=timezone.utc).isoformat(),
        "completed_at": ""
    }
    await db[tasks_col].update_one({"task_id": "TASK-401"}, {"$set": task_doc}, upsert=True)

    logger.info("Database successfully seeded with new schema!")
    print("\n✅ Rich dummy data successfully seeded with new schema!")
    print(f"   - Login credentials: {login_col}")
    print(f"   - Access tokens: {access_tokens_col}")
    print(f"   - Projects: {projects_col}")
    print(f"   - Project summaries: {summary_col}")
    print(f"   - People: {people_col}")
    print(f"   - Tasks: {tasks_col}")

if __name__ == "__main__":
    asyncio.run(seed_data())
