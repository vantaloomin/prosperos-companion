"""Where a companion's system prompt is cut for services that cache only what a request marks (prompt caching).

One mark at its end made the whole prompt one piece, so a single new fact about the user made all of it new. The
prompt runs from what changes least to what changes most (HEADINGS in companion/memory/context.py), so it is cut in
up to three pieces: who they are, their daily life, and what a chat adds to. The pieces joined are the prompt, byte
for byte: the model reads the same text however it is cut. A companion's prompt in a group chat starts as the
chat's does, so the two share the first pieces; the group's rules come last.
"""

# The first section, in HEADINGS order, that a chat itself changes: from here on is the last piece.
GROWS_FROM = 'voice'


def pieces(system: str) -> list[str]:
    """The prompt in one to three pieces. Any other prompt (a background job's rules, a group
    guest's) is one piece."""
    from companion.memory.context import HEADINGS  # Imported here: the context module reads the providers' budget.
    keys = list(HEADINGS)
    found = {key: at for key in keys if (at := system.find(f'\n\n## {HEADINGS[key]}\n')) >= 0}
    if not found or min(found.values()) != system.find('\n\n## '):
        return [system]
    grows = [at for key, at in found.items() if keys.index(key) >= keys.index(GROWS_FROM)]
    cuts = sorted({0, min(found.values()), min(grows, default=len(system)), len(system)})
    return [system[start:end] for start, end in zip(cuts, cuts[1:])]
