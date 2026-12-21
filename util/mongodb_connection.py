from pymongo import MongoClient
from pymongo.errors import PyMongoError
from exception.custom_exceptions import DatabaseConnectionError
from util.config_reader import ConfigReader


class MongoDBConnection:
    _client = None
    _database = None

    @staticmethod
    def get_database():
        if MongoDBConnection._database is not None:
            return MongoDBConnection._database
        uri, database_name = ConfigReader().get_mongo_settings()
        try:
            client = MongoClient(uri, serverSelectionTimeoutMS=3000, tz_aware=True)
            client.admin.command("ping")
        except PyMongoError as exc:
            raise DatabaseConnectionError(f"Could not connect to MongoDB: {exc}") from exc
        MongoDBConnection._client = client
        MongoDBConnection._database = client[database_name]
        return MongoDBConnection._database

    @staticmethod
    def close_connection():
        if MongoDBConnection._client is not None:
            MongoDBConnection._client.close()
        MongoDBConnection._client = None
        MongoDBConnection._database = None
