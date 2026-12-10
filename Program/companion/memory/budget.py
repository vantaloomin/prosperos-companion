"""How many tokens a text costs, by the count of the model it is sent to.

Until a model's service has said otherwise a token is taken to be BYTES bytes (the conservative estimate copied from
prosperos-study server/memory/budget.py at bbcbde4). No one figure is right: on a tester's six-week-old world a
prompt reckoned at 15,000 tokens was 17,000 by Claude's own count and 11,900 in OpenAI's o200k tokens (measured
2026-12-07). So a context sized for 16,000 Claude tokens asked for more than it was allowed, and one sized for a
model that counts like OpenAI's left a fifth of its room unused.

Every service but Kobold and the command-line ones reports with each reply how many tokens it counted for what it was
sent. `learn` reads that (the chat provider hands it over, companion/providers/chat.py) and keeps, per model, how
many bytes one token stood for:

- only a request of SIZEABLE bytes or more counts, so the few tokens a service adds around each message weigh little;
- a figure outside PLAUSIBLE is not believed (a service that reports only the part of a prompt it had not seen yet
  would make a token look far longer than it is);
- of the last RECENT figures the lowest is used, less MARGIN: the most tokens the text has cost lately, and a little
  more, so a message in a script that takes more tokens does not push the next prompt over;
- the figure in force (table `token_rates`) moves only when that differs from it by more than STEADY. The system
  prompt's share of a full context depends on the count (companion/memory/packing.py), and a count that shifted a
  little with every reply would change the system prompt each time and undo what a service reuses of it.

`counting` puts a model's figure in force for the prompt being built: everything that measures with `token_estimate`
(the chat context, a group chat's and a Story scene's transcript, the Story's narrator) then counts by the same rule.
"""
import math
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar

from companion.database import optional
from companion.providers.config import CLI_PROVIDERS

ACTIVE = True
BYTES = 3.0
SIZEABLE = 6000
PLAUSIBLE = (1.5, 4.5)
RECENT = 20
MARGIN = 0.05
STEADY = 0.02
# The bytes one token stands for in the prompt being built.
PER_TOKEN: ContextVar[float] = ContextVar('companion_bytes_per_token', default=BYTES)
# The last figures of each (world, provider, model), for this run of the app; the table keeps the one in force.
SEEN: dict[tuple[str, str, str], list[float]] = {}


def token_estimate(text: str) -> int:
    return math.ceil(len(text.encode('utf-8')) / PER_TOKEN.get())


def model_of(config: dict | None) -> tuple[str, str]:
    return ((config or {}).get('provider') or 'compatible', str((config or {}).get('model') or ''))


def per_token(connection, config: dict | None) -> float:
    """The bytes one token of this model stands for: learned from its service, or BYTES."""
    if not ACTIVE or not config:
        return BYTES
    row = optional(connection, 'SELECT per_token FROM token_rates WHERE provider=? AND model=?', model_of(config))
    return row['per_token'] if row else BYTES


def keep(database, provider: str, model: str, per_token: float) -> None:
    try:
        with database.connect(write=True) as connection:
            connection.execute('INSERT INTO token_rates (provider, model, per_token, updated_at) VALUES (?, ?, ?, ?) '
                               'ON CONFLICT(provider, model) DO UPDATE SET per_token=excluded.per_token, '
                               'updated_at=excluded.updated_at', (provider, model, round(per_token, 4), database.now()))
    except sqlite3.OperationalError:  # The world is busy: the reply comes first, and the next one tells again.
        pass


@contextmanager
def counting(connection, config: dict | None):
    """Count by this model's own figure while its prompt is built."""
    token = PER_TOKEN.set(per_token(connection, config))
    try:
        yield
    finally:
        PER_TOKEN.reset(token)


def sent_bytes(system: str, messages: list[dict]) -> int | None:
    """The text of a request in bytes; None when it carries something that is not text (a picture)."""
    contents = [message.get('content') for message in messages]
    if not all(isinstance(content, str) for content in contents):
        return None
    return len(system.encode('utf-8')) + sum(len(content.encode('utf-8')) for content in contents)


def prompt_tokens(provider: str, usage: dict) -> int | None:
    """The tokens a service says it counted for the request, in each service's own words. Claude's API lists what
    it read from its cache and what it wrote there apart from the rest; the others count them in."""
    if provider == 'anthropic':
        parts = [usage.get(key) for key in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')]
        found = sum(part for part in parts if isinstance(part, int)) if isinstance(parts[0], int) else None
    elif provider == 'google':
        found = usage.get('promptTokenCount')
    else:
        found = usage.get('prompt_tokens', usage.get('input_tokens'))
    return found if isinstance(found, int) and not isinstance(found, bool) and found > 0 else None


def learn(database, config: dict, sent: int | None, usage: dict) -> None:
    """Take in what a model's service reported for one request (the module's top says how)."""
    provider, model = model_of(config)
    tokens = prompt_tokens(provider, usage or {})
    if not ACTIVE or provider in CLI_PROVIDERS or not sent or sent < SIZEABLE or not tokens:
        return
    measured = sent / tokens
    if not PLAUSIBLE[0] <= measured <= PLAUSIBLE[1]:
        return
    with database.connect() as connection:
        row = optional(connection, 'SELECT per_token FROM token_rates WHERE provider=? AND model=?', (provider, model))
    in_force = row['per_token'] if row else None
    # After a restart the figure in force stands in for the ones it came from.
    seen = SEEN.setdefault((str(database.path), provider, model), [in_force / (1 - MARGIN)] if in_force else [])
    seen.append(measured)
    del seen[:-RECENT]
    wanted = min(seen) * (1 - MARGIN)
    if in_force is not None and abs(wanted - in_force) <= in_force * STEADY:
        return
    keep(database, provider, model, wanted)
