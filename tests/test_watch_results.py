import pytest

from server.main.videos import watch_items

VIDEO = 'abc123'


@pytest.fixture
def add_result(database):
    def add(user_id, result, video_time=10.0, ticket=1):
        item = database('INSERT INTO "Watch_Item" (user_id, youtube_id) VALUES (%s, %s) RETURNING 1, watch_item_id', (user_id, VIDEO))[0][1]
        data = database('INSERT INTO "Watch_Data" (watch_item_id, log_date, vid_watch_time, ticket, sub_ticket) '
                        'VALUES (%s, NOW(), %s, %s, 1) RETURNING watch_data_id', (item, video_time, ticket))[0][0]
        log = database('INSERT INTO "Log_Data" (watch_data_id) VALUES (%s) RETURNING log_data_id', (data,))[0][0]
        database('INSERT INTO "Model_Result" (log_data_id, model, result) VALUES (%s, %s, %s)', (log, 'm', result))
    return add


@pytest.fixture
def get_results(client, monkeypatch):
    monkeypatch.setattr(watch_items, 'check_authenticated_video', lambda youtube_id, user_id: (None, 200))

    def get(option):
        answer = client.get('/api/watch/get_results', query_string={'youtube_id': VIDEO, 'option': option})
        assert answer.status_code == 200
        return answer.json['results_by_user']
    return get


def test_others_are_anonymous(sign_in, add_user, add_result, get_results):
    others = [add_user(f'{n}@example.com') for n in range(3)]
    me = sign_in()
    add_result(me, 0.9)
    for n, user_id in enumerate(others):
        add_result(user_id, n / 10, video_time=5.5, ticket=7)

    results = get_results('all')

    assert set(results) == {str(me), 'viewer-1', 'viewer-2', 'viewer-3'}
    shared = [results[f'viewer-{n}'][0] for n in (1, 2, 3)]
    assert sorted(entry.pop('result') for entry in shared) == [0.0, 0.1, 0.2]
    assert all(entry == {'model': 'm', 'video_time': 5.5, 'ticket': 7, 'sub_ticket': 1} for entry in shared)


def test_own_results_stay_complete(sign_in, add_user, add_result, get_results):
    add_result(add_user('other@example.com'), 0.1)
    me = sign_in()
    add_result(me, 0.9)

    alone = get_results('alone')

    assert list(alone) == [str(me)]
    assert {'model_result_id', 'log_data_id', 'timestamp', 'result', 'video_time', 'ticket'} <= set(alone[str(me)][0])
    assert get_results('all')[str(me)] == alone[str(me)]


def test_labels_do_not_follow_the_user_ids():
    results = {user_id: [dict.fromkeys(watch_items.SHARED_RESULT_FIELDS, user_id)] for user_id in range(1, 9)}
    orders = {tuple(entry[0]['result'] for entry in watch_items.hide_other_users(results, 99).values()) for _ in range(20)}
    assert len(orders) > 1
