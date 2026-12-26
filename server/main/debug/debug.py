import re

import psycopg2
from psycopg2 import errorcodes
from tabulate import tabulate
from flask import Blueprint, request, jsonify
from db.DB import DB
from server.main.utils import get_authenticated_user

debug_bp = Blueprint('debug_bp', __name__)


# The admin site puts this in front of a query that must not change anything.
READ_ONLY_PREFIX = re.compile(r'\s*SET\s+TRANSACTION\s+READ\s+ONLY\s*;', re.IGNORECASE)

# How the database refuses a statement that is not a single, reading one.
READ_ONLY_REFUSALS = (errorcodes.READ_ONLY_SQL_TRANSACTION, errorcodes.INVALID_CURSOR_DEFINITION)
READ_ONLY_HINT = ('Without "allow_changes": true, a query must be one statement that only reads '
                  '(SELECT, WITH, VALUES, SHOW or EXPLAIN).')


def run_read_only(cursor, query):
    """
    Runs one statement that cannot change anything. Returns (headers, rows).

    The database enforces this, not a look at the text of the query. The transaction is read-only, and the query
    is handed over as a value and opened as a cursor. PostgreSQL opens a cursor only for a single statement that
    returns rows, so "COMMIT; DELETE ..." cannot leave the read-only transaction.
    """
    cursor.execute('SET TRANSACTION READ ONLY')
    cursor.execute("SELECT set_config('focusflow.debug_query', %s, true)", (READ_ONLY_PREFIX.sub('', query, count=1),))
    cursor.execute("""
        DO $$
        DECLARE result refcursor := 'debug_result';
        BEGIN OPEN result FOR EXECUTE current_setting('focusflow.debug_query'); END
        $$""")
    cursor.execute('FETCH ALL FROM debug_result')
    headers, rows = [desc[0] for desc in cursor.description], cursor.fetchall()
    # Undoes settings the query may have changed: the connection goes back to the pool.
    cursor.connection.rollback()
    return headers, rows


def run_with_changes(cursor, query):
    """Runs any SQL. Returns (headers, rows) of the last statement."""
    cursor.execute(query)
    if cursor.description is None:
        return ['Status'], [['Execution successful, no results returned.']]
    return [desc[0] for desc in cursor.description], cursor.fetchall()


def format_as_aligned_table(headers, rows, tablefmt='grid'):
    """
    Format results as a table-like string based on the specified format.
    Uses 'tabulate' under the hood.
    """
    return tabulate(rows, headers, tablefmt=tablefmt)


@debug_bp.route('/sql', methods=['POST'])
def execute_sql():
    """
    POST /sql

    JSON Payload:
    {
      "query": "SELECT * FROM some_table LIMIT 10",
      "allow_changes": false   // optional; only true lets the query change data
    }

    Query parameters:
      ?type=html | string_table | data
      Defaults to 'html'.

    Without "allow_changes": true, only a single statement that reads is accepted, and the database refuses
    every change.
    """

    auth_resp, user_id, auth_status = get_authenticated_user(min_permission=2)
    if auth_resp is not None:
        return auth_resp, auth_status  # Return authentication error directly

    try:
        # Parse JSON payload from the request
        data = request.get_json()
        if not data:
            return jsonify({"error": "Invalid JSON payload."}), 400

        sql_query = data.get("query")
        if not sql_query:
            return jsonify({"error": "No SQL query provided."}), 400

        # Get the 'type' query parameter, defaulting to 'html'
        type_param = request.args.get('type', 'html').lower()
        if type_param not in ['html', 'string_table', 'data']:
            return jsonify({"error": "Invalid type parameter. Allowed values are 'html', 'string_table', 'data'."}), 400

        allow_changes = data.get("allow_changes") is True
        run = run_with_changes if allow_changes else run_read_only
        try:
            with DB.get_cursor() as cursor:
                headers, rows = run(cursor, sql_query)
        except psycopg2.Error as e:
            if not allow_changes and e.pgcode in READ_ONLY_REFUSALS:
                return jsonify({"error": f"{e.diag.message_primary}. {READ_ONLY_HINT}"}), 400
            raise

        # Format and return the results based on 'type' parameter
        if type_param == 'html':
            if rows:
                table_html = format_as_aligned_table(headers, rows, tablefmt="html")
                return table_html, 200
            else:
                return "No results found.", 200

        elif type_param == 'string_table':
            if rows:
                table_str = format_as_aligned_table(headers, rows, tablefmt="grid")
                return table_str, 200
            else:
                return "No results found.", 200

        elif type_param == 'data':
            if rows:
                # Convert rows to list of dictionaries
                data_list = [dict(zip(headers, row)) for row in rows]
                return jsonify({"data": data_list}), 200
            else:
                return jsonify({"message": "No results found."}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
