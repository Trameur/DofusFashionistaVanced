"""Put back in an encyclopedia spell text what its page draws as an icon or leaves at level 0.

The encyclopedia writes "On an [image]: 30% damage", so a harvested text loses who is meant,
and it knows no character level, so "800% of level" reads "(+0)". The client's own text of the
spell holds both. The client text alone is not enough: it lacks the names of linked spells.
"""

from __future__ import annotations

import difflib
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), 'fashionsite'))
from chardata import wakfu_game_text  # noqa: E402

WORD, WORD_END = wakfu_game_text.WORD_MARKS
LEVEL, LEVEL_END = wakfu_game_text.LEVEL_MARKS

_TOKEN = re.compile(r'%s[^%s]*%s|%s[^%s]*%s|\d[\d.,\u202f\u00a0]*\d|\w+|[^\w\s]' % (
    WORD, WORD_END, WORD_END, LEVEL, LEVEL_END, LEVEL_END))
_GROUPING = re.compile(r'[.,\u202f\u00a0]')
_FIGHTERS = frozenset(('fighter', 'combattant', 'luchador', 'combatente'))
_BULLETS = ('-', wakfu_game_text.BULLET.strip())


def client_text(conn, source, spell, kind):
    """The client's text of a spell, icon words and numbers of the level marked."""
    effects = [wakfu_game_text._effect(conn, row[0]) for row in conn.execute(
        'SELECT s.effect FROM client_spell_effects s JOIN effects e ON e.id = s.effect'
        ' WHERE s.spell = ? AND e.normal_or_critical = ? ORDER BY s.position',
        (spell, kind)).fetchall()]
    lines = wakfu_game_text.effect_lines(source, effects, source.marked_at - 1)
    return '\n'.join(line.text for line in lines)


def synonyms_of(conn, source, spell):
    """{icon word: lower case words it repeats} for a spell: its class is the caster."""
    row = conn.execute('SELECT breed FROM client_spells WHERE id = ?', (spell,)).fetchone()
    name = source.breed_name(row[0]) if row else None
    return {source.label('fighter'): _FIGHTERS,
            source.label('caster'): frozenset((name.lower(),)) if name else frozenset()}


def shown_text(conn, source, spell, kind, text):
    """(the text a page shows, what found no place) for one harvested text of a spell."""
    if not text:
        return text, []
    shown, left = completed(text, client_text(conn, source, spell, kind),
                            synonyms_of(conn, source, spell), source.language == 'fr')
    return wakfu_game_text.summons_agreed(shown, source.language), left


def _tokens(text):
    return [(found.group(0), found.start(), found.end()) for found in _TOKEN.finditer(text)]


def _key(token):
    if token in _BULLETS:
        return _BULLETS[0]
    return _GROUPING.sub('', token) if token[0].isdigit() else token.lower()


def _same_word(one, other):
    one, other = one.lower(), other.lower()
    shorter = min(len(one), len(other))
    return one == other or (shorter >= 4 and one[:shorter - 1] == other[:shorter - 1])


def _repeats(word, beside, synonyms):
    names = [name for name in re.findall(r'\w+', word) if len(name) >= 4]
    return any(_same_word(name, near) for name in names for near in beside) or any(
        near.lower() in synonyms.get(word, ()) for near in beside)


def _neighbour(word, token):
    """The words of a neighbour that can say `word` again. A longer icon word holds a shorter
    one ("Burning Glyph" and "Glyph"), never the reverse."""
    if token[0] != WORD:
        return [token]
    names = re.findall(r'\w+', token)
    more = len(names) - len(re.findall(r'\w+', word))
    return [token[1:-1]] if not more else names if more > 0 else []


def _places(held, plain):
    """({client token: text token}, {text token: number of the level})."""
    place, numbers = {}, {}
    for kind, low, high, start, end in difflib.SequenceMatcher(
            None, [_key(token[0]) for token in held], [_key(token[0]) for token in plain],
            autojunk=False).get_opcodes():
        if kind == 'equal':
            place.update((start + step, low + step) for step in range(high - low))
        elif kind == 'replace':
            told = [at for at in range(start, end) if plain[at][0][0] == LEVEL]
            zeros = [at for at in range(low, high) if held[at][0][0].isdigit()]
            if len(told) == len(zeros):
                for at, spot in zip(told, zeros):
                    place[at] = spot
                    numbers[spot] = plain[at][0][1:-1]
    return place, numbers


def completed(text, client, synonyms, spaced_colon):
    """(text with the icon words and the numbers of the level, what found no place).

    An icon that only repeats the word beside it adds nothing. `synonyms` gives the other
    words an icon word can repeat; French writes a space before a colon. A line of the
    client starts a line of the text."""
    held, told = _tokens(text), _tokens(client)
    plain = [token for token in told if token[0][0] != WORD]
    place, numbers = _places(held, plain)
    left = [token[0][1:-1] for at, token in enumerate(plain)
            if token[0][0] == LEVEL and at not in place]
    before, starts = {}, set()
    at, waiting = -1, False
    for index, (token, start, end) in enumerate(told):
        opens = index and '\n' in client[told[index - 1][2]:start]
        if token[0] != WORD:
            at += 1
            if (opens or waiting) and at in place:
                starts.add(place[at])
            waiting = False
            continue
        word = token[1:-1]
        beside = []
        if index and not opens:
            beside.extend(_neighbour(word, told[index - 1][0]))
        if index + 1 < len(told) and '\n' not in client[end:told[index + 1][1]]:
            beside.extend(_neighbour(word, told[index + 1][0]))
        if _repeats(word, beside, synonyms):
            waiting = waiting or bool(opens)
            continue
        if at + 1 in place and (opens or at not in place):
            spot = place[at + 1]
        elif at in place:
            spot = place[at] + 1
        else:
            left.append(word)
            waiting = waiting or bool(opens)
            continue
        before.setdefault(spot, []).append((word, opens or waiting))
        waiting = False
    out, cursor = [], 0
    for spot in range(len(held) + 1):
        start = held[spot][1] if spot < len(held) else len(text)
        out.append(text[cursor:start])
        cursor = start
        for word, opens in before.get(spot, ()):
            if opens and ''.join(out).strip():
                out.append('\n')
            joined = ''.join(out)
            space = '' if not joined or joined[-1].isspace() or joined[-1] in "('" else ' '
            behind = '' if text[start:start + 1] in ('', ' ', '.', ',', ')') or (
                text[start:start + 1] == ':' and not spaced_colon) else ' '
            out.append(space + word + behind)
        if spot and spot in starts:
            out.append('\n')
        if spot in numbers:
            out.append(numbers[spot])
            cursor = held[spot][2]
    return re.sub(r' *\n *', '\n', re.sub(r' {2,}', ' ', ''.join(out))).strip(), left
