"""What they're working toward API: the companion's long aim as it stands today (companion/life/aims.py) and what
the player changes about it on the Character page (companion/life/aim_changes.py)."""
from fastapi import APIRouter, Request
from pydantic import Field

from companion.characters import require_current
from companion.life import aim_changes, storylines
from companion.models import Input

router = APIRouter(prefix='/api/life/working-toward')


class AimUpdate(Input):
    """One change at a time."""
    # Their aim in the player's own words; with none, this becomes it.
    text: str | None = Field(default=None, min_length=1, max_length=aim_changes.MOST_WORDS)
    # How far along: 0 just beginning to 4 achieved.
    stage: int | None = Field(default=None, ge=0, le=4)
    # Something else from the bank.
    another: bool = False
    # They let it go; something new follows after a quiet spell.
    clear: bool = False
    # Undo: the id of the aim the player ended today.
    restore: str | None = Field(default=None, max_length=64)


@router.get('')
def read_aim(request: Request):
    """What they are working toward today: the aim, its stage, what moved it lately, and the ones before it."""
    database = request.app.state.database
    with database.connect() as connection:
        companion = require_current(connection)
        today = storylines.local_today(companion, database.clock.now())
        return aim_changes.shown(connection, companion['active_timeline_id'], today)


@router.put('')
def update_aim(request: Request, body: AimUpdate):
    """The player's change: their own words, how far along, another one, clearing it, or undoing that."""
    database = request.app.state.database
    with database.connect(write=True) as connection:
        return aim_changes.change(connection, require_current(connection), database.clock.now(), text=body.text,
                                  stage=body.stage, another_one=body.another, cleared=body.clear,
                                  restored=body.restore)
