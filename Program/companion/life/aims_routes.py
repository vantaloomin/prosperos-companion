"""What they're working toward API: the companion's long aim as it stands today (companion/life/aims.py)."""
from fastapi import APIRouter, Request

from companion.characters import require_current
from companion.life import aims, storylines

router = APIRouter(prefix='/api/life/working-toward')


@router.get('')
def read_aim(request: Request):
    """What they are working toward today: the aim, its stage, what moved it lately, and the ones before it."""
    database = request.app.state.database
    with database.connect() as connection:
        companion = require_current(connection)
        today = storylines.local_today(companion, database.clock.now())
        return aims.view(connection, companion['active_timeline_id'], today)
