"""Ranking stored vectors gives exactly what scoring every one of them gives, without doing so (PRD M10, M12)."""
import math
import random
import re
import sqlite3

import pytest

from companion.database import SCHEMA
from companion.memory import vectors

TABLE = re.search(r'CREATE TABLE IF NOT EXISTS memory_vectors \(.*?\);', SCHEMA, re.S).group(0)


@pytest.fixture(autouse=True)
def no_lengths_kept(monkeypatch):
    monkeypatch.setattr(vectors, '_NORMS', {})


def every_one(query, stored, floor, limit):
    """The plain way: score every vector with `cosine`, sort, cut."""
    scored = [(score, key) for key, blob in stored
              if (score := vectors.cosine(query, vectors.unpack(blob))) >= floor]
    return [key for _score, key in sorted(scored, key=lambda item: (-item[0], item[1]))[:limit]]


def gauss(rng, size, spread=1.0):
    return [rng.gauss(0, spread) for _ in range(size)]


def drawn(rng, kind, base):
    """One stored vector of a pool of this kind, around the pool's `base` direction."""
    size = len(base)
    if kind == 'spread':
        return gauss(rng, size)
    if kind == 'close':
        return [value + rng.gauss(0, 0.3) for value in base]
    if kind == 'tiny':
        return [value * 1e-20 + rng.gauss(0, 1e-22) for value in base]
    if kind == 'equal':
        # The same direction three ways (equal scores, or a hair apart), and something else.
        return rng.choice([base, [2 * value for value in base], [base[0] + 1e-7, *base[1:]], gauss(rng, size)])
    return rng.choice([[0.0] * size, gauss(rng, size + 1), [math.nan, *base[1:]], [math.inf, *base[1:]],
                       [1e30] * size, base, [-value for value in base], gauss(rng, size)])


def pool(rng, kind, size, count):
    base = gauss(rng, size)
    stored = [(f'item-{index:04d}', vectors.pack(drawn(rng, kind, base))) for index in range(count)]
    questions = [base, [value + rng.gauss(0, 0.5) for value in base], gauss(rng, size), [0.0] * size,
                 [1, *[0] * (size - 1)], tuple(base)]
    return stored, questions


def floors(rng, query, stored):
    """The app's floors, none at all, and one that sits exactly on a stored vector's score, then a hair above it."""
    found = [0.2, 0.5, -1.0]
    if stored:
        score = vectors.cosine(query, vectors.unpack(rng.choice(stored)[1]))
        if math.isfinite(score):
            found += [score, math.nextafter(score, 2.0)]
    return found


@pytest.mark.parametrize('kind', ['spread', 'close', 'tiny', 'equal', 'awkward'])
def test_the_ranking_is_what_scoring_every_vector_gives(kind):
    rng = random.Random(f'ranking {kind}')
    for size in (2, 8, 96):
        for count in (0, 1, 7, 40, 120):
            stored, questions = pool(rng, kind, size, count)
            for query in questions:
                for floor in floors(rng, query, stored):
                    for limit in (1, 3, 16, 500):
                        assert vectors.closest(query, stored, floor, limit) == every_one(query, stored, floor, limit), (
                            size, count, floor, limit)


def test_equal_scores_come_in_key_order_and_the_cut_falls_where_it_did():
    # Twelve copies of one direction straddle a limit of eight; a nearer one and a farther one sit either side.
    same = [(f'copy-{index:02d}', vectors.pack([1.0, 1.0, 0.0])) for index in range(12)]
    stored = [*reversed(same), ('nearest', vectors.pack([1.0, 0.9, 0.0])), ('farther', vectors.pack([1.0, 0.0, 1.0]))]
    query = [1.0, 0.9, 0.0]
    assert vectors.closest(query, stored, 0.2, 8) == ['nearest', *(f'copy-{index:02d}' for index in range(7))]
    assert vectors.closest(query, stored, 0.2, 14) == ['nearest', *(key for key, _blob in same), 'farther']
    assert vectors.closest(query, stored, 0.99, 14) == ['nearest', *(key for key, _blob in same)]
    assert vectors.closest(query, stored, 0.2, 0) == []


