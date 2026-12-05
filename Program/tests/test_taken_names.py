"""A new person is never given a name the story already has, nor a given name one letter from one."""
from itertools import combinations

from companion import drafting
from companion.world import generators, naming, newcomers

CITY = naming.DEFAULT_CITY


def test_one_letter_apart_is_a_change_an_added_or_a_dropped_letter():
    for a, b in (('tina', 'gina'), ('jon', 'john'), ('maria', 'mari'), ('ann', 'ann'), ('anna', 'ana')):
        assert naming.one_apart(a, b) and naming.one_apart(b, a), (a, b)
    for a, b in (('maria', 'moira'), ('tina', 'gino'), ('al', 'alex'), ('rose', 'eros')):
        assert not naming.one_apart(a, b) and not naming.one_apart(b, a), (a, b)


def test_taken_reads_names_from_people_and_from_the_text_the_story_is_told_in():
    taken = naming.Taken(['José Ito'], 'She met Maria at the shop. The owner knows Maria’s brother Dale.')
    assert taken.has('Ito') and taken.has('Jose') and taken.has('Dale') and not taken.has('Hall')
    assert taken.near('Maria') and taken.near('Marla') and taken.near('Dane') and taken.near('Josie')
    assert not taken.near('Martha') and not taken.near('Olivia')
    # A family name may be a letter from another, as real ones are.
    assert not taken.has('Itoh')


def test_a_word_that_only_starts_sentences_is_not_matched_a_letter_apart():
    taken = naming.Taken(seen='The door was open. She said I should wait. When I did, Wren came.')
    assert not taken.near('Theo') and not taken.near('Shea') and not taken.near('Li') and not taken.near('Vi')
    assert taken.near('Wren') and taken.near('Oren')


def test_a_name_without_taken_is_what_its_seed_always_gave():
    assert generators.name(CITY, seed='resident-7', age=40) == generators.name(CITY, seed='resident-7', age=40,
                                                                               taken=naming.Taken())


def test_a_taken_name_is_drawn_again_one_part_at_a_time():
    for index in range(30):
        first = generators.name(CITY, seed=f'again-{index}', age=35)
        other = generators.name(CITY, seed=f'again-{index}', age=35, taken=naming.Taken([first['given']]))
        assert other['given'] != first['given'] and not naming.one_apart(naming.plain(other['given']),
                                                                         naming.plain(first['given']))
        assert other['family'] == first['family'], 'Only the part that clashed is drawn again.'
        other = generators.name(CITY, seed=f'again-{index}', age=35, taken=naming.Taken([first['family']]))
        assert other['family'] != first['family'] and other['given'] == first['given']


def test_a_relative_keeps_the_family_name_the_story_has():
    taken = naming.Taken(['Dana Okafor'])
    assert generators.name(CITY, seed='kin', family='Okafor', age=30, taken=taken)['family'] == 'Okafor'


def test_people_drawn_together_have_no_twins():
    taken = naming.Taken()
    people = [generators.name(CITY, seed=f'crowd-{index}', age=20 + index, taken=taken) for index in range(40)]
    for a, b in combinations(people, 2):
        assert not naming.one_apart(naming.plain(a['given']), naming.plain(b['given'])), (a['full'], b['full'])
        assert a['family'] != b['family'], (a['full'], b['full'])
    # Without it the same forty do repeat, so the check above is not passing by luck.
    plain = [generators.name(CITY, seed=f'crowd-{index}', age=20 + index)['given'] for index in range(40)]
    assert any(naming.one_apart(naming.plain(a), naming.plain(b)) for a, b in combinations(plain, 2))


def offered(version: dict, **more) -> list[str]:
    line = newcomers.context_line(None, version, 'timeline-1', **more)[1]
    return [item.split(' (about')[0] for item in line.removeprefix('- ').split(', ')]


def test_newcomer_names_are_none_the_companion_their_people_or_the_conversation_has():
    version = {'definition': {'name': 'Priya Shah'}}
    before = offered(version)
    first, second, third = (before[index].split() for index in range(3))
    version['definition']['background'] = f'Her brother {first[0]} lives nearby.'
    after = offered(version, known=[f'{second[0]} Whitlock'], seen=f'I ran into {third[1]} today.')
    assert len(after) == len(before)
    given, family = {name.split()[0] for name in after}, {name.split()[-1] for name in after}
    assert first[0] not in given and second[0] not in given and third[1] not in family
    assert after[3:] == before[3:], 'Names that clash with nothing stay as they were.'


def test_draft_names_are_none_the_users_words_already_give_someone():
    plain = drafting.names_text(None, 'draft-1', '34')
    name = plain.split('where they live: ')[1].split(',')[0].split()[0]
    told = drafting.names_text(None, 'draft-1', '34', f'She works with her sister {name} at a bakery.')
    assert f' {name} ' not in told.replace(',', ' ').replace('.', ' ')
