"""Reads the criteria of the client's fight effects that compare the stats of the bearer.

A criterion becomes the list of its alternatives, one of which must hold. Each is a tuple of
conditions that hold together, in the shape the special item block stores them.
"""

import itertools
import re

SUM, ANY = 'GetCharacSum', 'any'
LEVEL_TERM = 'character level'
FIRST_TURN = 1
STATS = ('GetCharac', 'GetCharacMax', 'GetCharacteristicMax')
MOST_TESTS = 14
# The most AP a remainder test ("the AP are odd") is written out for
MOST_POINTS = 30

_TOKEN = re.compile(
    r'\s*(?:(?P<number>\d+)|(?P<text>"[^"]*")|(?P<sign>==|!=|<>|<=|>=|&&|\|\||[<>()+%,])'
    r'|(?P<word>[A-Za-z_]\w*))')
_COMPARE = {'==': '==', '<=': '<=', '>=': '>=', '<': '<', '>': '>'}
_FLIPPED = {'==': '==', '<=': '>=', '>=': '<=', '<': '>', '>': '<'}
_TURN = re.compile(
    r'(\(\s*)?GetFightCurrentTableTurn\(\)(?:\s*%\s*(\d+))?(?(1)\s*\))\s*'
    r'(==|<=|>=|<>|!=|<|>)\s*(\d+)')
_HOLDS = {'==': lambda a, b: a == b, '<>': lambda a, b: a != b, '!=': lambda a, b: a != b,
          '<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b,
          '<': lambda a, b: a < b, '>': lambda a, b: a > b}


class Unread(ValueError):
    """A criterion that says something else than a comparison of stats."""


def at_turn(text, turn):
    """The criterion with each test of the turn number replaced by its answer at `turn`."""
    def answer(found):
        _open, step, compare, number = found.groups()
        value = turn % int(step) if step else turn
        return 'True' if _HOLDS[compare](value, int(number)) else 'False'
    return _TURN.sub(answer, text)


def _tokens(text):
    out, at = [], 0
    text = text.strip()
    while at < len(text):
        found = _TOKEN.match(text, at)
        if found is None:
            raise Unread(text[at:at + 12])
        at = found.end()
        kind, value = found.lastgroup, found.group(found.lastgroup)
        if kind == 'word' and value in ('and', 'or', 'not'):
            kind = 'sign'
        out.append((kind, {'&&': 'and', '||': 'or'}.get(value, value)))
    return out


