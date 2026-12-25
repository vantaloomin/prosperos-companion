"""What a full context keeps (companion/memory/packing.py): what matters, not what was offered first."""
from companion.memory import context, packing
from companion.memory.budget import token_estimate
from companion.memory.context import HEADINGS, RECENT_MESSAGES, WINDOW_STEP, Packet, render

SYSTEM = set(HEADINGS) | {'character'}
WINDOW = (RECENT_MESSAGES, WINDOW_STEP)


def turn(index: int, text: str, role: str = 'user') -> dict:
    return {'id': f't{index}', 'role': role, 'text': text}


def filled(budget: int, facts: int = 60, people=('Kiri Zhou', 'Nao Zhou', 'Kenji Yaro'), recalled: int = 4) -> Packet:
    """A packet offered the way `context.fill` offers: the long list about the user first, the people after."""
    packet = Packet(budget)
    packet.require('character', 'v1', 'You are Mya. ' * 20)
    packet.require('time', 'clock', 'Your local time: 20:19.')
    packet.offer('where', 'visit', "- Right now you are over at the user's place.")
    for index in range(facts):
        packet.offer('profile', f'fact{index}', f'- User fact: Thing {index}: likes thing number {index} a great deal',
                     (True, packing.latest(f'2026-11-{index % 28 + 1:02d}')))
    packet.offer('commitments', 'plan', '- Plan: Dinner: dinner at your place on Monday [proposed]',
                 packing.memory_rank('commitments', {'applies_from': '2026-12-07'}, '2026-12-06'))
    packet.offer('circle', 'ma', '- Lestara (mother): seamstress, warm and unimpressed.')
    for name in people:
        packet.offer('townsfolk', name, f"- {name}, about 60, chambermaid at Salt Wind Inn: hopeful. You've met once.")
    packet.offer('wardrobe', 'coat', '- Coats: a brown waxed cape; a madder-red waxed cape.')
    for index in range(recalled):
        packet.offer('recalled', f'memory{index}', f'- Shared experience: a walk by the river, time {index}')
    return packet


def test_a_context_with_room_is_left_as_it_was():
    packet, conversation = filled(100_000), [turn(1, 'Hi!')]
    before = render(packet, conversation)
    assert not packet.omitted
    assert context.repacked(packet, conversation, conversation, [], 'Hi!', 'UTC') is conversation
    assert render(packet, conversation) == before


def test_the_people_and_the_plans_stay_when_the_long_list_about_the_user_does_not_fit():
    recent = [turn(index, 'So the thing about the garden is this.') for index in range(4)]
    packet = filled(900)
    first_fit = render(packet, recent)
    # Offered first, the list about the user took the room: nobody the companion knows is in the prompt.
    assert 'Lestara' not in first_fit['system'] and 'Dinner' not in first_fit['system']
    kept = packing.repack(packet, recent, SYSTEM, WINDOW)
    again = render(packet, kept)
    assert all(text in again['system'] for text in ('Lestara (mother)', 'Kiri Zhou', 'Kenji Yaro', 'Dinner: dinner'))
    assert "over at the user's place" in again['note'] and 'a walk by the river' in again['note']
    assert kept == recent and packet.used <= packet.budget
    # The list about the user gave way, its newest lines last, and what only adds colour went before it did.
    assert 0 < len(packet.included['profile']) < 60 and len(packet.omitted['profile']) == 60 - len(packet.included['profile'])
    assert 'fact27' in packet.included['profile'] and 'fact0' in packet.omitted['profile']
    assert packet.omitted['wardrobe'] == ['coat']
    # Lines stay in the order they were offered, whatever order they were picked in.
    shown = [line for line in again['system'].split('\n') if line.startswith('- User fact')]
    assert shown == sorted(shown, key=lambda line: int(line.split()[4].rstrip(':')))


def test_plans_ahead_go_before_plans_whose_day_has_passed_and_the_nearest_first():
    now = '2026-12-06T19:00:00+00:00'
    plans = [{'applies_from': start} for start in ('2026-11-02', '2026-12-05', '2026-12-07', '2027-01-04', None)]
    ranked = sorted(plans, key=lambda plan: packing.memory_rank('commitments', plan, now))
    assert [plan['applies_from'] for plan in ranked] == ['2026-12-07', '2027-01-04', None, '2026-12-05', '2026-11-02']
    facts = [{'pinned': False, 'stated_at': '2026-11-01'}, {'pinned': True, 'stated_at': '2026-10-01'},
             {'pinned': False, 'stated_at': '2026-12-01'}]
    ranked = sorted(facts, key=lambda fact: packing.memory_rank('profile', fact, now))
    assert [fact['stated_at'] for fact in ranked] == ['2026-10-01', '2026-12-01', '2026-11-01']


def test_someone_the_last_turns_name_keeps_their_line():
    people = [f'Person{index} Yaro' for index in range(30)] + ['Kiri Zhou']
    quiet = [turn(1, 'How was the shift?'), turn(2, 'Long.', 'companion')]
    asked = [*quiet, turn(3, "who's this Kiri you ran into tonight?")]
    packet = filled(700, facts=0, people=people, recalled=0)
    packing.repack(packet, quiet, SYSTEM, WINDOW)
    assert 'Kiri Zhou' in packet.omitted['townsfolk']  # Too many people for the room, and nobody asked after her.
    packet = filled(700, facts=0, people=people, recalled=0)
    kept = packing.repack(packet, asked, SYSTEM, WINDOW)
    assert 'Kiri Zhou' in packet.included['townsfolk'] and kept[-1]['id'] == 't3'


