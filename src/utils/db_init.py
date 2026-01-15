import os
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from src.services.opensearch_service import OpenSearchService
from src.utils.logger_utils import get_logger

logger = get_logger(__name__)

# Config
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.environ.get("MONGO_DB", "ULTIMEET")

async def init_mongodb():
    logger.info(f"Initializing MongoDB collections and indexes for database: {MONGO_DB_NAME}")
    client = AsyncIOMotorClient(MONGO_URI)
    db = client[MONGO_DB_NAME]

    # login_credentials
    logger.info("Setting up 'login_credentials' collection...")
    login_col = os.environ.get("LOGIN_COLLECTION", "login_credentials")
    await db[login_col].create_index("user_id", unique=True)

    # projects
    logger.info("Setting up 'projects' collection...")
    projects_col = os.environ.get("PROJECTS_COLLECTION", "projects")
    await db[projects_col].create_index("project_name", unique=True)
    await db[projects_col].create_index("project_id", unique=True, sparse=True)
    await db[projects_col].create_index("user_id")

    # people
    logger.info("Setting up 'people' collection...")
    people_col = os.environ.get("PEOPLE_COLLECTION", "people")
    await db[people_col].create_index("employee_id", unique=True)
    await db[people_col].create_index("gmail_id")
    await db[people_col].create_index("slack_id")
    await db[people_col].create_index("projects_involved")

    # project_summary
    logger.info("Setting up 'project_summary' collection...")
    summary_col = os.environ.get("PROJECTS_SUMMARY_COLLECTION", "project_summary")
    await db[summary_col].create_index("project_name", unique=True)

    logger.info("MongoDB initialization complete.")

def init_opensearch():
    logger.info("Initializing OpenSearch index and mappings...")
    os_service = OpenSearchService()
    os_service.ensure_index()
    logger.info("OpenSearch initialization complete.")

async def main():
    try:
        await init_mongodb()
        # init_opensearch()
        print("\n✅ Database and Indexes successfully initialized!")
    except Exception as e:
        logger.error(f"Migration failed: {str(e)}")
        print(f"\n❌ Migration failed: {str(e)}")

if __name__ == "__main__":
    asyncio.run(main())
