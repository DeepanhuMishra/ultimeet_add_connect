from pymongo import MongoClient
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
people_col = db["people"]
projects_col = db["projects"]
cred_col = db["login_credentials"]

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
            {"project_id": {"$in": project_ids}},
            {"_id": 0}
        )

        projects = list(projects_cursor)
        for proj in projects:
            people_involved = proj.get("people_involved", [])
            employee_name = []
            # Optionally, enrich people_involved with user names from creds collection
            for person in people_involved:
                creds_cursor = cred_col.find_one(
                    {"user_id": person},
                    {"_id": 0, "user_name": 1}
                )
                try:
                    employee_name.append(creds_cursor.get("user_name"))
                except:
                    employee_name.append(person)
            proj["people_involved"] = employee_name

        if not projects:
            return {
                "success": False,
                "message": "Projects not found",
                "projects": []
            }, 404

        return {
            "success": True,
            "message": "Projects fetched successfully",
            "projects": projects[::-1]
        }, 200

    except Exception as e:
        logger.error(f"Error in get_projects function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch projects due to internal error",
            "projects": []
        }, 500
