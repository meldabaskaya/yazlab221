import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "kocaeli_haberler")

client = MongoClient(MONGODB_URI)
db = client[DB_NAME]

news_collection = db["news"]
geocache_collection = db["geocache"]

# Create indexes
news_collection.create_index("url", unique=True)
news_collection.create_index("category")
news_collection.create_index("district")
news_collection.create_index("published_date")
news_collection.create_index([("title", 1), ("published_date", 1)])

geocache_collection.create_index("location_text", unique=True)


def get_news_collection():
    return news_collection


def get_geocache_collection():
    return geocache_collection
