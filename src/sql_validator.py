"""Read-only SQL validation for AI-generated (Text-to-SQL) queries.

Security does NOT rely on prompt instructions. Every query is parsed with
``sqlglot`` and must satisfy all of the following before DuckDB runs it:

* exactly one statement, and it must be a SELECT (optionally with CTEs / UNION);
* no DDL / DML / PRAGMA / ATTACH / COPY / SET / INSTALL / LOAD nodes anywhere;
* only allow-listed tables (the analytical views) may be referenced;
  CTE names defined inside the query are allowed;
* no table functions or scalar functions that touch files or the network
  (read_csv, read_parquet, glob, httpfs, ...);
* no sensitive identifier columns may be projected (order_id, shipment key);
* a LIMIT is enforced (added when missing, capped when too large).

At execution time the connection is additionally hardened in ``database.py``
(``enable_external_access=false``, memory limit, thread limit, timeout).
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

ALLOWED_TABLES: frozenset[str] = frozenset({"shipments", "contacts", "concessions"})

#: Columns that may be used for counting/joining but never returned raw.
SENSITIVE_COLUMNS: frozenset[str] = frozenset({"order_id", "order_key", "fulfillment_shipment_id", "shipment_key"})

#: Function names (lower case) that are never allowed.
FORBIDDEN_FUNCTIONS: frozenset[str] = frozenset({
    "read_csv", "read_csv_auto", "read_parquet", "parquet_scan", "read_json", "read_json_auto",
    "read_text", "read_blob", "glob", "sniff_csv", "parquet_metadata", "parquet_schema",
    "query", "query_table", "getenv", "current_setting", "duckdb_settings", "duckdb_extensions",
    "duckdb_secrets", "load_extension", "install_extension", "http_get", "http_post",
    "read_xlsx", "sqlite_scan", "postgres_scan", "mysql_scan", "iceberg_scan", "delta_scan",
    "system", "shell", "pragma",
})

FORBIDDEN_NODE_TYPES: tuple[type[exp.Expression], ...] = tuple(
    t for t in (
        getattr(exp, name, None)
        for name in (
            "Insert", "Update", "Delete", "Drop", "Alter", "Create", "Merge", "Command",
            "Pragma", "Set", "Copy", "Attach", "Detach", "Use", "Transaction", "Commit",
            "Rollback", "Grant", "Revoke", "Install", "Load", "TruncateTable", "Export",
        )
    ) if t is not None
)

DEFAULT_LIMIT = 500
MAX_LIMIT = 5000
MAX_SQL_LENGTH = 6000


class SQLValidationError(ValueError):
    """Raised when a query is rejected."""


@dataclass
class ValidatedSQL:
    sql: str
    tables: set[str]


def _func_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return (node.sql_name() if hasattr(node, "sql_name") else type(node).__name__).lower()


def validate_sql(sql: str, *, limit: int = DEFAULT_LIMIT) -> ValidatedSQL:
    """Validate ``sql`` and return a safe, LIMIT-enforced version.

    Raises:
        SQLValidationError: if the query violates any rule.
    """
    if not sql or not sql.strip():
        raise SQLValidationError("Empty query.")
    if len(sql) > MAX_SQL_LENGTH:
        raise SQLValidationError("Query is too long.")

    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.ParseError as err:  # pragma: no cover - message passthrough
        raise SQLValidationError(f"SQL could not be parsed: {str(err).splitlines()[0]}") from None

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SQLValidationError("Exactly one SELECT statement is allowed.")
    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.Subquery)):
        raise SQLValidationError("Only read-only SELECT queries are allowed.")

    for node in tree.walk():
        if isinstance(node, (exp.Placeholder, exp.Parameter)):
            raise SQLValidationError("Parameters/placeholders are not allowed.")
        if FORBIDDEN_NODE_TYPES and isinstance(node, FORBIDDEN_NODE_TYPES):
            raise SQLValidationError(f"Operation '{type(node).__name__.upper()}' is not allowed.")
        if isinstance(node, exp.Func):
            name = _func_name(node)
            if name in FORBIDDEN_FUNCTIONS or name.startswith(("read_", "pg_", "duckdb_")):
                raise SQLValidationError(f"Function '{name}' is not allowed.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    tables: set[str] = set()
    for table in tree.find_all(exp.Table):
        # Table-valued function calls appear as Table nodes wrapping a function.
        if isinstance(table.this, exp.Func) or table.args.get("this") is None:
            raise SQLValidationError("Table functions are not allowed.")
        if table.args.get("db") or table.args.get("catalog"):
            raise SQLValidationError("Schema/catalog-qualified tables are not allowed.")
        name = table.name.lower()
        if name in cte_names:
            continue
        if name not in ALLOWED_TABLES:
            raise SQLValidationError(
                f"Table '{name}' is not allowed. Allowed tables: {', '.join(sorted(ALLOWED_TABLES))}."
            )
        tables.add(name)
    if not tables:
        raise SQLValidationError("The query must read from an allowed table.")

    # Sensitive identifiers: allowed inside aggregates (COUNT(DISTINCT order_id)) but not projected.
    for select in tree.find_all(exp.Select):
        sources = []
        frm = select.args.get("from_") or select.args.get("from")
        if frm is not None:
            sources.append(frm.this)
        sources += [j.this for j in select.args.get("joins") or []]
        star_ok = bool(sources) and all(isinstance(src, exp.Table) and src.name.lower() in cte_names for src in sources)
        for projection in select.expressions:
            if not star_ok and (isinstance(projection, exp.Star) or (
                isinstance(projection, exp.Column) and isinstance(projection.this, exp.Star)
            )):
                raise SQLValidationError("SELECT * is not allowed; list the needed columns or aggregates.")
            inner = projection.this if isinstance(projection, exp.Alias) else projection
            if isinstance(inner, exp.Column) and inner.name.lower() in SENSITIVE_COLUMNS:
                raise SQLValidationError(f"Column '{inner.name}' is a sensitive identifier and cannot be returned.")
        for group in (select.args.get("group") or exp.Group()).expressions if select.args.get("group") else []:
            if isinstance(group, exp.Column) and group.name.lower() in SENSITIVE_COLUMNS:
                raise SQLValidationError(f"Grouping by '{group.name}' would expose identifiers.")

    # Enforce LIMIT on the outermost query.
    limit = max(1, min(int(limit), MAX_LIMIT))
    current = tree.args.get("limit")
    if current is not None:
        try:
            value = int(current.expression.name if hasattr(current, "expression") and current.expression else current.name)
        except (TypeError, ValueError):
            value = MAX_LIMIT + 1
        if value > limit:
            tree = tree.limit(limit)
    else:
        tree = tree.limit(limit)

    return ValidatedSQL(sql=tree.sql(dialect="duckdb"), tables=tables)
