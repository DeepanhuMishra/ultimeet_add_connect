from pymongo import MongoClient
import os
from dotenv import load_dotenv
import certifi

load_dotenv()

client = MongoClient(os.getenv("MONGODB_URI"), tls=True, tlsCAFile=certifi.where())
db = client[os.getenv("DB_NAME")]

user_integrations = db[os.getenv("COLLECTION_NAME")]
