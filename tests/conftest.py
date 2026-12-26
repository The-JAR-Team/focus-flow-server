"""
The tests never use the database or the mail account of a .env file: the variables are set here first, and
load_dotenv() does not replace variables that exist.
"""
import logging
import os

os.environ.update({
    'DB_HOST': '127.0.0.1', 'DB_PORT': '1', 'DB_NAME': 'none', 'DB_USER': 'none', 'DB_PASSWORD': 'none',
    'GMAIL_SENDER_EMAIL': '', 'GMAIL_APP_PASSWORD': '', 'GEMINI_API_KEY': '', 'CORS_ALLOWED_ORIGINS': '',
})

import bcrypt
import psycopg2.pool
import pytest

from db.DB import DB
from server.main.app import app

logging.getLogger('pgserver').setLevel(logging.WARNING)

PASSWORD = 'correct horse'

# Only the tables and columns that the tested code uses.
SCHEMA = '''
    CREATE TABLE "User" (user_id serial PRIMARY KEY, first_name text, last_name text, email text UNIQUE,
        password text, age int, permission int DEFAULT 1, active boolean DEFAULT FALSE);
    CREATE TABLE "Sessions" (session_id text PRIMARY KEY, user_id int, created_at timestamp, expires_at timestamp);
    CREATE TABLE "Email_Confirmation" (passcode text PRIMARY KEY, user_id int, timer int, created_at timestamptz);
    CREATE TABLE "Watch_Item" (watch_item_id serial PRIMARY KEY, user_id int, youtube_id text);
    CREATE TABLE "Watch_Data" (watch_data_id serial PRIMARY KEY, watch_item_id int, log_date timestamptz,
        vid_watch_time float, ticket int, sub_ticket int);
    CREATE TABLE "Log_Data" (log_data_id serial PRIMARY KEY, watch_data_id int);
    CREATE TABLE "Model_Result" (model_result_id serial PRIMARY KEY, log_data_id int, model text, result float);
'''


@pytest.fixture(scope='session')
def postgres(tmp_path_factory):
    pgserver = pytest.importorskip('pgserver', reason='needs a temporary PostgreSQL (requirements-dev.txt)')
    server = pgserver.get_server(tmp_path_factory.mktemp('postgres'), cleanup_mode='stop')
    # One connection, so that whatever a request leaves behind in it meets the next one.
    DB._pool = psycopg2.pool.ThreadedConnectionPool(1, 1, server.get_uri())
    yield
    DB.close_pool()
    server.cleanup()


@pytest.fixture
def database(postgres):
    """An empty database. Returns a function that runs SQL and returns the rows, if there are any."""
    def run(sql, values=None):
        with DB.get_cursor() as cursor:
            cursor.execute(sql, values)
            return cursor.fetchall() if cursor.description else None

    run('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
    return run


@pytest.fixture
def add_user(database):
    def add(email, permission=1, active=True):
        password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(4)).decode()
        return database('INSERT INTO "User" (email, password, permission, active) VALUES (%s, %s, %s, %s) RETURNING user_id',
                        (email, password_hash, permission, active))[0][0]
    return add


@pytest.fixture
def client():
    return app.test_client()


@pytest.fixture
def sign_in(client, add_user):
    """Adds a user and signs in as them. Returns their id."""
    def go(email='me@example.com', permission=1):
        user_id = add_user(email, permission)
        assert client.post('/api/login', json={'email': email, 'password': PASSWORD}).status_code == 200
        return user_id
    return go
