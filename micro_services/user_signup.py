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

def usersignup(email, password, access_key, user_id, created_at, user_name):
    try:
        # Fetch access key from environment
        env_access_key = os.getenv("ACCESS_KEY")

        # Validate access key
        if access_key != env_access_key:
            return {
                "success": False,
                "message": "Access key does not match"
            }, 400

        # Insert user credentials into MongoDB
        login_credentials_col.insert_one({
            "user_id": user_id,
            "email": email,
            "user_name": user_name,
            "password": password,   # hash later if needed
            "created_at": created_at
        })

        return {
            "success": True,
            "message": "Signup successful"
        }, 200

    except Exception as e:
        logger.error(f"Error in signup function: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Signup failed due to internal error"
        }, 500    