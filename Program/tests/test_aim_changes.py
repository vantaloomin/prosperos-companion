"""What the player changes about what they are working toward (companion/life/aim_changes.py), and where an aim
shows outside the chat: Our year so far and the Feed (companion/life/aim_words.py)."""
from datetime import timedelta

import pytest
from conftest import reconcile, set_life
from test_aims import TODAY, chapter, connect, give, happen, logged, make, shown, stage_today, walk_to

from companion.characters import require_current
from companion.life import aim_changes, aim_words, aims, scrapbook, social

AIM = 'being the one trusted with the big jobs at work'


@pytest.fixture
def nell(client, monkeypatch):
    return make(client, monkeypatch, 'Nell is a registered nurse in Baltimore.')


def put(client, status=200, **body):
    response = client.put('/api/life/working-toward', json=body)
    assert response.status_code == status, response.text
    return response.json()


def news(client, clock):
    with connect(client, write=False) as connection:
        return aim_words.news_due(connection, require_current(connection), clock.now())


def year(client, low, high):
    with connect(client, write=False) as connection:
        return aim_words.year_items(connection, require_current(connection), low.isoformat(), high.isoformat(), 'Nell')


def posts(client, low, high):
    days = [low + timedelta(days=offset) for offset in range((high - low).days + 1)]
    with connect(client, write=False) as connection:
        return aim_words.feed_posts(connection, require_current(connection), days, 'UTC')


def test_the_players_words_are_read_as_an_aim():
    assert aim_changes.cleaned('  To run a marathon in under four hours. ') == 'running a marathon in under four hours'
    assert aim_changes.cleaned('Making her mother proud') == 'making their mother proud'
    assert aim_changes.cleaned('A place of his own!') == 'a place of their own'
    assert aim_changes.cleaned('NASA flight school') == 'NASA flight school'
    assert aim_changes.cleaned('Paris, for a year') == 'Paris, for a year'


def test_the_stage_set_by_hand_stands_and_is_never_news(client, nell, clock):
    reconcile(client)
    give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    assert shown(client)['stages'] == list(aims.STAGES) and shown(client)['undo'] is None
    found = put(client, stage=2)
    assert (found['aim']['stage'], found['aim']['stage_text'], found['aim']['stage_on']) == \
        (2, aims.STAGES[2], TODAY.isoformat())
    assert found['aim']['lately'] == [
        {'on': TODAY.isoformat(), 'kind': 'stage', 'text': aims.STAGES[2], 'stage': 2, 'by_you': True}]
    # The chat knows how far along they are and names no step for it; nobody is texted, posted to or proud of it.
    with connect(client, write=False) as connection:
        companion = require_current(connection)
        [(_key, line)] = aim_words.context_lines(connection, companion['active_timeline_id'], clock.now(), 'UTC')
    assert line == f'- {AIM[:1].upper()}{AIM[1:]}. You set your mind on it this month and you are about halfway ' \
                   'there. You are not there yet.'
    assert news(client, clock) == [] and year(client, TODAY, TODAY) == []
    # The same stage again changes nothing, and their life goes on from where it was set.
    assert put(client, stage=2)['aim']['lately'] == found['aim']['lately']
    happen(client, 'project', TODAY + timedelta(days=1), 'wrapped up the rota; it went well')
    walk_to(client, clock, TODAY + timedelta(days=1))
    assert [row['kind'] for row in shown(client)['aim']['lately']] == ['step', 'stage']
    assert shown(client)['aim']['lately'][0]['by_you'] is False


def test_in_their_own_words_it_keeps_how_far_along_it_is(client, nell, clock, monkeypatch):
    reconcile(client)
    old = give(client, 'trusted-with-the-big-jobs', day=TODAY - timedelta(days=90), months=[30, 30])
    put(client, stage=1)
    aim = put(client, text='To run a marathon in under four hours.')['aim']
    assert (aim['id'], aim['text'], aim['kind'], aim['source']) == \
        (old['id'], 'running a marathon in under four hours', 'body', 'user')
    assert (aim['stage'], aim['since']) == (1, old['since'])
    # Words their life has a way toward are moved by it; with none, they stand where the player sets them.
    assert aim['moves'] is True
    monkeypatch.setattr(aims, 'can', lambda *_args: False)
    still = put(client, text='making her mother proud')['aim']
    assert (still['text'], still['stage'], still['moves']) == ('making their mother proud', 1, False)
    assert put(client, text='hm', status=422)['detail'] == 'Say what they are working toward in a few words.'
    assert logged(client, 'cleared') == [] and shown(client)['past'] == []


