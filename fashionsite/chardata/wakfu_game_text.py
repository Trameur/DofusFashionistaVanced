# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Wakfu game texts: effect lines, conditions and names, all read from the game's tables."""

import collections
import html
import json
import logging
import math
import re

from fashionistapulp import wakfu_criteria, wakfu_db

LOG = logging.getLogger(__name__)

FALLBACK_LANGUAGE = 'en'
BULLET = '• '
THOUSANDS_SEPARATOR = '\u202f'
GROUP_SEPARATORS = {'fr': '\u202f', 'es': '.', 'pt': '.'}
DEFAULT_GROUP_SEPARATOR = ','
LEVEL_WITHOUT_CHARACTER = 63

STATE_ACTION = 304
# Their text is the number of a fight property the tables do not name
UNNAMED_ACTIONS = frozenset(range(446, 453))
JOB_HARVEST_ACTION = 2001
#: Their own text shows the number of a characteristic, their third parameter
CHARACTERISTIC_ACTIONS = (39, 40)
MERGED_ACTIONS = {82: ('resistance', 0), 83: ('resistance', 1), 84: ('resistance', 2),
                  85: ('resistance', 3), 122: ('mastery', 0), 124: ('mastery', 1),
                  123: ('mastery', 2), 125: ('mastery', 3)}

_WORDS = '|'.join((
    'fighter', 'shield', 'glyph', 'paw', 'taque', 'tique', 'backstab', 'sidestab',
    'invisible', 'barrel', 'lucky', 'totem', 'puppet', 'enemy', 'ally', 'caster', 'serein',
    'exalte', 'deposit', 'bomb', 'seed', 'natural', 'unnatural', 'portal', 'rune[1-4]',
    'prey', 'chromatic', 'undrake', 'drake', 'ecnbi', 'ecnbr'))

SHAPES = (
    ('[#N]', r'#\d+'), ('[#N.N]', r'#\d+[.d]\d+'), ('[£N]', r'£\d+'),
    ('[#charac K]', r'#charac [A-Za-z0-9_]+'), ('[#icon N]', r'#icon \d+'),
    ('[~N]', r'~\d+'), ('[!N]', r'!\d+'), ('[>N]', r'>\d+'), ('[<N]', r'<\d+'),
    ('[=N]', r'=\d+'), ('[N>N]', r'-?\d+>\d+'), ('[N<N]', r'-?\d+<\d+'),
    ('[N=N]', r'-?\d+=\d+'), ('[+N]', r'\+\d+'), ('[-N]', r'-\d+'),
    ('[N*]', r'\d+\*'), ('[pl]', r'pl'), ('[lv]', r'lv'), ('[elN]', r'el\d*'),
    ('[$Nef]', r'(?:\$\d+)+ef'), ('[$N#N]', r'(?:\$\d+)+#\d+'), ('[word]', _WORDS),
    ('[stN]', r'st\d+'), ('[li]', r'l[ip]'), ('[se]', r'se'), ('[AREA]', r'[A-Z][A-Z0-9]*'),
)
_SHAPE_PATTERNS = tuple((shape, re.compile(pattern)) for shape, pattern in SHAPES)
KNOWN_SHAPES = frozenset(shape for shape, _pattern in SHAPES)

_BRACKET = re.compile(r'\[([^\[\]]*)\]')
_BLOCK = re.compile(r'\{((?:\[[^\[\]{}?:]*\])+)\s*\?([^{}]*):([^{}]*)\}')
_CONDITION = re.compile(r'\[([^\[\]]*)([~*+\-><!=])([^\[\]]*)\]')
_VALUE = re.compile(r'\[([£#])(\d+)(?:[.d](\d+))?\]')
_MEMBER_LINE = re.compile(r'\[((?:\$\d+)+)ef\]')
_MEMBER_PARAM = re.compile(r'\[((?:\$\d+)+)#(\d+)\]')
_CHANCE = re.compile(r'\[((?:\$\d+)*)pr\]')
_MARKUP = re.compile(r'</?(?:b|text)(?: [^<>]*)?>')
_CHARAC = re.compile(r'\[#charac ([A-Za-z0-9_]+)\]')
_ARITHMETIC = re.compile(r'\|(?:(\d)d)?(\d[\d\u202f]*(?:\.\d+)?)([^|]*)\|')
_OPERATION = re.compile(r'([+\-*/])(\d+(?:\.\d+)?)')
_GENDER = re.compile(r'\{\[1\*\]\s*\?[^{}:]*:([^{}]*)\}')
_FIGHTER_WORD = re.compile(r'\[(%s)\]' % _WORDS)
#: {language: the words after which the word of an icon is plural}
_PLURAL_AFTER = {language: re.compile(r'\b(?:%s) $' % words, re.IGNORECASE) for language, words in {
    'fr': 'les|des|aux|ses|tes|autres', 'es': 'los|las|sus|tus|otros|otras',
    'pt': 'os|as|dos|das|aos|às|nos|nas|pelos|pelas|seus|suas|outros|outras'}.items()}
