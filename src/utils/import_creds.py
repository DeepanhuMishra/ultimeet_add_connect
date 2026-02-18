import os
import json
import re
import asyncio
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
from src.utils.logger_utils import get_logger
from dotenv import load_dotenv

load_dotenv()

logger = get_logger(__name__)

# Config
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.environ.get("MONGO_DB", "ULTIMEET")
CREDS_FILE = "legacy/creds.txt"

def parse_creds_file(filepath):
    """
    Parses the legacy/creds.txt file which has sections like:
    Gmail credentials - 
    { ... }
    """
    with open(filepath, 'r') as f:
        content = f.read()

    creds = {}

    # Regex to find JSON blocks corresponding to each service
    patterns = {
        "gmail": r"Gmail credentials\s*-\s*(\{.*?\})",
        "outlook": r"Outlook credentials\s*-\s*(\{.*?\})",
        "slack": r"Slack credentials\s*-\s*(\{.*?\})"
    }

    for service, pattern in patterns.items():
        match = re.search(pattern, content, re.DOTALL)
        if match:
            json_str = match.group(1)
            try:
                data = json.loads(json_str)
                creds[service] = data
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON for {service}: {e}")
    
    return creds

async def import_creds():
    if not os.path.exists(CREDS_FILE):
        logger.error(f"Credentials file not found: {CREDS_FILE}")
        return

    parsed = parse_creds_file(CREDS_FILE)
    if not parsed:
        logger.warning("No credentials found in file.")
        return

    logger.info(f"Found credentials for: {list(parsed.keys())}")

    client = AsyncIOMotorClient(MONGO_URI)
    db = client[MONGO_DB_NAME]
    login_col = os.environ.get("LOGIN_COLLECTION", "login_credentials")

    user_id = "USR-001"
    
    # Fetch existing to merge or create new
    current_doc = await db[login_col].find_one({"user_id": user_id}) or {"user_id": user_id}

    # Map Gmail
    if "gmail" in parsed:
        g = parsed["gmail"]
        # Handle expiry format if string
        expiry = g.get("expiry")
        if isinstance(expiry, str):
            try:
                # "2025-12-02 11:42:55.682005"
                expiry = datetime.fromisoformat(expiry.replace(" ", "T"))
                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
            except ValueError:
                expiry = datetime.utcnow()
        
        current_doc["gmail"] = {
            "email": g.get("email", current_doc.get("gmail", {}).get("email")),
            "access_token": g.get("access_token"),
            "refresh_token": g.get("refresh_token"),
            "expiry": expiry
        }

    # Map Outlook
    if "outlook" in parsed:
        o = parsed["outlook"]
        current_doc["outlook"] = {
            "email": o.get("email"),
            "access_token": o.get("access_token"),
            "refresh_token": o.get("refresh_token"),
            # Expiry might not be in the file, use current or safe default
            "expiry": datetime.utcnow() 
        }

    # Map Slack
    if "slack" in parsed:
        s = parsed["slack"]
        current_doc["slack"] = {
            "access_token": s.get("access_token"),
            # Map legacy keys to schema
            "user_id": s.get("slack_user_id"),
            "user_name": s.get("slack_username"),
            "team_name": s.get("team_name")
        }

    current_doc["updated_at"] = datetime.now(timezone.utc)

    # Upsert
    await db[login_col].update_one({"user_id": user_id}, {"$set": current_doc}, upsert=True)
    logger.info(f"Successfully imported credentials for {user_id} into MongoDB.")
    print("✅ Credentials successfully migrated to MongoDB!")

if __name__ == "__main__":
    asyncio.run(import_creds())
