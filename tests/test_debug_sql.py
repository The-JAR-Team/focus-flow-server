import pytest


@pytest.fixture
def run_sql(client, database, sign_in):
    sign_in('admin@example.com', permission=2)
    database("CREATE TABLE note (id int PRIMARY KEY, text text); INSERT INTO note VALUES (1, 'a'), (2, 'b')")

    def run(query, type='data', **body):
        return client.post(f'/api/debug/sql?type={type}', json={'query': query, **body})
    return run


@pytest.fixture
def count_notes(database):
    return lambda: database('SELECT count(*) FROM note')[0][0]


@pytest.mark.parametrize('query', [
    'SELECT * FROM note ORDER BY id',
    'SET TRANSACTION READ ONLY;\nSELECT * FROM note ORDER BY id;',  # What the admin site sends.
    '-- Notes; all of them\nWITH n AS (SELECT * FROM note) SELECT * FROM n ORDER BY id',
])
def test_reading(run_sql, query):
    answer = run_sql(query)
    assert (answer.status_code, answer.json) == (200, {'data': [{'id': 1, 'text': 'a'}, {'id': 2, 'text': 'b'}]})


def test_answer_types(run_sql):
    assert '<table>' in run_sql('SELECT * FROM note', type='html').text
    assert '+---' in run_sql('SELECT * FROM note', type='string_table').text
    assert run_sql('SELECT * FROM note WHERE id = 9', type='html').text == 'No results found.'
    assert run_sql("SELECT '100%' AS a, '%s' AS b").json == {'data': [{'a': '100%', 'b': '%s'}]}
    assert run_sql('EXPLAIN SELECT * FROM note').status_code == 200


@pytest.mark.parametrize('query', [
    'DELETE FROM note',
    'DELETE FROM note RETURNING *',
    'SET TRANSACTION READ ONLY;\nDELETE FROM note',
    'WITH gone AS (DELETE FROM note RETURNING *) SELECT * FROM gone',
    'SELECT 1; DELETE FROM note',
    'COMMIT; DELETE FROM note',
    'SET TRANSACTION READ ONLY; COMMIT; DELETE FROM note',
    'SET TRANSACTION READ WRITE; DELETE FROM note',
    "SELECT 'a\\'; COMMIT; DELETE FROM note; --'",  # One statement for some parsers, three for PostgreSQL.
    'DO $$ BEGIN COMMIT; DELETE FROM note; END $$',
    'EXPLAIN ANALYZE DELETE FROM note',
    'DROP TABLE note',
])
def test_changes_are_refused_by_default(run_sql, count_notes, query):
    answer = run_sql(query)
    assert answer.status_code == 400
    assert '"allow_changes": true' in answer.json['error']
    assert count_notes() == 2


def test_query_cannot_make_the_transaction_writable(run_sql, count_notes):
    answer = run_sql("SELECT set_config('transaction_read_only', 'off', false)")
    assert answer.status_code == 500 and 'read-write mode' in answer.json['error']

    # A default for later transactions neither lasts nor helps.
    assert run_sql("SELECT set_config('default_transaction_read_only', 'off', false)").status_code == 200
    assert run_sql('DELETE FROM note RETURNING *').status_code == 400
    assert count_notes() == 2


def test_settings_do_not_reach_the_next_request(run_sql):
    before = run_sql('SHOW search_path').json
    assert run_sql("SELECT set_config('search_path', 'nowhere', false)").status_code == 200
    assert run_sql('SHOW search_path').json == before


def test_changes_need_the_flag(run_sql, count_notes):
    for not_true in ('true', 1, None):
        assert run_sql('DELETE FROM note WHERE id = 1', allow_changes=not_true).status_code == 400
    assert count_notes() == 2

    answer = run_sql('DELETE FROM note WHERE id = 1', allow_changes=True)
    assert (answer.status_code, answer.json) == (200, {'data': [{'Status': 'Execution successful, no results returned.'}]})
    assert count_notes() == 1
    assert run_sql('DELETE FROM note RETURNING id', allow_changes=True).json == {'data': [{'id': 2}]}
    assert count_notes() == 0


def test_wrong_sql_is_explained(run_sql):
    answer = run_sql('SELECT nope FROM note')
    assert answer.status_code == 500 and 'column "nope" does not exist' in answer.json['error']


def test_only_for_admins(client, sign_in):
    assert client.post('/api/debug/sql', json={'query': 'SELECT 1'}).status_code == 401
    sign_in(permission=1)
    assert client.post('/api/debug/sql', json={'query': 'SELECT 1'}).status_code == 403
