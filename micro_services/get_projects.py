from pymongo import MongoClient
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
people_col = db["people"]
projects_col = db["projects"]

def projects(user_id, logger):
    try:
        # 1. Fetch projects_involved from people collection
        person = people_col.find_one(
            {"employee_id": user_id},
            {"_id": 0, "projects_involved": 1}
        )

        if not person or not person.get("projects_involved"):
            return {
                "success": False,
                "message": "No projects found for this user",
                "projects": []
            }, 404

        project_ids = []
        for proj in person["projects_involved"]:
            project_ids.append(proj["project_id"])


        # 2. Fetch project details from projects collection
        projects_cursor = projects_col.find(
            {"project_id": project_ids[0]},
            {"_id": 0}
        )

        projects = list(projects_cursor)

        if not projects:
            return {
                "success": False,
                "message": "Projects not found",
                "projects": []
            }, 404

        return {
            "success": True,
            "message": "Projects fetched successfully",
            "projects": projects
        }, 200

    except Exception as e:
        # logger.error(f"Error in get_projects function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch projects due to internal error",
            "projects": []
        }, 500
