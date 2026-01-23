from pymongo import MongoClient
import os
import dotenv
from flask import request
from ..src.utils.logger_utils import get_logger

logger = get_logger(__name__)

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("MONGODB_DB")]
tasks_col = db["tasks"]

def tasks(user_id):
    try:
        tasks_cursor = tasks_col.find(
            {
                "$and": [
                    {
                        "$or": [
                            {"assignee": user_id},
                            {"assigned_to.employee_id": user_id}
                        ]
                    },
                    {"status": "In Progress"}
                ]
            },
            {
                "_id": 0,
                "task_description": 1,
                "project_priority": 1,
                "project_id": 1
            }
        )

        tasks = list(tasks_cursor)

        if not tasks:
            return {
                "success": False,
                "message": "No in-progress tasks found for this user",
                "tasks": []
            }, 404

        return {
            "success": True,
            "message": "Tasks fetched successfully",
            "tasks": tasks
        }, 200

    except Exception as e:
        logger.error(f"Error in get_tasks function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch tasks due to internal error",
            "tasks": []
        }, 500