class _Reader:
    """A recursive reader; `loose` binds an unwritten bracket around the `or` side."""

    def __init__(self, text, breeds, loose):
        self.tokens, self.at = _tokens(text), 0
        self.breeds, self.loose = breeds, loose

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else (None, None)

    def take(self, value=None):
        token = self.peek()
        if token[0] is None or value is not None and token[1] != value:
            raise Unread('expected %s, found %s' % (value, token[1]))
        self.at += 1
        return token

    def read(self):
        node = self.level(0)
        if self.at != len(self.tokens):
            raise Unread('left over')
        return node

    def level(self, depth):
        if depth == 2:
            return self.negation()
        word = ('and', 'or')[depth] if self.loose else ('or', 'and')[depth]
        parts = [self.level(depth + 1)]
        while self.peek()[1] == word:
            self.take()
            parts.append(self.level(depth + 1))
        return parts[0] if len(parts) == 1 else (word, tuple(parts))

    def negation(self):
        if self.peek() == ('sign', 'not'):
            self.take()
            return self.opposite(self.negation())
        if self.peek() == ('sign', '('):
            start = self.at
            try:
                return self.comparison()
            except Unread:
                self.at = start
            self.take('(')
            node = self.level(0)
            self.take(')')
            return node
        return self.comparison()

    @staticmethod
    def opposite(node):
        if node[0] == 'test' and node[1][0] == 'IsBreed':
            return ('test', ('IsBreed', None, '!=', node[1][3]))
        raise Unread('not')

    def comparison(self):
        kind, value = self.peek()
        if kind == 'word' and value == 'IsBreed':
            self.take()
            self.take('(')
            self.take()
            self.take(',')
            breed = self.take()[1].strip('"')
            self.take(')')
            if breed not in self.breeds:
                raise Unread(breed)
            return ('test', ('IsBreed', None, '==', self.breeds[breed]))
        left, step = self.total()
        compare = _COMPARE.get(self.take()[1])
        if compare is None:
            raise Unread('no comparison')
        right, other = self.total()
        if other or not left:
            raise Unread('a remainder or a number on the wrong side')
        if step:
            if compare != '==' or set(right) - {''}:
                raise Unread('a remainder')
            rest = right.get('', 0)
            tests = tuple(('test', (SUM, tuple(sorted(left.items())), '==', number))
                          for number in range(rest, MOST_POINTS + 1, step))
            return ('or', tests)
        terms = dict(left)
        for key, count in right.items():
            terms[key] = terms.get(key, 0) - count
        bound = -terms.pop('', 0)
        terms = {key: count for key, count in terms.items() if count}
        if not terms:
            raise Unread('no stat')
        first = sorted(terms)[0]
        if terms[first] < 0:
            terms = {key: -count for key, count in terms.items()}
            compare, bound = _FLIPPED[compare], -bound
        return ('test', (SUM, tuple(sorted(terms.items())), compare, bound))

    def total(self):
        """({key: count}, step) of a sum, step the divisor of a remainder of it."""
        if self.peek()[1] == '(':
            self.take()
            terms, step = self.total()
            self.take(')')
        else:
            terms, step = self.term(), 0
        while self.peek()[1] in ('+', '%'):
            sign = self.take()[1]
            if step:
                raise Unread('more than a remainder')
            if sign == '%':
                kind, value = self.take()
                if kind != 'number' or not int(value):
                    raise Unread('a remainder')
                step = int(value)
                continue
            for key, count in self.term().items():
                terms[key] = terms.get(key, 0) + count
        return terms, step

    def term(self):
        kind, value = self.take()
        if kind == 'number':
            return {'': int(value)}
        if kind != 'word' or value not in STATS + ('GetLevel',):
            raise Unread(value)
        self.take('(')
        name, given = self.take()
        if name != 'text':
            raise Unread('no name')
        if self.peek()[1] == ',':
            self.take()
            given_to = self.take()[1]
        else:
            given_to = '"caster"'
        self.take(')')
        if value == 'GetLevel':
            return {LEVEL_TERM: 1}
        if given_to not in ('"caster"', '"target"'):
            raise Unread(given_to)
        return {given.strip('"').lower(): 1}


def _tests(node):
    if node[0] == 'test':
        return [node[1]]
    return [one for part in node[1] for one in _tests(part)]


def _answer(node, given):
    if node[0] == 'test':
        return given[node[1]]
    return (all if node[0] == 'and' else any)(_answer(part, given) for part in node[1])


def _alternatives(node):
    if node[0] == 'test':
        return [(node[1],)]
    parts = [_alternatives(part) for part in node[1]]
    if node[0] == 'or':
        return [one for part in parts for one in part]
    return [tuple(dict.fromkeys(itertools.chain(*chosen)))
            for chosen in itertools.product(*parts)]


def _tied(together):
    """The tests of an alternative, each group of stats that must be equal written one way."""
    groups, rest = [], []
    for test in together:
        pair = dict(test[1]) if test[0] == SUM and test[2:] == ('==', 0) else {}
        if sorted(pair.values()) != [-1, 1]:
            rest.append(test)
            continue
        met = [group for group in groups if group & set(pair)]
        groups = [group for group in groups if group not in met] + [set(pair).union(*met)]
    return rest + [(SUM, ((first, 1), (other, -1)), '==', 0)
                   for first, *others in map(sorted, groups) for other in others]


def alternatives(text, breeds):
    """[(condition, ...)] one of which must hold for the criterion, or None when it is about
    anything but the bearer's stats, level and class.

    `and` and `or` side by side without a bracket can be read two ways: the reading kept is the
    one that holds only where the other does too."""
    try:
        strict, loose = (_Reader(text, breeds, way).read() for way in (False, True))
    except Unread:
        return None
    if strict != loose:
        tests = list(dict.fromkeys(_tests(strict)))
        if len(tests) > MOST_TESTS:
            return None
        both = [(_answer(strict, given), _answer(loose, given))
                for given in (dict(zip(tests, row))
                              for row in itertools.product((False, True), repeat=len(tests)))]
        if all(first for first, second in both if second):
            strict = loose
        elif not all(second for first, second in both if first):
            return None
    found = [frozenset(_tied(one)) for one in _alternatives(strict)]
    kept = {one for one in found if not any(other < one for other in found)}
    return sorted((tuple(sorted(one, key=repr)) for one in kept), key=repr)