_PLAIN_PLURAL = re.compile(r'\w+[aeioét]')
_BEFORE_A_PLURAL = re.compile(r' *exclu(?:es|idas|ídas)\b')
_OTHER_PLURALS = {'Tonneau': 'Tonneaux', 'Tonel': 'Toneles', 'filón': 'filones',
                  'Barril': 'Barris'}
_NEXT_WORDS = re.compile(r' *([^\W\d_]+)(?: ([^\W\d_]+))?')
#: Stands for an icon that adds no word, to be removed with the space before it
_NO_WORD = '\ue104'
_SPACED_NO_WORD = re.compile(r' *%s(?=[:,.)])|%s' % (_NO_WORD, _NO_WORD))
_LAST_WORD = re.compile(r'([^\W\d_]+) *\Z')
#: The label of the paw, "On a Summons", is a tooltip: its article and its noun instead
PAW = {'fr': ('une', 'Invocation'), 'en': ('a', 'Summons'), 'es': ('una', 'Invocación'),
       'pt': ('uma', 'Invocação')}
_PAW_DETERMINED = {'fr': 'son sa de des les', 'en': 'their its the no', 'es': 'su la las hay',
                   'pt': 'sua a pela as das nenhuma'}
PAW['de'], _PAW_DETERMINED['de'] = PAW['en'], _PAW_DETERMINED['en']
_PAW_AGAIN = re.compile(r" *(?:l'|la |the )?(?:invocation|summons|invocación|invocação)\b")
_PAW_MANY = re.compile(r'(?: *Summons)? +(?:are|have)\b')
#: The state the paw stands beside is always named in the singular
_SUMMONS_AGREE = {'fr': ((re.compile(r'\b([LlDd]es) +Invocation\b'), r'\1 Invocations'),
                         (re.compile(r'\bde +Invocation\b'), "d'Invocation")),
                  'es': ((re.compile(r'\b([Ll]as) +Invocación\b'), r'\1 Invocaciones'),),
                  'pt': ((re.compile(r'\b([Aa]s|das) +Invocação\b'), r'\1 Invocações'),)}
_STATE_TAG = re.compile(r'\[st(\d+)\]')
_TWO_MINUSES = re.compile(r'--(?=\d)')
_AREA_TAG = re.compile(r'\[ar(\d+)\]')
_ICON = re.compile(r'\[#charac [^\]]*\]|\[#icon [^\]]*\]|\[el\d*\]|\[[A-Z][A-Z0-9]*\]'
                   r'|\[(?:%s)\]' % _WORDS)

_ELEMENT = re.compile(r'\[el(\d+)\]')
#: First of the private characters that stand for an element kept in a line
ELEMENT_MARK = 0xE000
#: Around the word a line writes for an icon of the game, and around a number of the level
WORD_MARKS = ('\ue100', '\ue101')
LEVEL_MARKS = ('\ue102', '\ue103')
#: Icons whose label is a whole sentence, a tooltip rather than a word
SENTENCE_ICONS = frozenset(('chromatic', 'ecnbi', 'ecnbr'))
_OF_THE_LEVEL = re.compile(r'\|\[@lv\][^|]*\|')

Line = collections.namedtuple('Line', 'text stat')
Effect = collections.namedtuple(
    'Effect', 'id action params display record_order min_level max_level'
              ' chance chance_per_level', defaults=(None, None, 100.0, 0.0))
Condition = collections.namedtuple('Condition', 'text missing')

EFFECT_COLUMNS = ('id, action, params, display, record_order, min_level, max_level,'
                  ' chance, chance_per_level')


def token_shape(inner):
    """The census name of one bracketed token, digits as N, None when the parser lacks it."""
    for shape, pattern in _SHAPE_PATTERNS:
        if pattern.fullmatch(inner):
            return shape
    return None


def token_shapes(text):
    """Every bracketed token of a text as (shape or None, token)."""
    return [(token_shape(inner), '[%s]' % inner) for inner in _BRACKET.findall(text or '')]


