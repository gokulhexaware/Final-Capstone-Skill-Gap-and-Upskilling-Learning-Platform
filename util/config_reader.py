import os
from exception.custom_exceptions import DatabaseConnectionError

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "db.properties")


class ConfigReader:
    def __init__(self, path=DEFAULT_PATH):
        self._path = path
        self._settings = self._load()

    def _load(self):
        if not os.path.isfile(self._path):
            raise DatabaseConnectionError(f"Settings file not found: {self._path}")
        settings = {}
        with open(self._path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    settings[key.strip()] = value.strip()
        return settings

    def get(self, key, required=True):
        value = self._settings.get(key, "")
        if required and (not value or value.startswith("YOUR_")):
            raise DatabaseConnectionError(f"Please set '{key}' in db.properties.")
        return value

    def get_sql_connection_string(self):
        server = self.get("sql.server")
        port = self.get("sql.port", required=False)
        if port:
            server = f"{server},{port}"
        parts = [f"DRIVER={{{self.get('sql.driver')}}}", f"SERVER={server}", f"DATABASE={self.get('sql.database')}"]
        auth = self.get("sql.auth").lower()
        if auth == "windows":
            parts.append("Trusted_Connection=yes")
        elif auth == "sql":
            password = self.get("sql.password").replace("}", "}}")
            parts += [f"UID={self.get('sql.username')}", f"PWD={{{password}}}"]
        else:
            raise DatabaseConnectionError("sql.auth in db.properties must be 'windows' or 'sql'.")
        parts.append(f"TrustServerCertificate={self.get('sql.trust_server_certificate', required=False) or 'yes'}")
        return ";".join(parts) + ";"

    def get_mongo_settings(self):
        return self.get("mongo.uri"), self.get("mongo.database")
