from conftest import PASSWORD
from db import user_management


def test_answer_does_not_tell_who_has_an_account(client, add_user, monkeypatch):
    add_user('known@example.com')
    checks = []
    check = user_management.bcrypt.checkpw
    monkeypatch.setattr(user_management.bcrypt, 'checkpw', lambda *args: checks.append(args) or check(*args))

    answers = [client.post('/api/login', json={'email': email, 'password': 'wrong'})
               for email in ('known@example.com', 'unknown@example.com')]

    assert [answer.status_code for answer in answers] == [401, 401]
    assert answers[0].json == answers[1].json == {'status': 'failed', 'reason': 'Incorrect email or password.'}
    assert len(checks) == 2  # The slow part happens for both, so the time does not tell either.


def test_right_password_signs_in(client, add_user):
    user_id = add_user('known@example.com')
    answer = client.post('/api/login', json={'email': 'known@example.com', 'password': PASSWORD})
    assert (answer.status_code, answer.json['user_id']) == (200, user_id)
    assert client.get('/api/validate_session').status_code == 200
