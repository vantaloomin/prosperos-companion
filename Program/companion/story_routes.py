"""Story mode API (companion/story.py, docs/story.md)."""
from fastapi import APIRouter, Request
from pydantic import Field

from companion import story, story_around
from companion.models import Input

# The Story is part of every world (1.5): no switch, so the API is always there.
router = APIRouter(prefix='/api/story')


class StoryMessage(Input):
    text: str = Field(min_length=1, max_length=40000)
    client_id: str = Field(min_length=8, max_length=100)


class StoryScene(Input):
    city_id: str = Field(min_length=1, max_length=80)
    place_id: str | None = Field(None, min_length=1, max_length=80)
    # The companions who come along, when the user chose (companion/story_partings.py); left out, rules pick.
    coming: list[str] | None = Field(None, max_length=50)


@router.get('')
def read(request: Request):
    return story.story(request.app.state.database)


@router.get('/around')
def around(request: Request):
    """Who is where in the story's city right now, and who the user could look for (companion/story_around.py)."""
    return story_around.around(request.app.state.database)


@router.get('/visits')
def visits(request: Request):
    """The main companion's finished visits, for a line each in their 1:1 chat (companion/story_visits.py)."""
    from companion import story_visits
    from companion.characters import current
    with request.app.state.database.connect() as connection:
        companion = current(connection)
        return {'visits': story_visits.chat_lines(connection, companion) if companion else []}


@router.put('/scene')
def move(request: Request, body: StoryScene):
    return story.move(request.app.state.database, body.city_id, body.place_id, body.coming)


@router.post('/stay')
def stay(request: Request):
    """Stay where the story was before its latest lines took it somewhere else (companion/story_walk.py)."""
    return story.stay(request.app.state.database)


class StoryParting(Input):
    companion_id: str = Field(min_length=1, max_length=80)


@router.post('/part')
def part(request: Request, body: StoryParting):
    """Part ways with a companion in the scene and stay put (companion/story_partings.py)."""
    return story.part(request.app.state.database, body.companion_id)


class StoryPerson(Input):
    key: str = Field(min_length=1, max_length=200)


@router.post('/find')
def find(request: Request, body: StoryPerson):
    return story.find(request.app.state.database, body.key)


class StoryPlan(Input):
    outing_id: str = Field(min_length=1, max_length=80)


@router.post('/plan')
def play(request: Request, body: StoryPlan):
    return story.play(request.app.state.database, body.outing_id)


@router.post('/plan/home')
def head_home(request: Request):
    return story.head_home(request.app.state.database)


class StoryBegin(Input):
    client_id: str = Field(min_length=8, max_length=100)


@router.post('/begin')
@router.post('/plan/begin')  # Its name while only a plan could be begun this way.
async def begin(request: Request, body: StoryBegin):
    return await story.begin(request.app.state, body.client_id)


@router.post('/messages')
async def send(request: Request, body: StoryMessage):
    return await story.send(request.app.state, body.text, body.client_id)


class StoryEdit(Input):
    text: str = Field(min_length=1, max_length=40000)


@router.put('/messages/{message_id}')
async def edit(request: Request, message_id: str, body: StoryEdit):
    return await story.edit(request.app.state, message_id, body.text)


@router.post('/retry')
async def retry(request: Request):
    return await story.retry(request.app.state)


class StoryVersion(Input):
    version: int = Field(ge=0, le=10000)


@router.post('/retry/version')
def choose(request: Request, body: StoryVersion):
    return story.choose(request.app.state.database, body.version)


@router.post('/chapter')
def new_chapter(request: Request):
    return story.chapter(request.app.state.database, True)


@router.delete('/chapter')
def undo_chapter(request: Request):
    return story.chapter(request.app.state.database, False)


class StoryForget(Input):
    keys: list[str] = Field(min_length=1, max_length=500)


@router.post('/forget')
def forget(request: Request, body: StoryForget):
    return story.forget(request.app.state.database, body.keys)


@router.delete('/forget')
def unforget(request: Request):
    return story.forget(request.app.state.database, None)


@router.delete('')
def clear(request: Request):
    return story.clear(request.app.state.database)