def test_what_moved_it_before_stays_with_the_words_it_had_then(client, nell, clock):
    reconcile(client)
    aim = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    reached = stage_today(client, clock, aim).date()
    assert len(news(client, clock)) == 1 and shown(client)['aim']['lately'][0]['kind'] == 'stage'
    found = put(client, text='to run a marathon')['aim']
    assert (found['text'], found['stage'], found['lately']) == ('running a marathon', 1, [])
    # The chat keeps how far along they are and ties no old step to the new words; the old step is not news of it.
    with connect(client, write=False) as connection:
        companion = require_current(connection)
        [(_key, line)] = aim_words.context_lines(connection, companion['active_timeline_id'], clock.now(), 'UTC')
    assert line == '- Running a marathon. You set your mind on it this month and you are gaining ground. You are ' \
                   'not there yet.'
    assert news(client, clock) == []
    # Their year still tells the stage they reached, of what it was then. The same words again change nothing.
    assert year(client, TODAY, reached) == [{'date': reached.isoformat(), 'text': f'Nell made a real start on {AIM}'}]
    put(client, text='Running a marathon')
    put(client, text='to swim the bay')
    assert year(client, TODAY, reached) == [{'date': reached.isoformat(), 'text': f'Nell made a real start on {AIM}'}]


def test_with_nothing_on_their_mind_the_players_words_become_it(client, nell, clock):
    reconcile(client)
    give(client, 'trusted-with-the-big-jobs')
    assert put(client, clear=True)['aim'] is None
    aim = put(client, text='opening a bakery of her own')['aim']
    assert (aim['text'], aim['source'], aim['stage'], aim['since']) == \
        ('opening a bakery of their own', 'user', 0, TODAY.isoformat())
    # The quiet spell clearing began is over: this is what they are working toward from now on.
    walk_to(client, clock, TODAY + timedelta(days=200))
    assert shown(client)['aim']['id'] == aim['id']


def test_asking_for_another_picks_one_that_fits_and_it_can_be_undone(client, nell, clock):
    reconcile(client)
    old = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    put(client, stage=2)
    found = put(client, another=True)
    assert found['aim']['id'] != old['id'] and found['aim']['text'] != AIM and found['aim']['source'] == 'seeded'
    assert found['undo'] == old['id']
    assert [(row['text'], row['status']) for row in found['past']] == [(AIM, 'cleared')]
    # Another again, then undo twice: one step back each time, to the one they began with.
    again = put(client, another=True)
    assert again['aim']['text'] not in (AIM, found['aim']['text']) and again['undo'] == found['aim']['id']
    assert put(client, restore=old['id'], status=409)['detail'] == 'They are working toward something else now.'
    back = put(client, restore=again['undo'])
    assert back['aim']['id'] == found['aim']['id'] and back['undo'] == old['id']
    first = put(client, restore=old['id'])
    assert (first['aim']['id'], first['aim']['stage'], first['undo'], first['past']) == (old['id'], 2, None, [])


def test_undo_brings_it_back_as_it_stood(client, nell, clock):
    reconcile(client)
    old = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    put(client, stage=2)
    replaced = put(client, another=True)
    back = put(client, restore=replaced['undo'])
    assert (back['aim']['id'], back['aim']['stage'], back['undo'], back['past']) == (old['id'], 2, None, [])
    assert [row['kind'] for row in logged(client)] == ['picked', 'stage']
    # Cleared, then undone; set to achieved, then undone.
    cleared = put(client, clear=True)
    assert cleared['aim'] is None and cleared['undo'] == old['id'] and cleared['past'][0]['status'] == 'cleared'
    assert put(client, restore=old['id'])['aim']['stage'] == 2
    done = put(client, stage=4)
    assert done['aim'] is None and done['undo'] == old['id'] and done['past'][0]['status'] == 'achieved'
    assert news(client, clock) == [] and posts(client, TODAY, TODAY) == [] and year(client, TODAY, TODAY) == []
    assert put(client, restore=old['id'])['aim']['stage'] == 2
    assert [row['kind'] for row in logged(client)] == ['picked', 'stage']
    # Tomorrow it is too late to undo, and after a quiet spell their life picks something new by itself.
    put(client, clear=True)
    walk_to(client, clock, TODAY + timedelta(days=1))
    assert shown(client)['undo'] is None and shown(client)['aim'] is None
    walk_to(client, clock, TODAY + timedelta(days=aims.QUIET_AFTER_GIVING_UP[1] + 2))
    assert shown(client)['aim']['id'] != old['id']


