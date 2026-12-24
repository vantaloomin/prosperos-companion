"""The hours their sheet says, moved with their week (1.7.1).

When the app moves a companion's week (companion/life/their_hours.py), the times their own words give for it move too:
a baker whose bio said "work starts at 4 AM" told the user "6 to 2" (1.7.0 review). Only a time that is the start or
end of one of their blocks before the move is theirs to move ("4 a.m.", "03:15", "four in the morning", "noon"); any
other time in the text stays. Rules only.
"""
import re

# Where their routine and work hours are told. Their background is their past, whatever hours it kept.
FIELDS = ('identity', 'routine')
WORDS = ('twelve', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven')
TIMES = re.compile(
    r'(?<![\d:.])(?P<hour>\d{1,2})(?::(?P<minute>[0-5]\d))?(?P<gap>\s?)(?P<half>[ap]\.?m\b\.?)'
    r'|(?<![\d:.])(?P<clock>[01]\d|2[0-3]):(?P<past>[0-5]\d)(?![\d:])(?!\s?[ap]\.?m\b)'
    rf"|\b(?P<word>{'|'.join(WORDS)}) (?:in the (?:morning|afternoon|evening)|at night)\b"
    r'|(?<=\bby )noon\b|(?<=\bat )noon\b|(?<=\baround )noon\b|(?<=\buntil )noon\b', re.IGNORECASE)


def part(hour: int) -> str:
    return 'in the morning' if hour < 12 else 'in the afternoon' if hour < 17 else 'in the evening' if hour < 21 \
        else 'at night'


def minute_of(found: re.Match) -> int | None:
    """The minute of the day a time names."""
    if found['hour']:
        hour = int(found['hour'])
        return None if not 1 <= hour <= 12 else (
            hour % 12 + 12 * found['half'].lower().startswith('p')) * 60 + int(found['minute'] or 0)
    if found['clock']:
        return int(found['clock']) * 60 + int(found['past'])
    if not found['word']:
        return 12 * 60
    hour, when = WORDS.index(found['word'].lower()), found.group(0).lower()
    late = 'morning' not in when and not ('night' in when and hour < 5)
    return (hour + 12 * late) * 60


def written(found: re.Match, total: int) -> str:
    """The moved time, written the way the old one was."""
    hour, minute = divmod(total, 60)
    if found['clock']:
        return f'{hour:02d}:{minute:02d}'
    if found['word'] and not minute:
        word = WORDS[hour % 12]
        return f"{word.capitalize() if found['word'][0].isupper() else word} {part(hour)}"
    half = found['half'] or 'PM'
    letter = 'p' if hour >= 12 else 'a'
    half = (letter.upper() if half[0].isupper() else letter) + half[1:]
    return f"{hour % 12 or 12}{f':{minute:02d}' if minute or found['minute'] else ''}{' ' if found['hour'] is None else found['gap']}{half}"


def moved(definition: dict, schedule: list[dict], by: int) -> dict[str, str]:
    """The fields of the sheet whose hours change when `schedule`, the week before the move, moves by `by` minutes."""
    if not by:
        return {}
    edges = {int(value[:2]) * 60 + int(value[3:5]) for block in schedule for value in (block['start'], block['end'])}

    def retold(found: re.Match) -> str:
        total = minute_of(found)
        return written(found, (total + by) % 1440) if total in edges else found.group(0)
    texts = {key: definition.get(key) or '' for key in FIELDS}
    return {key: said for key, text in texts.items() if (said := TIMES.sub(retold, text)) != text}
