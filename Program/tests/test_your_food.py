"""What the user eats (companion/life/your_food.py): read from their own words, kept in the prompt, and followed by
what a companion makes for them."""
from datetime import date, timedelta

import pytest
from conftest import reconcile, send
from test_kitchen import day_for, kim  # noqa: F401  (the fixture)

from companion.characters import current
from companion.life import kitchen, your_food
from companion.memory import context, packing
from companion.providers.chat import Chunk

ABOUT = 'Strict carnivore diet (only animal products) due to health issues.'


@pytest.mark.parametrize('text, diet', [
    (ABOUT, 'carnivore'),
    ('Diet: can only eat meat, fish, and animal products due to health issues', 'carnivore'),
    ("I don't eat fruit, vegetables or grains", 'carnivore'),
    ('I just eat meat, eggs and butter', 'carnivore'),
    ("I'm vegan and love hiking", 'vegan'),
    ('My diet is vegetarian', 'vegetarian'),
    ('Pescatarian since college.', 'pescatarian'),
    # On some days, in the past, not yet, somebody else's or something else.
    ('I only eat meat on weekends', ''),
    ('I only eat meat substitutes', ''),
    ('I used to be vegan', ''),
    ('Diet: want to try the diet without dairy', ''),
    ('My sister is vegan', ''),
    ('I am not a vegetarian', ''),
    ('I grow carnivorous plants', ''),
    ("I don't eat fruits or vegetables", ''),
    ('Works nights as a paramedic, loves old films.', '')])
def test_a_diet_is_read_from_their_own_words(text, diet):
    assert your_food.diet_in(text) == diet


@pytest.mark.parametrize('text, avoids', [
    ('allergic to peanuts and shellfish', ['nuts', 'shellfish']), ('Allergy: gluten', ['gluten']),
    ("I can't have dairy", ['dairy']), ('I keep kosher', ['shellfish', 'pork']), ('Lactose intolerant', ['dairy']),
    ('want to try the diet without dairy', []), ('My brother is allergic to nuts', []), ('Loves cheese', [])])
def test_what_they_avoid_is_read_from_their_own_words(text, avoids):
    assert your_food.avoids_in(text) == avoids


@pytest.mark.parametrize('subject, theirs', [
    ('diet', True), ('allergy', True), ('food_preferences', True), ('dietary_restrictions', True),
    ('dogs_diet', False), ('food_affordability', False), ('favourite_food', False)])
def test_only_memories_about_their_own_eating_count(subject, theirs):
    assert bool(your_food.SUBJECT.match(subject)) == theirs


def persona(client, **changes):
    world = client.get('/api/worlds').json()
    response = client.patch(f"/api/worlds/personas/{world['persona']['id']}", json=changes)
    assert response.status_code == 200, response.text
    return response.json()['persona']


def remember(client, subject, value):
    response = client.post('/api/memories', json={'layer': 'user_fact', 'subject': subject, 'value': value})
    assert response.status_code in (200, 201), response.text


def eats(client):
    with client.app.state.database.connect() as connection:
        return your_food.of(connection, current(connection), client.app.state.database.clock.now())


def test_their_pick_wins_over_about_you_and_about_you_over_the_chat(client, kim):  # noqa: F811
    assert eats(client) == {'diet': '', 'avoids': []}
    remember(client, 'Diet', 'can only eat meat, fish, and animal products')
    assert eats(client)['diet'] == 'carnivore'
    shown = persona(client, about='Vegetarian, allergic to nuts.')
    assert shown['food_shown']['found'] == {'diet': 'vegetarian', 'avoids': ['nuts'], 'source': 'about'}
    assert eats(client) == {'diet': 'vegetarian', 'avoids': ['nuts']}
    shown = persona(client, diet='pescatarian', avoids=[])
    assert (shown['diet'], shown['avoids']) == ('pescatarian', [])
    assert eats(client) == {'diet': 'pescatarian', 'avoids': []}
    persona(client, diet='', avoids=None)  # Back to their words.
    assert eats(client) == {'diet': 'vegetarian', 'avoids': ['nuts']}


def test_the_prompt_says_it_with_who_they_are(client, kim):  # noqa: F811
    with client.app.state.database.connect() as connection:
        assert 'What they eat' not in (context.persona_text(connection) or '')
    persona(client, about=ABOUT)
    prompt = client.get('/api/context/preview').json()['prompt']
    assert '- What they eat: only animal products (meat, fish, eggs, dairy). No fruit, vegetables, grains' in prompt
    persona(client, avoids=['dairy', 'pork'])
    prompt = client.get('/api/context/preview').json()['prompt']
    assert '(meat, fish, eggs). No fruit' in prompt and 'never dairy or pork.' in prompt
    persona(client, diet='omnivore', avoids=[])
    assert 'What they eat' not in client.get('/api/context/preview').json()['prompt']