def test_one_change_at_a_time_and_none_with_it_off(client, nell, clock):
    reconcile(client)
    give(client, 'trusted-with-the-big-jobs')
    assert put(client, stage=1, clear=True, status=422)['detail'] == 'Send one change at a time.'
    assert put(client, status=422)['detail'] == 'Send one change at a time.'
    assert put(client, restore='nothing', status=409)['detail'] == 'That cannot be undone.'
    put(client, clear=True)
    assert put(client, stage=1, status=409)['detail'] == 'They are not working toward anything right now.'
    set_life(client, aims_realism=0)
    assert put(client, another=True, status=409)['detail'] == \
        'What they are working toward is off in Settings > Realism.'


def test_our_year_so_far_tells_each_stage_getting_there_and_letting_go(client, nell, clock):
    reconcile(client)
    aim = give(client, 'promotion', stage=2)
    reached = stage_today(client, clock, aim).date()
    assert year(client, TODAY, reached) == [
        {'date': reached.isoformat(), 'text': 'Nell got within reach of a promotion at work'}]
    happen(client, 'promotion', reached + timedelta(days=5), 'promoted at work, with a raise of about 10%')
    walk_to(client, clock, reached + timedelta(days=5))
    got = (reached + timedelta(days=5)).isoformat()
    assert year(client, TODAY, reached + timedelta(days=5))[1:] == [
        {'date': got, 'text': 'Nell got there: a promotion at work'}]
    assert year(client, TODAY, reached - timedelta(days=1)) == []
    # It is part of their year on the page, in date order with their chapters.
    chapter(client, 'school', reached + timedelta(days=2), 'Nell went back to school')
    with connect(client, write=False) as connection:
        period = {'key': 'so-far', 'start': TODAY, 'end': reached + timedelta(days=5)}
        page = scrapbook.their_year(connection, require_current(connection), period, 'Nell')
    # Nell's birthday is seeded and can fall inside these days ("Nell turned 40"): read the aim and the chapter only.
    expected = ['Nell got within reach of a promotion at work', 'Nell went back to school',
                'Nell got there: a promotion at work']
    assert [item['text'] for item in page['items'] if item['text'] in expected] == expected


def test_an_aim_they_let_go_of_is_in_their_year_and_they_are_they(client, monkeypatch, clock):
    make(client, monkeypatch, 'Nell is a registered nurse in Baltimore. She keeps to herself.')
    reconcile(client)
    give(client, 'own-accounts')
    with connect(client) as connection:
        companion = require_current(connection)
        walk = aims.Walk(connection, companion, clock.now(), 2)
        aims.finish(walk, walk.aim, TODAY, 'ended', f"let go of {walk.aim['text']}", aims.QUIET_DAYS, 'a new job')
    [item] = year(client, TODAY, TODAY)
    assert item == {'date': TODAY.isoformat(),
                    'text': 'Nell let go of understanding their own accounts with nobody there to explain'}


def test_getting_there_is_a_post_of_their_own_in_the_feed(client, nell, clock):
    reconcile(client)
    give(client, 'promotion', stage=3)
    day = TODAY + timedelta(days=1)
    happen(client, 'promotion', day, 'promoted at work, with a raise of about 10%')
    walk_to(client, clock, day)
    [achieved] = logged(client, 'achieved')
    [post] = posts(client, TODAY, day)
    assert (post['kind'], post['author'], post['key']) == ('status', 'companion', f"aim:{achieved['id']}")
    assert post['content']['tone'] == 'good' and 'promoted at work' in post['content']['text']
    # Their friends congratulate them: never "Where is this?" under it.
    assert social.comment_pool('status', post['content'], 'someone', False) == social.COMMENTS['cheer']
    assert post['content']['text'] in [line.format(did='was promoted at work', short='Got promoted at work')
                                       for line in aim_words.GOT_THERE]
    assert post['occurs_at'][:13] >= f'{day.isoformat()}T17' and post['occurs_at'][:10] == day.isoformat()
    # It is in the Feed once the evening has come, and only once.
    clock.advance(timedelta(days=1))
    for _again in range(2):
        found = [item for item in client.get('/api/feed').json()['posts']
                 if item.get('text') == post['content']['text']]
        assert len(found) == 1
    set_life(client, aims_realism=0)
    assert posts(client, TODAY, day) == []