class TextSource:
    """The game's texts in one language, read lazily; a text the language lacks falls back to
    English and is remembered in `fallbacks` so a test can fail on it. With `keep_elements`
    a line keeps each element icon of the game as one private character. With `marked_at`, a
    character level, icon words and numbers of the level are resolved between their marks."""

    def __init__(self, conn, language, keep_elements=False, marked_at=None):
        self.conn = conn
        self.language = language
        self.keep_elements = keep_elements
        self.marked_at = marked_at
        self.fallbacks = set()
        self.unknown = set()
        self.named_states = set()
        self._cache = {}

    def _text(self, what, sql, *key):
        marker = (what,) + key
        if marker in self._cache:
            return self._cache[marker]
        value = None
        for language in (self.language, FALLBACK_LANGUAGE):
            row = self.conn.execute(sql, key + (language,)).fetchone()
            if row is not None:
                value = row[0]
                if language != self.language:
                    self.fallbacks.add(marker)
                break
        self._cache[marker] = value
        return value

    def name_rows(self, table, column, idents):
        if not idents:
            return {}
        sql = ('SELECT %s, language, name FROM %s WHERE %s IN (%s) AND language IN (?, ?)'
               % (column, table, column, ','.join('?' * len(idents))))
        return {(ident, language): name for ident, language, name in self.conn.execute(
            sql, (*idents, self.language, FALLBACK_LANGUAGE))}

    def prefetch_names(self, what, table, column, idents):
        wanted = {one for one in idents if one is not None and (what, one) not in self._cache}
        rows = self.name_rows(table, column, wanted)
        for ident in wanted:
            marker = (what, ident)
            if (ident, self.language) in rows:
                self._cache[marker] = rows[ident, self.language]
            else:
                self._cache[marker] = rows.get((ident, FALLBACK_LANGUAGE))
                if (ident, FALLBACK_LANGUAGE) in rows:
                    self.fallbacks.add(marker)

    def action_text(self, action):
        return self._text('action', 'SELECT text FROM action_texts WHERE action = ?'
                          ' AND language = ?', action)

    def characteristic_text(self, action, characteristic):
        """The words the game most often gives one of CHARACTERISTIC_ACTIONS on a characteristic."""
        marker = ('characteristic', action, characteristic)
        if marker not in self._cache:
            words = collections.Counter(
                text for params, text in self.conn.execute(
                    'SELECT effects.params, effect_texts.text FROM effects JOIN effect_texts'
                    ' ON effect_texts.effect = effects.id WHERE effects.action = ?'
                    ' AND effect_texts.language = ?', (action, self.language))
                if '[#1]' in text and '\n' not in text
                and json.loads(params)[4:5] == [characteristic])
            self._cache[marker] = max(words, key=lambda one: (words[one], one), default=None)
        return self._cache[marker]

    def effect_text(self, effect):
        return self._text('effect', 'SELECT text FROM effect_texts WHERE effect = ?'
                          ' AND language = ?', effect)

    def state_name(self, state):
        self.named_states.add(state)
        return self._text('state', 'SELECT name FROM state_texts WHERE state = ?'
                          ' AND language = ?', state)

    def state_description(self, state):
        raw = self._text('state_description', 'SELECT description FROM state_texts'
                         ' WHERE state = ? AND language = ?', state)
        return None if raw is None else tidy(html.unescape(format_text(raw, [])))

    def job_name(self, job):
        return self._text('job', 'SELECT name FROM client_job_names WHERE job = ?'
                          ' AND language = ?', job)

    def item_name(self, item):
        return self._text('item', 'SELECT name FROM item_names WHERE item = ?'
                          ' AND language = ?', item)

    def breed_name(self, breed):
        raw = self._text('breed', 'SELECT name FROM client_breed_names WHERE breed = ?'
                         ' AND language = ?', breed)
        return None if raw is None else format_text(raw, [])

    def class_names(self):
        if 'class_names' not in self._cache:
            self._cache['class_names'] = {(self.breed_name(breed) or '').lower() for breed, in
                                          self.conn.execute('SELECT id FROM breeds').fetchall()}
        return self._cache['class_names']

    def label(self, key):
        return self._text('label', 'SELECT text FROM criteria_labels WHERE key = ?'
                          ' AND language = ?', key)

    def type_name(self, item_type):
        raw = self._text('type', 'SELECT name FROM client_item_type_names'
                         ' WHERE item_type = ? AND language = ?', item_type)
        return None if raw is None else wakfu_db.singular(raw)

    def rarity_name(self, rarity):
        return self._text('rarity', 'SELECT name FROM rarity_names WHERE rarity = ?'
                          ' AND language = ?', rarity)

    def set_name(self, item_set):
        return self._text('set', 'SELECT name FROM client_set_names WHERE item_set = ?'
                          ' AND language = ?', item_set)

    def description(self, item):
        raw = self._text('description', 'SELECT description FROM item_descriptions'
                         ' WHERE item = ? AND language = ?', item)
        return None if raw is None else _GENDER.sub(lambda found: found.group(1), raw)

    def state_levels(self, state):
        marker = ('state_levels', state)
        if marker not in self._cache:
            row = self.conn.execute('SELECT max_level, cumulable FROM states WHERE id = ?',
                                    (state,)).fetchone()
            self._cache[marker] = row
        return self._cache[marker]

    def ingredient_name(self, ingredient, subtype):
        marker = ('ingredient', ingredient, subtype)
        if marker in self._cache:
            return self._cache[marker]
        value = None
        for language in (self.language, FALLBACK_LANGUAGE):
            row = self.conn.execute(
                'SELECT name FROM item_recipe_ingredient_names WHERE ingredient_ankama_id = ?'
                ' AND ingredient_subtype = ? AND language = ?',
                (ingredient, subtype, language)).fetchone()
            if row is not None:
                value = row[0]
                if language != self.language:
                    self.fallbacks.add(marker)
                break
        self._cache[marker] = value
        return value