def test_a_diet_told_long_ago_stays_when_the_context_is_full():
    facts = [{'subject_key': 'coffee', 'pinned': False, 'stated_at': '2026-12-20'},
             {'subject_key': 'diet', 'pinned': False, 'stated_at': '2026-10-27'},
             {'subject_key': 'dogs_diet', 'pinned': False, 'stated_at': '2026-10-28'}]
    ranked = sorted(facts, key=lambda fact: packing.memory_rank('profile', fact, '2026-12-22'))
    assert [fact['subject_key'] for fact in ranked] == ['diet', 'coffee', 'dogs_diet']


def tags(name):
    """A dish's tags: none for a favourite in the user's own words, which no bank has."""
    return {dish['name']: dish['tags'] for path in kitchen.BANKS.glob('*.json')
            for dish in kitchen.bank(path.stem)['dishes']}.get(name, frozenset())


def test_what_they_make_for_the_user_is_something_the_user_can_eat(client, kim):  # noqa: F811
    client.patch('/api/life/kitchen', json={'diet': 'omnivore', 'skill': 3, 'bakes': True, 'favorites': ['lasagna']})
    persona(client, about=ABOUT)
    days = [date(2026, 10, 5) + timedelta(days=n) for n in range(40)]
    with day_for(client) as found:
        menus = [found.hosted(day, {'id': f'o{day}'}) for day in days]
        assert all('animal' in tags(menu['dish']) and menu['bake'] is None for menu in menus)
        assert len({menu['dish'] for menu in menus}) > 12
        # Their own dinners stay theirs.
        assert any('animal' not in tags(found.meal(day)['dish']) for day in days if found.meal(day)['dish'])
    client.patch('/api/life/kitchen', json={'skill': 0})
    with day_for(client) as found:
        ordered = {item['dish']: item['tags'] for item in kitchen.offered('modern-us', 'takeout', 'carnivore')}
        assert all('animal' in ordered[found.hosted(day)['takeout']['dish']] for day in days)


def test_two_who_eat_nothing_in_common_each_get_a_dish(client, kim):  # noqa: F811
    client.patch('/api/life/kitchen', json={'diet': 'vegan', 'skill': 3})
    persona(client, about=ABOUT)
    with day_for(client) as found:
        dish = found.hosted(date(2026, 10, 7))['dish']
    first = next(name for name in (dish['name'] for dish in kitchen.offered('modern-us', 'dishes', 'carnivore'))
                 if dish.startswith(f'{name} and ') and 'animal' in tags(name))
    assert 'vegan' in tags(dish.removeprefix(f'{first} and '))


def test_a_dinner_planned_before_they_said_so_gets_a_new_menu(client, kim, provider, clock):  # noqa: F811
    client.patch('/api/life/kitchen', json={'diet': 'vegetarian', 'skill': 2})
    provider.replies.append([Chunk('Yes! Come over.'), Chunk('', 'stop')])
    send(client, 'Can I come over for dinner Wednesday?', 'client-food-1')

    def menu():
        [outing] = client.get('/api/life/outings').json()['outings']
        return outing['place']['menu']
    before = menu()
    clock.advance(timedelta(minutes=5))
    reconcile(client)
    assert menu() == before
    client.patch('/api/life/kitchen', json={'diet': 'omnivore'})
    persona(client, diet='carnivore')
    clock.advance(timedelta(minutes=5))
    reconcile(client)
    after = menu()
    assert after['dish'] != before['dish'] and 'animal' in tags(after['dish'])
    clock.advance(timedelta(minutes=5))
    reconcile(client)
    assert menu() == after


def test_a_companion_can_eat_only_animal_products_too(client, kim):  # noqa: F811
    # Nothing avoided: about 1 in 17 companions has an allergy, and one off dairy keeps oat milk.
    client.patch('/api/life/kitchen', json={'diet': 'omnivore', 'avoids': [], 'favorites': ['pasta e fagioli', 'smoked beef brisket']})
    view = client.patch('/api/life/kitchen', json={'diet': 'carnivore'}).json()
    assert 'they only eat animal products' in view['summary']
    assert view['favorites'] == ['smoked beef brisket']
    assert {item['name'] for item in view['pantry']} == {'coffee', 'eggs', 'milk'}
    with day_for(client) as found:
        meals = [found.meal(date(2026, 10, 5) + timedelta(days=n)) for n in range(30)]
    assert all('animal' in tags(meal['dish']) for meal in meals if meal['dish'])
