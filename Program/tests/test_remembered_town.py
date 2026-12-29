"""Residents kept between uses (companion/world/remembered.py) are always who a fresh look would find."""
import json
from datetime import date, timedelta

import pytest

from companion import dating
from companion.world import catalog, mix, remembered, townsfolk, turnover
from companion.world import dating as rules

DAY = date(2027, 6, 1)


def look(data, day=DAY):
    hoods = [hood['id'] for hood in data['neighborhoods']][:3]
    return json.dumps([townsfolk.residents(data, hood, named, day) for hood in hoods for named in (False, True)])


def fresh(data, day=DAY):
    remembered.forget()
    return look(data, day)


@pytest.mark.parametrize('city_id', ['baltimore', 'camelot', 'grandport'])
def test_a_second_look_works_nobody_out_again(city_id, monkeypatch):
    data = catalog.city(city_id) | {'town': 'theirs'}
    first = look(data)
    monkeypatch.setattr(townsfolk, 'resident', None)
    monkeypatch.setattr(townsfolk, 'introduced', None)
    assert look(dict(data)) == first


def test_any_change_to_the_town_is_seen_at_once(monkeypatch):
    monkeypatch.setattr(turnover, 'ACTIVE', True)
    data = catalog.city('baltimore') | {'town': 'theirs'}
    seen = {look(data)}
    first = townsfolk.residents(data, data['neighborhoods'][0]['id'], day=DAY)[0]
    others = [data | {'town': 'another'}, data | {'you': first['key']}, data | {'places': data['places'][5:]},
              data | {'called': {first['key']: f"{first['name']} Someone-Else"}}]
    for other in others:
        found = look(other)
        assert found == fresh(other) and found not in seen
        seen.add(found)
        look(data)
    later = look(data, DAY + timedelta(days=700))
    assert later == fresh(data, DAY + timedelta(days=700)) and later not in seen
    look(data)
    monkeypatch.setattr(turnover.STATE, 'pace', 3)
    assert look(data) == fresh(data) and look(data) not in seen
    look(data)
    with mix.using({'women': 90}):
        found = look(data)
        assert found == fresh(data) and found not in seen


def test_changing_someone_found_changes_nobody_kept():
    data = catalog.city('baltimore')
    before = look(data)
    for person in townsfolk.residents(data, data['neighborhoods'][0]['id'], day=DAY):
        person['name'] = 'Changed'
    assert look(data) == before


def test_a_glimpse_says_the_same_as_the_whole_person():
    for city_id in ('baltimore', 'grandport'):
        data = catalog.city(city_id)
        hood = data['neighborhoods'][0]['id']
        for index in range(150):
            whole, seen = townsfolk.resident(data, hood, index), townsfolk.glimpse(data, hood, index)
            assert seen.items() <= whole.items()
            assert rules.on_app(seen, data, DAY) == rules.on_app(whole, data, DAY)
    assert dating.work_out(catalog.city('camelot'), DAY)
