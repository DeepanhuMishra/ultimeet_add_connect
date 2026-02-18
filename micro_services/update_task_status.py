from pymongo import MongoClient
import os
import dotenv
from flask import request
from datetime import datetime, timedelta
import requests
import time

dotenv.load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("DB_NAME")]
tasks_col = db["tasks"]
access_tokens_col = db["access_tokens"]

def is_token_expired(expiry_str):
    """
    expiry_str example: '2026-01-27 11:51:23.626828'
    """
    if not expiry_str:
        return True

    expiry_time = datetime.fromisoformat(expiry_str)
    return datetime.utcnow() >= expiry_time

def refresh_hubspot_token(user_id, mongo_db):
    tokens_col = mongo_db["access_tokens"]

    token_doc = tokens_col.find_one({"user_id": user_id})
    if not token_doc or "hubspot" not in token_doc:
        raise Exception("HubSpot not connected")

    refresh_token = token_doc["hubspot"].get("refresh_token")
    if not refresh_token:
        raise Exception("Refresh token missing")

    payload = {
        "grant_type": "refresh_token",
        "client_id": os.getenv("HUBSPOT_CLIENT_ID"),
        "client_secret": os.getenv("HUBSPOT_CLIENT_SECRET"),
        "refresh_token": refresh_token
    }

    response = requests.post(
        "https://api.hubapi.com/oauth/v1/token",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )

    if response.status_code != 200:
        raise Exception(f"HubSpot token refresh failed: {response.text}")

    tokens = response.json()

    new_expiry = datetime.utcnow() + timedelta(
        seconds=tokens.get("expires_in", 3600)
    )

    tokens_col.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "hubspot.access_token": tokens["access_token"],
                "hubspot.refresh_token": tokens.get("refresh_token", refresh_token),
                "hubspot.expiry": str(new_expiry),
                "updated_at": datetime.utcnow()
            }
        }
    )

    return tokens["access_token"]
    
def update_tasks(task_id, user_id, new_status = "Completed", logger = None):
    try:
        task = tasks_col.find_one({"task_id": task_id})
        if not task:
            return {"success": False, "message": "Task not found"}, 404

        hubspot_task_id = task.get("task_id")
        if not hubspot_task_id:
            return {"success": False, "message": "HubSpot task ID missing"}, 400

        # Fetch token
        token_doc = access_tokens_col.find_one({"user_id": user_id})
        if not token_doc or "hubspot" not in token_doc:
            return {"success": False, "message": "HubSpot not connected"}, 400

        hubspot_data = token_doc["hubspot"]
        access_token = hubspot_data["access_token"]
        expiry = hubspot_data.get("expiry")

        # 🔁 Refresh if expired
        if is_token_expired(expiry):
            try:
                access_token = refresh_hubspot_token(user_id, db)
            except Exception as e:
                return {
                    "success": False,
                    "message": "Failed to refresh HubSpot token",
                    "error": str(e)
                }, 401

        # Update task in HubSpot
        url = f"https://api.hubapi.com/crm/v3/objects/tasks/{hubspot_task_id}"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        payload = {
            "properties": {
                "hs_task_status": "COMPLETED"
            }
        }

        response = requests.patch(url, json=payload, headers=headers)

        if response.status_code >= 400:
            return {
                "success": False,
                "message": "Failed to update task in HubSpot",
                "error": response.text
            }, response.status_code

        # Update MongoDB
        tasks_col.update_one(
            {"task_id": task_id},
            {
                "$set": {
                    "status": "Completed",
                    "completed_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
            }
        )

        return {
            "success": True,
            "message": "Task marked as completed",
            "task_id": task_id
        }, 200
    except Exception as e:
        if logger:
            logger.error(f"Error in update_tasks: {str(e)}", exc_info=True)
        return {
            "success": False,
            "message": "Failed to update task due to internal error",
            "error": str(e)
        }, 500