def test_the_system_prompt_does_not_change_with_this_replys_notes_or_a_new_turn():
    def built(recalled: int, turns: int) -> dict:
        recent = [turn(index, 'So the thing about the garden is this. ' * 3) for index in range(turns)]
        packet = filled(1200, recalled=recalled)
        return render(packet, packing.repack(packet, recent, SYSTEM, WINDOW))
    first, second = built(2, 21), built(9, 23)
    assert first['system'] == second['system'] and first['note'] != second['note']
    assert '- User fact' in first['system']


def test_the_newest_turns_and_this_replys_facts_both_get_room():
    recent = [turn(index, f'Message {index}. ' + 'And then what happened? ' * 12) for index in range(20)]
    packet = filled(1000, facts=0, recalled=6)
    kept = packing.repack(packet, recent, SYSTEM, WINDOW)
    assert 0 < len(kept) < 20 and kept == recent[-len(kept):]
    assert packet.included['conversation'] == [message['id'] for message in kept]
    assert packet.omitted['conversation'] == [message['id'] for message in recent[:-len(kept)]]
    assert packet.included['recalled']
    assert packet.used <= packet.budget


def test_the_message_being_answered_is_kept_before_anything_else():
    long = turn(3, 'A very long message. ' * 120)
    recent = [turn(1, 'And then what happened? ' * 12), turn(2, 'So the thing is this. ' * 12, 'companion'), long]
    packet = filled(token_estimate(long['text']) + 150)
    kept = packing.repack(packet, recent, SYSTEM, WINDOW)
    assert [message['id'] for message in kept] == ['t3'] and packet.used <= packet.budget
    assert packet.omitted['conversation'] == ['t1', 't2'] and packet.omitted['profile']


def test_a_section_stops_at_its_ceiling_and_at_the_most_lines_it_may_have():
    packet = Packet(2000)
    packet.require('character', 'v1', 'You are Mya.')
    for index in range(40):
        packet.offer('lore', f'lore{index}', f'- The old kingdom, part {index}: ' + 'stone and salt. ' * 6)
    for index in range(40):
        packet.offer('profile', f'fact{index}', f'- User fact: Thing {index}: ' + 'likes it a great deal. ' * 6)
    for index in range(6):
        packet.offer('library', f'page{index}', f'- A passage about boats, {index}.')
    packing.repack(packet, [turn(1, 'Hi!')], SYSTEM, WINDOW, {'library': 3})
    spent = sum(token_estimate(line) for line in packet.sections['lore'])
    assert 0 < spent <= packing.CEILINGS['lore'] * packet.budget
    assert len(packet.included['library']) == 3 and packet.included['profile']


def test_what_is_known_about_the_user_comes_back_when_the_message_asks_about_it():
    facts = [{'id': f'fact{index}', 'subject': f'Thing {index}', 'value': f'likes thing number {index} a great deal',
              'pinned': False, 'stated_at': f'2026-11-{index % 28 + 1:02d}', 'layer': 'user_fact', 'boundary': 0,
              'applies_from': None, 'applies_until': None, 'plan_status': None} for index in range(60)]
    facts[3] |= {'subject': 'Bedroom', 'value': 'the bed stands where the stars show while falling asleep'}
    recent = [turn(1, 'do you remember how my bed is set up in my bedroom?')]
    packet = Packet(700)
    packet.require('character', 'v1', 'You are Mya. ' * 20)
    for fact in facts:
        packet.offer('profile', fact['id'], context.memory_text(fact), packing.memory_rank('profile', fact, '2026-12-06'))
    kept = context.repacked(packet, recent, recent, facts, recent[0]['text'], 'UTC')
    built = render(packet, kept)
    assert 'fact3' in packet.omitted['profile'] and 'stars' not in built['system']
    assert 'fact3' in packet.included['recalled'] and 'Bedroom: the bed stands where the stars show' in built['note']


def test_lore_that_came_up_and_a_plan_just_made_are_packed_together():
    """Both are this reply's notes, one ranked by a score and the other by a date (1.7.1: every reply failed with
    "'<' not supported between instances of 'float' and 'str'" once the context was too small for everything)."""
    packet, now = filled(900), '2026-12-25T18:00:00+00:00'
    packet.offer('commitments+', 'new-plan', '- Plan: Skating: skating on Saturday',
                 packing.memory_rank('commitments', {'applies_from': '2026-12-26'}, now))
    packet.offer('profile+', 'new-fact', '- User fact: Skates: owns a pair of skates',
                 packing.memory_rank('profile', {'pinned': True, 'stated_at': '2026-12-25'}, now))
    packet.offer('lore_now', 'second', '- The rink: open until ten.', (0, -0.5, 1))
    packet.offer('lore_now', 'best', '- The lake: frozen since Monday.', (0, -1.5, 0))
    packet.offer('lore_now', 'moment', '- Midwinter: lanterns on the ice.', (1, 0, 0))
    recent = [turn(1, 'Shall we go skating by the lake?')]
    packing.repack(packet, recent, SYSTEM, WINDOW)
    assert packet.used <= packet.budget
    assert 'new-plan' in packet.included['commitments'] and 'best' in packet.included['lore_now']
    order = [offer.identity for offer in packing.tiered(packet.offers, ()) if offer.section == 'lore_now']
    assert order == ['best', 'second', 'moment']
