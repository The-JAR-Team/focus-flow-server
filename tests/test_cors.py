import pytest
from flask import Flask
from flask_cors import CORS

from server.main.app import get_allowed_origins

SITE = 'https://the-jar-team.github.io'


def allowed_origin(client, origin):
    response = client.options('/api/login', headers={'Origin': origin, 'Access-Control-Request-Method': 'POST'})
    return response.headers.get('Access-Control-Allow-Origin')


@pytest.mark.parametrize('origin', [SITE, 'http://localhost:5173', 'http://localhost', 'http://127.0.0.1:3000'])
def test_own_sites_may_use_sessions(client, origin):
    assert allowed_origin(client, origin) == origin
    assert client.get('/api/user_info', headers={'Origin': origin}).headers['Access-Control-Allow-Credentials'] == 'true'


@pytest.mark.parametrize('origin', [
    'https://evil.example', 'null', 'http://the-jar-team.github.io', 'https://the-jar-team.github.io.evil.example',
    'https://other.github.io', 'http://localhost.evil.example', 'http://localhost:5173.evil.example', 'https://focusflow.art',
])
def test_other_sites_may_not(client, origin):
    assert allowed_origin(client, origin) is None
    headers = client.get('/api/user_info', headers={'Origin': origin}).headers
    assert 'Access-Control-Allow-Origin' not in headers


def test_environment_replaces_the_default(monkeypatch):
    monkeypatch.setenv('CORS_ALLOWED_ORIGINS', ' https://focus.example/ , http://localhost:5173')
    app = Flask(__name__)
    app.add_url_rule('/api/login', 'login', lambda: '', methods=['POST'])
    CORS(app, origins=get_allowed_origins(), supports_credentials=True)
    client = app.test_client()

    assert allowed_origin(client, 'https://focus.example') == 'https://focus.example'
    assert allowed_origin(client, 'http://localhost:5173') == 'http://localhost:5173'
    assert allowed_origin(client, 'http://localhost:3000') is None
    assert allowed_origin(client, SITE) is None


@pytest.mark.parametrize('value', ['*', 'https://*.example.com', '.*', 'example.com', 'https://a.example/path'])
def test_patterns_are_refused(monkeypatch, value):
    monkeypatch.setenv('CORS_ALLOWED_ORIGINS', value)
    with pytest.raises(ValueError, match='CORS_ALLOWED_ORIGINS'):
        get_allowed_origins()
