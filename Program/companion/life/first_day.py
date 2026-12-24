"""What a companion has from their first day, kept when their clock is moved back a date.

Their home, wardrobe, hobbies and the rest start on the day it was where they lived when the companion was made. Someone
made in a European evening from a town on Tokyo time starts on what is still tomorrow in Paris, so moving them to Paris
time then would leave them owning nothing until midnight (a 1.7.0 tester's Yasuo). Whatever began or ended on their day
under the old clock counts for their day under the new one instead. Days already walked (hobby practice, housework) stay.
"""
from datetime import datetime

from companion.clock import zone

DATES = {'home_state': ('started',), 'home_items': ('since', 'until'), 'wardrobe_state': ('started',),
         'wardrobe_items': ('since', 'until'), 'upkeep_state': ('started', 'set_on'), 'grooming_state': ('started',),
         'hobbies': ('created_on', 'status_since')}


def follow_clock(connection, companion_id: str, before: str, after: str, now: datetime):
    """The companion's time zone went from `before` to `after`. Changes the app has drawn for the days ahead stay."""
    was, today = (now.astimezone(zone(name)).date().isoformat() for name in (before, after))
    if today >= was:
        return
    for table, columns in DATES.items():
        for column in columns:
            connection.execute(f'UPDATE {table} SET {column}=? WHERE {column}>? AND {column}<=? AND timeline_id IN '
                               '(SELECT id FROM timelines WHERE companion_id=?)', (today, today, was, companion_id))
