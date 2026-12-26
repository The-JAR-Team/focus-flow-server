from urllib.parse import urlsplit

import pytest

from db import email_confirmation_management as ecm

SITE = 'https://the-jar-team.github.io/focus-flow-client/'


@pytest.fixture
def sent_link(monkeypatch):
    """Catches the address in the confirmation email instead of sending it."""
    links = []

    class Mailer:
        def __init__(self, confirmation_link_base, **_):
            links.append(confirmation_link_base)

        def send(self, **_):
            return 'secret'

    monkeypatch.setattr(ecm, 'PasscodeLinkMailer', Mailer)
    monkeypatch.setenv('GMAIL_SENDER_EMAIL', 'sender@example.com')
    monkeypatch.setenv('GMAIL_APP_PASSWORD', 'none')
    monkeypatch.delenv('APP_CONFIRMATION_ENDPOINT', raising=False)
    monkeypatch.delenv('SITE_LOGIN_URL', raising=False)
    return lambda: links[-1]


def test_link_opens_this_server_and_leads_to_the_site(client, database, sent_link, monkeypatch):
    monkeypatch.setenv('APP_CONFIRMATION_URL_BASE', 'https://api.example')
    registration = {'email': 'new@example.com', 'password': 'p', 'first name': 'N', 'last name': 'U'}
    assert client.post('/api/register', json=registration).json['status'] == 'success'

    link = urlsplit(sent_link())
    assert (link.scheme, link.netloc) == ('https', 'api.example')
    page = client.get(link.path, query_string={'passcode': 'secret'})

    assert page.status_code == 200 and SITE in page.text
    assert database('SELECT active FROM "User"') == [(True,)]


def test_login_address_is_configurable(client, database, monkeypatch):
    monkeypatch.setenv('SITE_LOGIN_URL', 'http://localhost:5173/focus-flow-client/')
    assert 'loginUrl = "http://localhost:5173/focus-flow-client/"' in client.get('/api/confirm_email').text
