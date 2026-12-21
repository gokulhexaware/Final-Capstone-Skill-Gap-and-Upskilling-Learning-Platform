import logging
from datetime import datetime, timezone
from pymongo.errors import PyMongoError
from exception.custom_exceptions import DatabaseConnectionError
from util.mongodb_connection import MongoDBConnection

log = logging.getLogger(__name__)


class MongoDBLogger:
    COLLECTION_NAME = "activity_log"

    def __init__(self, database=None):
        self._database = database
        self._disabled = False

    def _collection(self):
        if self._database is None:
            self._database = MongoDBConnection.get_database()
        return self._database[self.COLLECTION_NAME]

    def log_activity(self, operation_name, related_record_id, performed_by, details=None):
        if self._disabled:
            return False
        document = {
            "operation_name": operation_name,
            "related_record_id": related_record_id,
            "performed_by": performed_by,
            "timestamp": datetime.now(timezone.utc),
            "details": details or {},
        }
        try:
            self._collection().insert_one(document)
            return True
        except (PyMongoError, DatabaseConnectionError) as exc:
            self._disabled = True
            log.warning("MongoDB is not available, so activity logging is switched off for this session: %s", exc)
            return False

    def find_by_record_id(self, record_id):
        return self._find({"related_record_id": record_id})

    def find_by_date_range(self, start, end):
        return self._find({"timestamp": {"$gte": start, "$lt": end}})

    def find_recent(self, limit=20):
        return self._find({}, limit=limit, direction=-1)

    def count_by_operation(self):
        pipeline = [
            {"$group": {"_id": "$operation_name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1, "_id": 1}},
            {"$project": {"_id": 0, "operation_name": "$_id", "count": 1}},
        ]
        try:
            return list(self._collection().aggregate(pipeline))
        except PyMongoError as exc:
            raise DatabaseConnectionError(f"MongoDB query failed: {exc}") from exc

    def _find(self, query, limit=0, direction=1):
        try:
            cursor = self._collection().find(query, {"_id": 0}).sort("timestamp", direction).limit(limit)
            return list(cursor)
        except PyMongoError as exc:
            raise DatabaseConnectionError(f"MongoDB query failed: {exc}") from exc
