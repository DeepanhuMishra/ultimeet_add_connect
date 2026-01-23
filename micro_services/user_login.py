from pymongo import MongoClient
import os
import dotenv
from flask import request
from ..src.utils.logger_utils import get_logger

logger = get_logger(__name__)

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("MONGODB_DB")]
login_credentials_col = db["login_credentials"]

def userlogin(email, password):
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

        return {
            "success": True,
            "message": "Login successful",
            "user_id": user.get("user_id")
        }, 200

    except Exception as e:
        logger.error(f"Error in login function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Login failed due to internal error"
        }, 500