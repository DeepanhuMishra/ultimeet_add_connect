from pymongo import MongoClient
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
access_tokens_col = db["access_tokens"]

def connected(user_id, logger):
    try:
        doc = access_tokens_col.find_one(
            {"user_id": user_id},
            {"_id": 0}
        )

        if not doc:
            return {
                "success": False,
                "message": "No integrations found for this user",
                "connected_apps": []
            }, 404

        # Fields that are NOT apps
        non_app_fields = {
            "user_id",
            "created_at",
            "updated_at",
            "ingested_at"
        }

        connected_apps = [
            key for key in doc.keys()
            if key not in non_app_fields
        ]

        return {
            "success": True,
            "message": "Connected apps fetched successfully",
            "connected_apps": connected_apps
        }, 200

    except Exception as e:
        logger.error(f"Error in get_connected_apps: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to fetch connected apps",
            "connected_apps": []
        }, 500
