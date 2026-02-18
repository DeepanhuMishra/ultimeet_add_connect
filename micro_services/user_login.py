from pymongo import MongoClient
import os
import dotenv
from flask import request

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
login_credentials_col = db["login_credentials"]
access_tokens_col = db["access_tokens"]

def userlogin(email, password, logger):
    try:
        user = login_credentials_col.find_one(
            {
                "email": email,
                "password": password
            },
            {"_id": 0}
        )

        if not user:
            return {
                "success": False,
                "message": "Email or password is wrong"
            }, 404

        doc = access_tokens_col.find_one(
            {"user_id": user.get("user_id")},
            {"_id": 0}
        )

        # Fields that are NOT apps
        non_app_fields = {
            "user_id",
            "created_at",
            "updated_at",
            "ingested_at"
        }

        try:        
            connected_apps = [
                key for key in doc.keys()
                if key not in non_app_fields
            ]
        except:
            connected_apps = []

        if not connected_apps:
            return {
                "success": True,
                "message": "Login successful",
                "user_id": user.get("user_id"),
                "user_name": user.get("user_name"),
                "is_connected": False
            }, 200

        return {
            "success": True,
            "message": "Login successful",
            "user_id": user.get("user_id"),
            "user_name": user.get("user_name"),
            "is_connected": True
        }, 200

    except Exception as e:
        logger.error(f"Error in login function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Login failed due to internal error"
        }, 500