class Argument:
    """One parameter of an effect: the whole number the game shows and the exact value."""
    __slots__ = ('whole', 'exact')

    def __init__(self, whole, exact):
        self.whole = whole
        self.exact = exact


def arguments(params, level):
    return [Argument(wakfu_db.level_value(params[2 * index], params[2 * index + 1], level),
                     float(wakfu_db.effect_value(params, index, level)))
            for index in range(len(params) // 2)]


def _number(argument):
    if isinstance(argument, Argument):
        return float(argument.whole)
    if isinstance(argument, (int, float)):
        return float(argument)
    if isinstance(argument, str):
        try:
            return float(argument.replace(',', '.'))
        except ValueError:
            return None
    return None


def _grouped(digits):
    sign = '-' if digits.startswith('-') else ''
    whole, point, fraction = digits.lstrip('-').partition('.')
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return sign + THOUSANDS_SEPARATOR.join(groups) + point + fraction


def localized(text, language):
    """`text` with the renderer's internal thousands mark turned into the separator the
    language's official pages use; German shows the English game text."""
    return text.replace(THOUSANDS_SEPARATOR,
                        GROUP_SEPARATORS.get(language, DEFAULT_GROUP_SEPARATOR))


def _plain(number):
    if number == int(number):
        return _grouped(str(int(number)))
    return _grouped(('%.6f' % number).rstrip('0').rstrip('.'))


def _condition_holds(conditions, args):
    holds = True
    for literal, operator, index in _CONDITION.findall(conditions):
        wanted = int(literal) if literal else 1
        position = int(index) if index else -1
        present = len(args) >= position
        argument = args[position - 1] if present and position >= 1 else None
        number = _number(argument)
        if operator in '<>=':
            if not present:
                continue
            if number is None:
                holds = False
            elif operator == '<':
                holds = holds and math.ceil(number) < wanted
            elif operator == '>':
                holds = holds and math.ceil(number) > wanted
            else:
                holds = holds and number == wanted
        elif operator == '~':
            holds = holds and present and argument is not None and (
                number != 0 if number is not None else argument != '')
        elif operator == '!':
            holds = holds and (not present or argument is None or number == 0
                               or argument == '')
        elif operator == '+':
            holds = holds and present and argument is not None and (number or 0) > 0
        elif operator == '-':
            holds = holds and present and argument is not None and not (number or 0) > 0
        else:
            holds = False
    return holds


def format_text(text, args):
    """Ankama's formatter: conditional blocks, then [#N] values."""
    if not any(mark in text for mark in '[{|'):
        return text
    while True:
        resolved = _BLOCK.sub(
            lambda found: found.group(2) if _condition_holds(found.group(1), args)
            else found.group(3), text)
        if resolved == text:
            break
        text = resolved

    def value(found):
        position = int(found.group(2)) - 1
        if position >= len(args) or args[position] is None:
            return found.group(0)
        argument = args[position]
        if isinstance(argument, str):
            number = _number(argument)
            if number is None:
                return argument
            argument = number
        decimals = int(found.group(3)) if found.group(3) else 0
        if isinstance(argument, Argument):
            shown = argument.exact if decimals else argument.whole
        else:
            shown = argument
        shown = round(shown, decimals) if decimals else math.floor(shown + 0.5)
        if found.group(1) == '£':
            shown = abs(shown)
        return _plain(shown)
    return _VALUE.sub(value, text)


def _arithmetic(text):
    def one(found):
        decimals = int(found.group(1) or 0)
        total = float(found.group(2).replace(THOUSANDS_SEPARATOR, ''))
        for operator, operand in _OPERATION.findall(found.group(3).replace(
                THOUSANDS_SEPARATOR, '')):
            operand = float(operand)
            total = (total + operand if operator == '+' else total - operand
                     if operator == '-' else total * operand if operator == '*'
                     else total / operand)
        return _plain(math.floor(total * 10 ** decimals + 0.5) / 10 ** decimals)
    return _ARITHMETIC.sub(one, text)


def tidy(text):
    return re.sub(r'[ \t]+', ' ', _ICON.sub('', _MARKUP.sub('', text))).strip()


def _members(conn, group_id):
    return [row[0] for row in conn.execute(
        'SELECT effect FROM effect_groups WHERE group_id = ? ORDER BY position',
        (group_id,)).fetchall()]


def _effect(conn, effect_id):
    row = conn.execute('SELECT %s FROM effects WHERE id = ?' % EFFECT_COLUMNS,
                       (effect_id,)).fetchone()
    return None if row is None else _effect_of_row(row)


def _effect_of_row(row):
    return Effect(row[0], row[1], json.loads(row[2]), *row[3:])


def holds_at(effect, level):
    low, high = effect.min_level, effect.max_level
    return (low is None or level >= low) and (high is None or level <= high)


def chance(effect, level):
    """The percentage the effect runs at, rounded as the client does."""
    return math.floor(effect.chance + effect.chance_per_level * level + 0.5)


def effects_of_container(conn, container_type, container, kind=None):
    """The effects of an item, in the order the game lists them; `kind` keeps only the
    NORMAL or the CRITICAL rows."""
    sql = 'SELECT %s FROM effects WHERE container_type = ? AND container = ?' % EFFECT_COLUMNS
    params = (container_type, container)
    if kind is not None:
        sql += ' AND normal_or_critical = ?'
        params += (kind,)
    rows = conn.execute(sql + ' ORDER BY record_order, id', params)
    return [_effect_of_row(row) for row in rows.fetchall()]


def render_effect(source, effect, level, depth=0, simplified=False):
    """The text of one effect, line breaks kept; None when the game shows nothing. A
    simplified rendering ignores the effect's own text, as the game does for a [se] part."""
    if not effect.display or depth > 8 or not holds_at(effect, level):
        return None
    conn = source.conn
    members = _members(conn, effect.id)
    own = None if simplified else source.effect_text(effect.id)
    text = own or source.action_text(effect.action)
    args = arguments(effect.params, level)
    if effect.action in CHARACTERISTIC_ACTIONS and text and not own and len(args) > 2:
        text = source.characteristic_text(effect.action, effect.params[4])
    if members and (not text or ('[$' not in text and not own)):
        rendered = [render_effect(source, _effect(conn, member), level, depth + 1)
                    for member in members]
        rendered = [one for one in rendered if one]
        return '\n'.join(rendered) if rendered else None
    if not text or (effect.action in UNNAMED_ACTIONS and not own):
        return None
    odds = chance(effect, level)
    odds_named = _CHANCE.search(text) is not None
    text = _CHANCE.sub(lambda found: _member_chance(conn, members, found, level, odds), text)
    if members:
        text = _MEMBER_LINE.sub(
            lambda found: _member_line(source, members, found, level, depth), text)
        text = _MEMBER_PARAM.sub(
            lambda found: _member_param(conn, members, found, level), text)
    if source.marked_at is not None:
        text = _OF_THE_LEVEL.sub(
            lambda found: found.group(0).replace('[@lv]', str(source.marked_at)).join(LEVEL_MARKS),
            text)
    elif '[@lv]' in text and _of_a_spell(conn, effect.id):
        text = text.replace('[@lv]', str(level))
    text = text.replace('[pl]', BULLET).replace('[lv]', str(LEVEL_WITHOUT_CHARACTER))
    if '[se]' in text:
        text = text.replace('[se]', render_effect(source, effect, level, depth + 1, True) or '')
    text = _STATE_TAG.sub(lambda found: source.state_name(int(found.group(1)))
                          or found.group(0), text)
    level_label = ''
    if effect.action == STATE_ACTION and args:
        state = args[0].whole
        if '[#1]' in text:
            level_label = _state_level_label(source, state, args)
        if len(args) >= 2 and ('[li]' in text or '[lp]' in text):
            text = _state_effect_list(source, text, state, args[1].whole, depth)
        name = source.state_name(state)
        args[0] = name if name is not None else args[0]
    if effect.action == JOB_HARVEST_ACTION and len(args) >= 2 and args[1].whole:
        name = source.job_name(args[1].whole)
        args[1] = name if name is not None else args[1]
    shown = format_text(text, args)
    if level_label:
        shown = shown.rstrip() + ' ' + level_label
    if odds < 100 and not odds_named and not simplified:
        shown = '%s (%d%%)' % (shown.rstrip(), odds)
    shown = _AREA_TAG.sub(lambda found: _spaced_word(
        source, found, source.label('content.6.' + found.group(1)) or ''), shown)
    shown = _FIGHTER_WORD.sub(lambda found: _fighter_word(source, found), shown)
    shown = summons_agreed(_SPACED_NO_WORD.sub('', shown), source.language)
    shown = _TWO_MINUSES.sub('-', html.unescape(shown))
    return _drop_unknown_tokens(source, shown, effect.id)


def _of_a_spell(conn, effect):
    """Whether an effect belongs to a spell, which is read at its character's level."""
    return conn.execute('SELECT 1 FROM effects WHERE id = ? AND root_container_type = ?',
                        (effect, 'SPELL')).fetchone() is not None


def summons_agreed(text, language):
    for pattern, agreed in _SUMMONS_AGREE.get(language, ()):
        text = pattern.sub(agreed, text)
    return text


def _fighter_word(source, found):
    before = _MARKUP.sub('', found.string[:found.start()])
    after = _MARKUP.sub('', found.string[found.end():])
    if found.group(1) == 'paw':
        word = _paw_word(source.language, before, after)
        return _spaced_word(source, found, word) if word else _NO_WORD
    word = '' if found.group(1) in SENTENCE_ICONS else source.label(found.group(1)) or ''
    if source.marked_at is None and _said_beside(source, found.group(1), word, before, after):
        return _NO_WORD
    plural = _PLURAL_AFTER.get(source.language)
    if plural is not None and (plural.search(before) or _BEFORE_A_PLURAL.match(after)):
        if word in _OTHER_PLURALS:
            word = _OTHER_PLURALS[word]
        elif _PLAIN_PLURAL.fullmatch(word):
            word += 's'
    return _spaced_word(source, found, word)


def _paw_word(language, before, after):
    article, noun = PAW[language]
    last = _LAST_WORD.search(before)
    last = last.group(1).lower() if last else ''
    if last == noun.lower() or _PAW_AGAIN.match(after):
        return ''
    named = _NEXT_WORDS.match(after)
    named = named is not None and named.group(1) == noun
    if not last:
        return '' if named else noun
    if last in _PAW_DETERMINED[language].split() or _PAW_MANY.match(after):
        return '' if named else noun.lower()
    return article if named else '%s %s' % (article, noun.lower())


def _said_beside(source, icon, word, before, after):
    """Whether the text already says the word of an icon right beside it; a caster is also
    said by the name of a class."""
    if icon.startswith('rune'):
        return False
    names = {one.lower() for one in re.findall(r'\w+', word) if len(one) >= 4}
    if icon == 'caster':
        names |= source.class_names()
    following, last = _NEXT_WORDS.match(after), _LAST_WORD.search(before)
    beside = [last.group(1)] if last else []
    if following is not None:
        beside += [one for one in following.groups()[:2 if ' ' in word else 1] if one]
    return any(one.lower() in names or one.lower().rstrip('s') in names for one in beside)


def _spaced_word(source, found, word):
    if word and source.marked_at is not None:
        word = word.join(WORD_MARKS)
    before = found.string[found.start() - 1:found.start()] if found.start() else ''
    if word and before and not before.isspace() and before not in "('":
        word = ' ' + word
    if word and found.string[found.end():found.end() + 1].isalnum():
        word += ' '
    return word


def _state_effect_list(source, text, state, state_level, depth):
    effects = effects_of_container(source.conn, 'STATE', state)
    lines = effect_lines(source, effects, state_level, depth + 1)
    listing = '\n'.join(line.text for line in lines)
    return text.replace('[li]', listing).replace('[lp]', listing)


def _state_level_label(source, state, args):
    levels = source.state_levels(state)
    if levels is None or len(args) < 2:
        return ''
    max_level, cumulable = levels
    template = source.label('levelShort.customCumulable' if cumulable
                            else 'levelShort.custom')
    if not template:
        return ''
    shown = format_text(template, [min(max_level, args[1].whole)]).strip()
    return '(%s)' % shown


def _drop_unknown_tokens(source, text, owner):
    unknown = [token for shape, token in token_shapes(text) if shape is None]
    if not unknown:
        return text
    if source.marked_at is None:
        log_unknown(source, [(None, token) for token in unknown], owner)
    for token in unknown:
        text = text.replace(token, '')
    return text


def _member_at(conn, members, path):
    """The effect a path like $2$1 names: member 1 of member 2, None past the end. Four
    sublimations write $1$n for member n of a group whose member 1 holds no group: the
    leading $1 is then the group itself."""
    positions = [int(one) for one in path.split('$')[1:]]
    ident, held = None, members
    for position in positions:
        held = held if ident is None else _members(conn, ident)
        if not 1 <= position <= len(held):
            ident = None
            break
        ident = held[position - 1]
    if ident is None and len(positions) > 1 and positions[0] == 1:
        return _member_at(conn, members, path[2:])
    return None if ident is None else _effect(conn, ident)


def _member_line(source, members, found, level, depth):
    member = _member_at(source.conn, members, found.group(1))
    if member is None:
        return found.group(0)
    return render_effect(source, member, level, depth + 1) or ''


def _member_param(conn, members, found, level):
    member = _member_at(conn, members, found.group(1))
    if member is None:
        return found.group(0)
    index = int(found.group(2))
    values = arguments(member.params, level)
    return _plain(values[index - 1].whole) if index <= len(values) else found.group(0)


def _member_chance(conn, members, found, level, own):
    if not found.group(1):
        return str(own)
    member = _member_at(conn, members, found.group(1))
    return found.group(0) if member is None else str(chance(member, level))


def _lines_of(text):
    lines = []
    for part in text.split('\n'):
        match = _CHARAC.search(part)
        shown = tidy(part)
        if shown:
            lines.append(Line(shown, match.group(1).lower() if match else None))
    return lines


def effect_lines(source, effects, level, depth=0):
    """The lines the game shows for a list of effects, resistance and mastery lines of one
    value gathered where the first of them stands. The game writes such a group as one line,
    the value then the elements' icons: here each element keeps its own line instead."""
    lines = []
    merged = collections.OrderedDict()
    anchor = None
    for effect in effects:
        text = render_effect(source, effect, level, depth)
        if not text:
            continue
        if source.keep_elements:
            text = _ELEMENT.sub(lambda found: chr(ELEMENT_MARK + int(found.group(1))), text)
        parts = _lines_of(_arithmetic(text))
        if effect.action in MERGED_ACTIONS and parts:
            kind, order = MERGED_ACTIONS[effect.action]
            if anchor is None:
                anchor = len(lines)
            value = arguments(effect.params, level)[0].whole
            merged.setdefault((kind, value), []).append((order, parts))
            continue
        lines.extend(parts)
    block = []
    for group in merged.values():
        for _order, parts in sorted(group, key=lambda one: one[0]):
            block.extend(parts)
    if anchor is not None:
        lines[anchor:anchor] = block
    if depth == 0:
        return [Line(localized(line.text, source.language), line.stat) for line in lines]
    return lines


def worn_effects_by_item(conn, item_ids=None):
    """{item id: [Effect]} for every item or for the given ones, in the order the game lists
    them."""
    out = collections.defaultdict(list)
    sql = "SELECT container, %s FROM effects WHERE container_type = 'ITEM_EQUIP'" % EFFECT_COLUMNS
    params = ()
    if item_ids is not None:
        params = tuple(item_ids)
        sql += ' AND container IN (%s)' % ','.join('?' * len(params))
    rows = conn.execute(sql + ' ORDER BY record_order, id', params)
    for row in rows:
        out[row[0]].append(_effect_of_row(row[1:]))
    return out


def item_lines(source, item_id, level, effects=None):
    if effects is None:
        effects = effects_of_container(source.conn, 'ITEM_EQUIP', item_id)
    return effect_lines(
        source, [one for one in effects if not gives_nothing(source, one, level)], level)


def gives_nothing(source, effect, level):
    """True for a displayed bonus worth 0 at a level, such as the '0 Lock' of the Makabra
    items. An effect with a text of its own is never one: its first
    number may be 0 while the text states another."""
    if not effect.display or effect.action == STATE_ACTION or len(effect.params) < 2 \
            or source.effect_text(effect.id):
        return False
    return wakfu_db.level_value(effect.params[0], effect.params[1], level) == 0


def use_lines(source, item_id, level, kind='NORMAL'):
    """The lines of an item's use effects of one kind: the NORMAL rows by default, the
    CRITICAL rows when asked, never both."""
    return effect_lines(source, effects_of_container(source.conn, 'ITEM_USE', item_id,
                                                     kind), level)


def bonus_lines(source, effect_id, level):
    effect = _effect(source.conn, effect_id)
    return [] if effect is None else effect_lines(source, [effect], level)


def log_unknown(source, shapes_and_tokens, owner):
    for shape, token in shapes_and_tokens:
        if shape is None and (owner, token) not in source.unknown:
            source.unknown.add((owner, token))
            LOG.warning('unknown Wakfu text token %s in %s', token, owner)


def _lowercase_first(name):
    return name[:1].lower() + name[1:]


CALL_ALIASES = {'IsBreed': 'critere.casterbreed'}
NEGATED_ALIASES = {'HasEquipmentId': 'critere.nothasequip'}
INVERTED_CALLS = {'HasAnotherSameEquipment': 'critere.hasAnotherSameEquipment'}
COMPARISON_KEYS = {'>': 'critere.sup', '>=': 'critere.supeq', '<': 'critere.inf',
                   '<=': 'critere.infeq'}
JOB_FUNCTIONS = ('GetCraftLevel', 'HasCraft')
ITEM_FUNCTIONS = ('HasEquipmentId',)
BREED_FUNCTIONS = ('IsBreed',)
ACHIEVEMENT_FUNCTIONS = ('IsAchievementComplete', 'IsAchievementActive', 'IsAchievementFailed',
                         'IsAchievementRepeatable', 'IsAchievementRunning')
INSTANCE_FUNCTIONS = ('GetInstanceId',)


def _stat_keys(key):
    key = str(key).lower()
    return ['critere.' + key, 'critere.' + key.replace('_', '.')]


def _call_keys(call, negated):
    name = call.name
    if call.name in wakfu_criteria.STAT_FUNCTIONS and call.args:
        return _stat_keys(call.args[0])
    if name in INVERTED_CALLS:
        return [INVERTED_CALLS[name]] if negated else []
    if negated:
        keys = [NEGATED_ALIASES[name]] if name in NEGATED_ALIASES else []
        return keys + ['critere.not' + name, 'critere.not.' + _lowercase_first(name)]
    if name in CALL_ALIASES:
        return [CALL_ALIASES[name]]
    stripped = name[3:] if name.startswith('Get') else name
    return ['critere.' + _lowercase_first(name), 'critere.' + _lowercase_first(stripped)]


def _label_template(source, keys):
    for key in keys:
        text = source.label(key)
        if text is not None:
            return text
    return None


def _resolved_arguments(source, call, extra):
    values = list(call.args) + ([extra] if extra is not None else [])
    resolved = []
    unnamed = False
    for position, value in enumerate(values):
        if position < len(call.args):
            if call.name in JOB_FUNCTIONS:
                name = source.job_name(value)
            elif call.name in ITEM_FUNCTIONS:
                name = source.item_name(value)
            elif call.name in BREED_FUNCTIONS:
                breed = source.conn.execute('SELECT id FROM breeds WHERE name = ?',
                                            (value,)).fetchone()
                name = source.breed_name(breed[0]) if breed else None
            elif call.name in ACHIEVEMENT_FUNCTIONS:
                name = source.label('content.62.%s' % value)
            elif call.name in wakfu_criteria.STAT_FUNCTIONS:
                continue
            else:
                name = None
            if name is None and isinstance(value, int):
                unnamed = True
                value = ''
            resolved.append(name if name is not None else value)
        else:
            if call.name in INSTANCE_FUNCTIONS:
                value = source.label('content.77.%s' % value) or value
            if isinstance(value, int) and not isinstance(value, bool):
                unnamed = True
                value = ''
            resolved.append(value)
    return resolved, unnamed


def _atom_condition(source, node, negated):
    call, comparison, value = (node.call, node.op, node.value) if isinstance(
        node, wakfu_criteria.Compare) else (node, None, None)
    missing = []
    negated = negated or comparison == '!='
    if negated and comparison in COMPARISON_KEYS:
        raise wakfu_criteria.CriteriaError('a negated ordered comparison')
    keys = _call_keys(call, negated)
    template = _label_template(source, keys)
    if template is None:
        return Condition('', ('label:' + call.name,))
    extra = value if comparison in ('==', '!=') and not call.args else None
    resolved, unnamed = _resolved_arguments(source, call, extra)
    if unnamed:
        missing.append('name:' + call.name)
    text = format_text(template, resolved).rstrip()
    shown = [str(one) for one in resolved if one != '']
    if '[#1]' not in template and shown and call.name not in wakfu_criteria.STAT_FUNCTIONS:
        text = (text + ' ' + ' '.join(shown)).strip()
    if comparison in COMPARISON_KEYS:
        shape = source.label(COMPARISON_KEYS[comparison])
        if shape is None:
            return Condition(text, tuple(missing) + ('label:' + comparison,))
        text = format_text(shape, [text, value])
    elif comparison not in (None, '==', '!='):
        missing.append('label:' + comparison)
    return Condition(html.unescape(text), tuple(missing))


def _node_conditions(source, node, negated=False):
    if isinstance(node, wakfu_criteria.Hidden):
        return []
    if isinstance(node, wakfu_criteria.Const):
        if node.value:
            return []
        template = source.label('critere.false')
        return [Condition(template or '', () if template else ('label:False',))]
    if isinstance(node, wakfu_criteria.Not):
        return _node_conditions(source, node.child, not negated)
    if isinstance(node, wakfu_criteria.And):
        if negated and len(node.children) > 1:
            raise wakfu_criteria.CriteriaError('a negated conjunction')
        return [one for child in node.children
                for one in _node_conditions(source, child, negated)]
    if isinstance(node, wakfu_criteria.Or):
        if negated and len(node.children) > 1:
            raise wakfu_criteria.CriteriaError('a negated disjunction')
        parts = [one for child in node.children
                 for one in _node_conditions(source, child, negated)]
        parts = [one for one in parts if one.text or one.missing]
        if not parts:
            return []
        texts = list(collections.OrderedDict.fromkeys(one.text for one in parts if one.text))
        return [Condition(' / '.join(texts),
                          tuple(collections.OrderedDict.fromkeys(
                              reason for one in parts for reason in one.missing)))]
    if isinstance(node, (wakfu_criteria.Call, wakfu_criteria.Compare)):
        return [_atom_condition(source, node, negated)]
    return [Condition('', ('shape:' + type(node).__name__,))]


def condition_lines(source, criteria):
    """The conditions of a criterion text in the game's wording: a list of Condition."""
    if not criteria or not criteria.strip():
        return []
    return [Condition(localized(one.text, source.language), one.missing)
            for one in _node_conditions(source, wakfu_criteria.parse(criteria))]
