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

def people(user_id):
    try:
        # 1. Fetch tasks where user is involved
        tasks_cursor = tasks_col.find(
            {
                "$or": [
                    {"assignee": user_id},
                    {"assigned_to.employee_id": user_id}
                ]
            },
            {
                "_id": 0,
                "task_id": 1,
                "project_id": 1,
                "assignee": 1,
                "assigned_to": 1
            }
        )

        tasks = list(tasks_cursor)

        if not tasks:
            return {
                "success": False,
                "message": "No tasks found for this user",
                "people": []
            }, 404

        consolidated_people = []

        for task in tasks:
            task_people = set()

            # Add assignee
            if task.get("assignee"):
                task_people.add(task["assignee"])

            # Add assigned_to employees
            for emp in task.get("assigned_to", []):
                emp_id = emp.get("employee_id")
                if emp_id:
                    task_people.add(emp_id)

            # Remove the input user_id (optional, usually desired)
            task_people.discard(user_id)

            for person_id in task_people:
                consolidated_people.append({
                    "employee_id": person_id,
                    "task_id": task.get("task_id"),
                    "project_id": task.get("project_id"),
                    "assignee": task.get("assignee")
                })

        if not consolidated_people:
            return {
                "success": False,
                "message": "No other people found for user's tasks",
                "people": []
            }, 404

        return {
            "success": True,
            "message": "People fetched successfully",
            "people": consolidated_people
        }, 200

    except Exception as e:
        logger.error(f"Error in get_people function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch people due to internal error",
            "people": []
        }, 500