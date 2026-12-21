import pyodbc
from exception.custom_exceptions import DatabaseConnectionError
from util.config_reader import ConfigReader


class DBConnection:
    _connection = None

    @staticmethod
    def get_connection():
        if DBConnection._connection is not None and DBConnection._is_alive():
            return DBConnection._connection
        connection_string = ConfigReader().get_sql_connection_string()
        try:
            DBConnection._connection = pyodbc.connect(connection_string, autocommit=False, timeout=10)
        except pyodbc.Error as exc:
            DBConnection._connection = None
            raise DatabaseConnectionError(f"Could not connect to SQL Server: {exc}") from exc
        return DBConnection._connection

    @staticmethod
    def _is_alive():
        try:
            cursor = DBConnection._connection.cursor()
            cursor.execute("SELECT 1")
            cursor.close()
            DBConnection._connection.commit()
            return True
        except pyodbc.Error:
            return False

    @staticmethod
    def close_connection():
        if DBConnection._connection is not None:
            try:
                DBConnection._connection.close()
            except pyodbc.Error:
                pass
            DBConnection._connection = None
