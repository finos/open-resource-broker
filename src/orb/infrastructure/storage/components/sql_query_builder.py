"""SQL query builder components for database operations."""

import re
from enum import Enum
from typing import Any, Optional

from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.storage.components.resource_manager import QueryManager

# The criteria operators ``build_select_by_criteria`` interprets; the SQL strategy's
# ``find_by_criteria`` rejects every other ``$`` operator.
SUPPORTED_OPERATORS: tuple[str, ...] = ("$in", "$like")


class QueryType(str, Enum):
    """SQL query type enumeration."""

    SELECT = "SELECT"
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    CREATE_TABLE = "CREATE TABLE"


class SQLQueryBuilder(QueryManager):
    """
    SQL query builder for generating parameterized queries.

    Builds safe, parameterized SQL queries to prevent SQL injection.
    """

    def __init__(self, table_name: str, columns: dict[str, str]) -> None:
        """
        Initialize query builder.

        Args:
            table_name: Name of the database table
            columns: Dictionary of column names and types
        """
        super().__init__()
        self.table_name = table_name
        self.columns = columns
        self.logger = get_logger(__name__)

        # Validate table name and column names
        self._validate_identifier(table_name)
        for column in columns:
            self._validate_identifier(column)

    def build_query(self, query_spec: dict[str, Any]) -> str:
        """
        Build a SQL query from specification (implements QueryManager interface).

        Dispatches to existing build_* methods based on query_spec["type"].
        """
        query_type = query_spec.get("type", "").upper()
        if query_type == "CREATE_TABLE":
            return self.build_create_table()
        if query_type == "SELECT_ALL":
            return self.build_select_all()
        if query_type == "SELECT_BY_ID":
            id_column = query_spec.get("id_column", "id")
            sql, _ = self.build_select_by_id(id_column)
            return sql
        if query_type == "INSERT":
            sql, _ = self.build_insert(query_spec.get("data", {}))
            return sql
        if query_type == "UPDATE":
            sql, _ = self.build_update(
                query_spec.get("data", {}),
                query_spec.get("id_column", "id"),
                query_spec.get("entity_id", ""),
                query_spec.get("expected_version"),
            )
            return sql
        if query_type == "DELETE":
            sql, _ = self.build_delete(query_spec.get("id_column", "id"))
            return sql
        raise ValueError(f"Unknown query type: {query_type}")

    def execute_query(self, query: str, parameters: Optional[dict[str, Any]] = None) -> Any:
        """
        Reject direct execution — execution belongs to SQLConnectionManager.

        SQLQueryBuilder is build-only; this method exists to satisfy the
        QueryManager interface but should not be used. Callers must execute
        the built query via SQLConnectionManager.execute_query.
        """
        raise NotImplementedError(
            "SQLQueryBuilder does not execute queries; use SQLConnectionManager.execute_query"
        )

    def validate_query(self, query: str) -> bool:
        """
        Validate a SQL query string (implements QueryManager interface).

        Performs basic structural validation: non-empty, contains a known
        SQL keyword, and no unbalanced quotes.
        """
        if not query or not query.strip():
            return False
        keywords = ("SELECT", "INSERT", "UPDATE", "DELETE", "CREATE")
        if not any(kw in query.upper() for kw in keywords):
            return False
        if query.count("'") % 2 != 0:
            return False
        return True

    def _validate_identifier(self, identifier: str) -> None:
        """
        Validate SQL identifier against whitelist pattern.

        Args:
            identifier: SQL identifier to validate

        Raises:
            ValueError: If identifier contains invalid characters
        """
        if not re.fullmatch(r"^[a-zA-Z0-9_]+$", identifier):
            raise ValueError(f"Invalid SQL identifier: {identifier}")

    def build_create_query(self, **kwargs) -> str:
        """Build CREATE TABLE query (implements QueryManager interface)."""
        return self.build_create_table()

    def build_read_query(
        self,
        entity_id: Optional[str] = None,
        criteria: Optional[dict[str, Any]] = None,
        **kwargs,
    ) -> tuple[str, dict[str, Any]]:
        """Build SELECT query (implements QueryManager interface)."""
        if entity_id:
            id_column = kwargs.get("id_column", "id")
            return self.build_select_by_id(id_column)  # type: ignore[return-value]  # returns tuple[str, str] where the declared type is tuple[str, dict[str, Any]]
        elif criteria:
            return self.build_select_by_criteria(criteria)
        else:
            return self.build_select_all(), {}

    def build_update_query(
        self, data: dict[str, Any], entity_id: str, id_column: str = "id", **kwargs
    ) -> tuple[str, dict[str, Any]]:
        """Build UPDATE query (implements QueryManager interface)."""
        return self.build_update(data, id_column, entity_id, kwargs.get("expected_version"))

    def build_delete_query(
        self, entity_id: str, id_column: str = "id", **kwargs
    ) -> tuple[str, str]:
        """Build DELETE query (implements QueryManager interface)."""
        return self.build_delete(id_column)

    def build_create_table(self) -> str:
        """
        Build CREATE TABLE query.

        Returns:
            CREATE TABLE SQL statement
        """
        column_definitions = []
        for column_name, column_type in self.columns.items():
            column_definitions.append(f"{column_name} {column_type}")

        query = f"CREATE TABLE IF NOT EXISTS {self.table_name} (\n"
        query += ",\n".join(f"    {col_def}" for col_def in column_definitions)
        query += "\n)"

        self.logger.debug("Built CREATE TABLE query for %s", self.table_name)
        return query

    def build_insert(self, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """
        Build INSERT query with parameters.

        Args:
            data: Data to insert

        Returns:
            Tuple of (query, parameters)
        """
        # Filter data to only include known columns
        filtered_data = {k: v for k, v in data.items() if k in self.columns}

        if not filtered_data:
            raise ValueError("No valid columns found in data")

        columns = list(filtered_data.keys())
        placeholders = [f":{col}" for col in columns]

        # Validate all column names
        for column in columns:
            self._validate_identifier(column)

        # Build query using validated identifiers
        # 1. Validating table_name and column names against a whitelist pattern
        # 2. Using parameterized queries for all values with :param syntax
        query = (
            f"INSERT INTO {self.table_name} "  # noqa: S608  # table_name and columns validated via _validate_identifier; values are parameterized
            f"({', '.join(columns)}) VALUES ({', '.join(placeholders)})"
        )

        self.logger.debug("Built INSERT query for %s", self.table_name)
        return query, filtered_data

    def build_select_by_id(self, id_column: str) -> tuple[str, str]:
        """
        Build SELECT by ID query.

        Args:
            id_column: Name of the ID column

        Returns:
            Tuple of (query, parameter_name)
        """
        # Validate identifier
        self._validate_identifier(id_column)
        query = f"SELECT * FROM {self.table_name} WHERE {id_column} = :{id_column}"  # noqa: S608  # table_name and id_column validated via _validate_identifier; value is parameterized

        self.logger.debug("Built SELECT by ID query for %s", self.table_name)
        return query, id_column

    def build_select_all(self) -> str:
        """
        Build SELECT all query.

        Returns:
            SELECT all SQL statement
        """
        # Table name already validated in constructor
        query = f"SELECT * FROM {self.table_name}"  # noqa: S608  # table_name validated via _validate_identifier in constructor

        self.logger.debug("Built SELECT all query for %s", self.table_name)
        return query

    def build_update(
        self,
        data: dict[str, Any],
        id_column: str,
        entity_id: str,
        expected_version: Optional[int] = None,
    ) -> tuple[str, dict[str, Any]]:
        """
        Build UPDATE query with parameters.

        When *expected_version* is provided the generated SQL includes an
        optimistic-concurrency predicate::

            ... WHERE {id_column} = :entity_id AND version = :expected_version

        The version column is also bumped in the SET clause to the value
        already present in *data* (``data["version"]``).  A caller that
        receives ``rowcount == 0`` from this query knows the row was
        concurrently modified and should raise ``ConcurrencyError``.

        Non-versioned tables (i.e. tables whose column dict does not
        contain ``"version"``) pass ``expected_version=None`` and receive
        the original unconditional WHERE clause — no behaviour change.

        Args:
            data: Data to update
            id_column: Name of the ID column
            entity_id: ID of entity to update
            expected_version: The version value currently stored in the DB
                row.  When supplied, adds ``AND version = :expected_version``
                to the WHERE clause (compare-and-swap).  Pass ``None`` to
                keep the legacy unconditional update behaviour.

        Returns:
            Tuple of (query, parameters)
        """
        # Validate id_column
        self._validate_identifier(id_column)

        # Filter data to only include known columns (excluding ID)
        filtered_data = {k: v for k, v in data.items() if k in self.columns and k != id_column}

        if not filtered_data:
            raise ValueError("No valid columns found in data for update")

        # Validate all column names
        for column in filtered_data.keys():
            self._validate_identifier(column)

        set_clauses = [f"{col} = :{col}" for col in filtered_data.keys()]

        if expected_version is not None:
            # CAS path: add version predicate so only the row with the expected
            # version is touched.  A zero rowcount signals a concurrent write won.
            query = (
                f"UPDATE {self.table_name} SET {', '.join(set_clauses)} "  # noqa: S608  # table_name, id_column and set columns validated via _validate_identifier; values are parameterized
                f"WHERE {id_column} = :entity_id AND COALESCE(version, 0) = :expected_version"
            )
        else:
            query = f"UPDATE {self.table_name} SET {', '.join(set_clauses)} WHERE {id_column} = :entity_id"  # noqa: S608  # table_name, id_column and set columns validated via _validate_identifier; values are parameterized

        # Add entity_id (and optional version predicate) to parameters
        parameters = filtered_data.copy()
        parameters["entity_id"] = entity_id
        if expected_version is not None:
            parameters["expected_version"] = expected_version

        self.logger.debug("Built UPDATE query for %s", self.table_name)
        return query, parameters

    def build_delete(self, id_column: str) -> tuple[str, str]:
        """
        Build DELETE query.

        Args:
            id_column: Name of the ID column

        Returns:
            Tuple of (query, parameter_name)
        """
        # Validate id_column
        self._validate_identifier(id_column)
        query = f"DELETE FROM {self.table_name} WHERE {id_column} = :{id_column}"  # noqa: S608  # table_name and id_column validated via _validate_identifier; value is parameterized

        self.logger.debug("Built DELETE query for %s", self.table_name)
        return query, id_column

    def build_exists(self, id_column: str) -> tuple[str, str]:
        """
        Build EXISTS check query.

        Args:
            id_column: Name of the ID column

        Returns:
            Tuple of (query, parameter_name)
        """
        query = f"SELECT 1 FROM {self.table_name} WHERE {id_column} = :{id_column} LIMIT 1"  # noqa: S608  # table_name and id_column validated via _validate_identifier; value is parameterized

        self.logger.debug("Built EXISTS query for %s", self.table_name)
        return query, id_column

    def build_select_by_criteria(self, criteria: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """
        Build SELECT with WHERE criteria.

        Args:
            criteria: Search criteria

        Returns:
            Tuple of (query, parameters)
        """
        if not criteria:
            return self.build_select_all(), {}

        # An unknown column must not be dropped: that would widen the filter,
        # up to selecting every row when no known column remains.
        unknown = sorted(k for k in criteria if k not in self.columns)
        if unknown:
            raise ValueError(
                f"Unknown column(s) in criteria for {self.table_name}: {', '.join(unknown)}"
            )

        # Validate all column names
        for column in criteria.keys():
            self._validate_identifier(column)

        where_clauses = []
        parameters = {}

        for column, value in criteria.items():
            if isinstance(value, dict):
                # Handle special operators
                if "$in" in value:
                    placeholders = []
                    for i, item in enumerate(value["$in"]):
                        param_name = f"{column}_in_{i}"
                        placeholders.append(f":{param_name}")
                        parameters[param_name] = item
                    where_clauses.append(f"{column} IN ({', '.join(placeholders)})")
                elif "$like" in value:
                    param_name = f"{column}_like"
                    where_clauses.append(f"{column} LIKE :{param_name}")
                    parameters[param_name] = value["$like"]
                else:
                    # Default equality
                    param_name = f"{column}_eq"
                    where_clauses.append(f"{column} = :{param_name}")
                    parameters[param_name] = value
            else:
                # Simple equality
                param_name = f"{column}_eq"
                where_clauses.append(f"{column} = :{param_name}")
                parameters[param_name] = value
        query = f"SELECT * FROM {self.table_name} WHERE {' AND '.join(where_clauses)}"  # noqa: S608  # table_name and columns validated via _validate_identifier; values are parameterized

        self.logger.debug("Built SELECT with criteria query for %s", self.table_name)
        return query, parameters

    def build_count(self) -> str:
        """
        Build COUNT query.

        Returns:
            COUNT SQL statement
        """
        # Table name already validated in constructor
        query = f"SELECT COUNT(*) FROM {self.table_name}"  # noqa: S608  # table_name validated via _validate_identifier in constructor

        self.logger.debug("Built COUNT query for %s", self.table_name)
        return query

    def build_batch_insert(
        self, data_list: list[dict[str, Any]]
    ) -> tuple[str, list[dict[str, Any]]]:
        """
        Build batch INSERT query.

        Args:
            data_list: List of data dictionaries to insert

        Returns:
            Tuple of (query, parameters_list)
        """
        if not data_list:
            raise ValueError("No data provided for batch insert")

        # Use first item to determine columns
        first_item = data_list[0]
        filtered_columns = [k for k in first_item.keys() if k in self.columns]

        # Validate all column names
        for column in filtered_columns:
            self._validate_identifier(column)

        if not filtered_columns:
            raise ValueError("No valid columns found in data")

        placeholders = [f":{col}" for col in filtered_columns]
        query = (
            f"INSERT INTO {self.table_name} "  # noqa: S608  # table_name and columns validated via _validate_identifier; values are parameterized
            f"({', '.join(filtered_columns)}) VALUES ({', '.join(placeholders)})"
        )

        # Filter all data items
        filtered_data_list = []
        for data in data_list:
            filtered_data = {k: v for k, v in data.items() if k in filtered_columns}
            filtered_data_list.append(filtered_data)

        self.logger.debug(
            "Built batch INSERT query for %s with %s items",
            self.table_name,
            len(data_list),
        )
        return query, filtered_data_list
