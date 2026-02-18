from pymongo import MongoClient
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
tasks_col = db["tasks"]
projects_col = db["projects"]
creds_col = db["login_credentials"]
def mindmap(user_id, logger):
    try:
        # 1. Get projects of the user
        projects_cursor = projects_col.find(
            {"people_involved": user_id},
            {"_id": 0}
        )

        projects = list(projects_cursor)

        if not projects:
            return {
                "success": False,
                "message": "No projects found for this user",
                "data": []
            }, 404

        mind_map = []

        for project in projects:
            project_id = project.get("project_id")

            # 2. Get top 3 tasks for this project
            task_pipeline = [
                {"$match": {
                    "project_id": project_id,
                    "status": "In Progress"
                }},
                {"$unwind": "$assigned_to"},
                {
                    "$addFields": {
                        "priority_score": {
                            "$switch": {
                                "branches": [
                                    {"case": {"$eq": ["$assigned_to.employee_priority", "High"]}, "then": 3},
                                    {"case": {"$eq": ["$assigned_to.employee_priority", "Medium"]}, "then": 2},
                                    {"case": {"$eq": ["$assigned_to.employee_priority", "Low"]}, "then": 1}
                                ],
                                "default": 0
                            }
                        }
                    }
                },
                {"$sort": {"priority_score": -1}},
                {"$limit": 3},
                {
                    "$project": {
                        "_id": 0,
                        "task_id": 1,
                        "task_description": 1,
                        "status": 1,
                        "employee_priority": "$assigned_to.employee_priority"
                    }
                }
            ]

            top_tasks = list(tasks_col.aggregate(task_pipeline))
            people_involved = project.get("people_involved", [])
            employee_name = []
            # Optionally, enrich people_involved with user names from creds collection
            for person in people_involved:
                creds_cursor = creds_col.find_one(
                    {"user_id": person},
                    {"_id": 0, "user_name": 1}
                )

                try:
                    employee_name.append(creds_cursor.get("user_name"))
                except:
                    employee_name.append(person)

            mind_map.append({
                "project_id": project_id,
                "project_name": project.get("project_name"),
                "people_involved": employee_name,
                "top_tasks": top_tasks
            })

        return {
            "success": True,
            "message": "Mind map data fetched successfully",
            "data": mind_map
        }, 200

    except Exception as e:
        logger.error(f"Error in get_mind_map: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch mind map data",
            "data": []
        }, 500
