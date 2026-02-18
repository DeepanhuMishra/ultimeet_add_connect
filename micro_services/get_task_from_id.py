from pymongo import MongoClient
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
tasks_col = db["tasks"]
projects_col = db["projects"]

def get_task_details(task_id, logger):
    try:
        task = tasks_col.find_one(
            {"task_id": task_id},
            {"_id": 0}
        )

        proj = projects_col.find_one(
            {"project_id": task["project_id"]},
            {"_id": 0}
        )

        task["project_summary"] = proj["summary"] if proj else "Unknown"
        task["project_suggestions"] = proj["suggestions"] if proj and "suggestions" in proj else []
        task["project_name"] = proj["project_name"] if proj else "Unknown"

        if not task:
            return {
                "success": False,
                "message": "Task not found",
                "task": {}
            }, 404

        return {
            "success": True,
            "message": "Task fetched successfully",
            "task": task
        }, 200

    except Exception as e:
        logger.error(f"Error in get_task_details function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "An error occurred while fetching the task",
            "task": {}
        }, 500