def test_only_the_vectors_that_could_make_the_cut_are_scored_the_slow_way(monkeypatch):
    rng = random.Random('few')
    stored, questions = pool(rng, 'spread', 32, 2000)
    calls = []
    cosine = vectors.cosine
    monkeypatch.setattr(vectors, 'cosine', lambda left, right: calls.append(1) or cosine(left, right))
    found = vectors.closest(questions[1], stored, 0.2, 16)
    assert len(found) == 16 and len(calls) < 40
    monkeypatch.undo()
    assert found == every_one(questions[1], stored, 0.2, 16)


def test_a_vectors_length_is_worked_out_once_and_the_kept_lengths_stay_bounded(monkeypatch):
    rng = random.Random('lengths')
    stored, questions = pool(rng, 'spread', 16, 30)
    stored += [('again', stored[0][1])]
    sums = []
    sumprod = math.sumprod
    monkeypatch.setattr(vectors.math, 'sumprod', lambda left, right: sums.append(1) or sumprod(left, right))
    first = vectors.closest(questions[0], stored, -1.0, 5)
    assert len(vectors._NORMS) == 30
    # The question's length, then a length and a score for each vector; afterwards the score alone.
    assert len(sums) == 1 + 30 + 31
    assert vectors.closest(questions[0], stored, -1.0, 5) == first and len(sums) == 2 * (1 + 31) + 30
    monkeypatch.setattr(vectors, 'NORMS_KEPT', 10)
    more, questions = pool(rng, 'spread', 16, 25)
    assert vectors.closest(questions[1], more, -1.0, 5) == every_one(questions[1], more, -1.0, 5)
    assert len(vectors._NORMS) <= 10


def keep(connection, kind, owner_id, text, vector, model='model'):
    connection.execute('INSERT INTO memory_vectors (owner_kind, owner_id, model, digest, vector, created_at) '
                       'VALUES (?, ?, ?, ?, ?, ?)',
                       (kind, owner_id, model, vectors.digest(text), vectors.pack(vector), '2026-12-04T12:00:00Z'))


def test_rank_reads_only_current_vectors_of_the_pool_for_this_model():
    connection = sqlite3.connect(':memory:')
    connection.row_factory = sqlite3.Row
    connection.execute(TABLE)
    rng = random.Random('rank')
    base = gauss(rng, 24)
    owners, stored = {}, []
    for index in range(300):
        kind = ('memory', 'message', 'storyline')[index % 3]
        vector = [value + rng.gauss(0, 0.8) for value in base]
        keep(connection, kind, f'id-{index:03d}', f'text {index}', vector)
        if index % 7 == 3:
            continue  # stored, but not in the pool: another timeline, excluded, or too recent
        key = f'{kind}:id-{index:03d}'
        owners[key] = 'changed since' if index % 10 == 4 else f'text {index}'
        if index % 10 != 4:
            stored.append((key, vectors.pack(vector)))
    keep(connection, 'message', 'id-other-model', 'text other', base, model='another')
    owners['message:id-other-model'] = 'text other'
    for query in (base, gauss(rng, 24), [value + rng.gauss(0, 0.8) for value in base]):
        for limit in (1, 16, 400):
            assert vectors.rank(connection, 'model', query, owners, limit) == every_one(query, stored, 0.2, limit)
    assert len(vectors.rank(connection, 'model', base, owners, 16)) == 16
    assert vectors.rank(connection, 'model', base, {}, 16) == []
    assert vectors.rank(connection, 'model', [], owners, 16) == []
    assert vectors.rank(connection, 'another', base, owners, 16) == ['message:id-other-model']
