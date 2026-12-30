# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The enchantment workshop and characteristics editor of a solved Wakfu build."""

import collections
import contextlib
import functools
import html
import json

from django.http import Http404
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.translation import gettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from chardata import wakfu_counted, wakfu_enchant, wakfu_game_text, wakfu_items
from chardata import wakfu_encyclopedia_data as data
from chardata.util import (HttpResponseJson, get_char_or_raise, json_for_script,
                           remove_cache_for_char, set_response)
from chardata.wakfu_encyclopedia_view import (ENGLISH_ONLY_LANGUAGES, GAME_TEXT_LANGUAGE,
                                              _item_path, _picture)
from chardata.wakfu_solution_page import OTHER_LABELS
from fashionistapulp import (wakfu_aptitudes, wakfu_criteria, wakfu_defense, wakfu_legality,
                             wakfu_runes, wakfu_sublimations)
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.wakfu_slots import SOLVED_SLOTS
from fashionistapulp.wakfu_stats import OUT_OF_COMBAT_CAPS, SPREAD_FAMILIES

FIRST_TOTALS = ('ap', 'mp', 'wp', 'range', 'hp', 'hp_percent', 'armor', 'block', 'ferocity')
_TITLE_KEY = 'aptitude.common.title'

Texts = collections.namedtuple('Texts', 'labels sublimations characteristics')


def _rule_text(rule):
    """The sentence of a broken rule, its placeholders filled by the caller."""
    return {
        wakfu_legality.RUNE_COLOUR:
            gettext('%(item)s, socket %(number)s: the socket colour does not match this rune.'),
        wakfu_legality.RUNE_TIER:
            gettext('%(item)s, socket %(number)s: this rune level asks for a higher level item.'),
        wakfu_legality.RUNE_SOCKET:
            gettext('%(item)s, socket %(number)s: this rune cannot go there.'),
        wakfu_legality.RUNE_UNKNOWN:
            gettext('%(item)s, socket %(number)s: this rune cannot go there.'),
        wakfu_legality.SUBLIMATION_PATTERN:
            gettext('%(item)s: the sockets do not follow the colour order of %(name)s, '
                    'so this set cannot be saved. Reorder them or change the sublimation.'),
        wakfu_legality.SUBLIMATION_SOCKETS:
            gettext('%(item)s: %(name)s cannot go on this item.'),
        wakfu_legality.SUBLIMATION_RARITY:
            gettext('%(item)s: %(name)s cannot go on this item.'),
        wakfu_legality.SUBLIMATION_UNKNOWN:
            gettext('%(item)s: %(name)s cannot go on this item.'),
        wakfu_legality.RELIC_SUBLIMATION:
            gettext('%(item)s: a build holds only one sublimation of this kind.'),
        wakfu_legality.EPIC_SUBLIMATION:
            gettext('%(item)s: a build holds only one sublimation of this kind.'),
        wakfu_legality.APTITUDE_CAP:
            gettext('%(name)s: more points than it can take.'),
        wakfu_legality.APTITUDE_BUDGET:
            gettext('%(name)s: more points than your level gives.'),
        wakfu_legality.CAP:
            gettext('%(name)s: over the limit of the game.'),
    }.get(rule)


def _game_language():
    language = get_supported_language()
    return GAME_TEXT_LANGUAGE if language in ENGLISH_ONLY_LANGUAGES else language


def _game_text_lang():
    """The lang attribute of game texts, '' when they are in the language of the page."""
    return GAME_TEXT_LANGUAGE if get_supported_language() in ENGLISH_ONLY_LANGUAGES else ''


@functools.lru_cache(maxsize=16)
def _texts(stamp, language):
    """The game's names in one language; the stamp drops them when the database changes."""
    structure = get_structure(data.GAME_VERSION)
    block = wakfu_sublimations.load()
    with contextlib.closing(data.connect()) as conn:
        source = wakfu_game_text.TextSource(conn, language)
        labels = data.stat_labels(conn, language)
        sublimations = {}
        for ident, (state, level, kind, _pattern) in (block.SUBLIMATIONS if block else {}).items():
            name = source.state_name(state) or block.STATES[state]['name']
            sublimations[ident] = (
                '%s %d' % (name, level) if kind == wakfu_sublimations.KIND_NORMAL else name)
        title = dict(conn.execute(
            'SELECT language, text FROM client_aptitude_texts WHERE key = ?', (_TITLE_KEY,)))
    table = wakfu_aptitudes.table(structure, max(max(one) for one in
                                                 structure.aptitude_categories.values()), False)
    for ident, (_category, _cap, lines, _notes) in table.abilities.items():
        if len(lines) == 1:
            labels.setdefault(lines[0][0], structure.aptitude_ability_names[(ident, language)])
    return Texts(labels, sublimations, title.get(language) or title[GAME_TEXT_LANGUAGE])


@functools.lru_cache(maxsize=2048)
def _sublimation_lines(stamp, language, ident):
    state, level = wakfu_sublimations.load().SUBLIMATIONS[ident][:2]
    with contextlib.closing(data.connect()) as conn:
        source = wakfu_game_text.TextSource(conn, language)
        effects = wakfu_game_text.effects_of_container(conn, 'STATE', state)
        return tuple(html.unescape(strip_tags(line.text))
                     for line in wakfu_game_text.effect_lines(source, effects, level))


def _label(texts, key):
    """The game's label of a stat, or ours for the few the item texts never name."""
    return texts.labels.get(key) or {
        'armor': gettext('Armor'),
        'indirect_dmg': gettext('% Indirect damage'),
        'life_stolen_bonus': gettext('% Life steal'),
        'osamodas_summon_cooldown': gettext('Osamodas summon cooldown'),
    }.get(key) or str(OTHER_LABELS.get(key, key))


def _shown_totals(structure, snap, totals):
    """The totals as the player reads them: the class's base values, the health points, and
    the part every element gets inside each of the four."""
    shown = collections.Counter(totals)
    counted = {name.lower() for name in OUT_OF_COMBAT_CAPS} | {'hp'}
    for key, (low, _high) in wakfu_criteria.base_values(structure, snap['class_id']).items():
        if low and key not in counted:
            shown[key] += low
    for family, elements in SPREAD_FAMILIES.items():
        shared = shown.pop(family, 0)
        for key in elements:
            shown[key] += shared
    shown['hp'] = wakfu_defense.life(snap['level'], totals)
    return shown


def _rows(structure, snap, texts, before, now):
    before, now = (_shown_totals(structure, snap, totals) for totals in (before, now))
    keys = sorted(set(before) | set(now), key=lambda key: (
        FIRST_TOTALS.index(key) if key in FIRST_TOTALS else len(FIRST_TOTALS),
        _label(texts, key)))
    return [{'key': key, 'label': _label(texts, key), 'game': key in texts.labels,
             'before': before[key], 'now': now[key]}
            for key in keys if before[key] or now[key]]


def _problem(problem, texts, names, structure, language):
    ident = problem.ident
    template = _rule_text(problem.rule)
    if template is None:
        template = (gettext('%(item)s: its equipment condition is no longer met.')
                    if problem.position else gettext('These choices break a rule of the game.'))
    name = ident
    if problem.rule in (wakfu_legality.APTITUDE_CAP, wakfu_legality.APTITUDE_BUDGET):
        name = structure.aptitude_ability_names.get((ident, language), ident)
    elif problem.rule == wakfu_legality.CAP:
        name = _label(texts, ident)
    elif problem.index is None:
        name = texts.sublimations.get(ident, ident)
    return {'position': problem.position, 'index': problem.index, 'ident': ident,
            'text': template % {'item': names.get(problem.position, ''), 'name': name,
                                'number': (problem.index or 0) + 1}}


def _note(state, reading, lines):
    """Why a chosen sublimation adds nothing, or not all of its level, to the totals."""
    report = reading.states.get(state)
    if report is None:
        return ''
    if not report.lines:
        return (gettext('Not in the totals: its effect depends on the fight.') if report.condition
                else gettext('Not in the totals: its condition is not met.'))
    if report.cap is not None and report.summed > report.cap:
        return gettext('Its levels add up to %(sum)s, %(cap)s count at most.') % {
            'sum': report.summed, 'cap': report.cap}
    if wakfu_counted.counted(wakfu_sublimations.load().STATES[state], lines) == wakfu_counted.PART:
        return gettext('Only part of it is in the totals.')
    return ''


def _reading(structure, snap, choices, names):
    """What the page shows for a set of choices, as JSON-ready data."""
    language = _game_language()
    stamp = data._stamp()
    texts = _texts(stamp, language)
    block = wakfu_sublimations.load()
    reading = wakfu_enchant.read(structure, snap, choices)
    before = wakfu_enchant.read(structure, snap, wakfu_enchant.solver_choices(snap))
    refused = {(one.position, one.ident) for one in reading.problems}
    notes = {}
    for kind, chosen in (('sublimation', choices.sublimations), ('special', choices.specials)):
        for position, ident in chosen.items():
            if ident not in block.SUBLIMATIONS:
                continue
            lines = _sublimation_lines(stamp, language, ident)
            notes['%s-%s' % (kind, position)] = {
                'lines': lines,
                'note': ('' if (position, ident) in refused
                         else _note(block.SUBLIMATIONS[ident][0], reading, lines))}
    return {
        'rows': _rows(structure, snap, texts, before.totals, reading.totals),
        'problems': [_problem(one, texts, names, structure, language)
                     for one in reading.problems],
        'fitting': {position: ['-'.join(map(str, one))
                               for one in wakfu_enchant.fitting_patterns(sockets)]
                    for position, sockets in choices.runes.items()},
        'notes': notes,
    }


def _worn_names(structure, snap):
    items = data.index(_game_language()).by_id
    return {position: (items[item.id].name if item.id in items
                       else wakfu_items.item_name(item.id, _game_language()) or item.name)
            for position, item in wakfu_enchant.worn_items(structure, snap).items()}


def _item_cards(structure, snap, names):
    index = data.index(_game_language()).by_id
    worn = wakfu_enchant.worn_items(structure, snap)
    cards = []
    for position in SOLVED_SLOTS:
        item = worn.get(position)
        if item is None:
            continue
        count = wakfu_runes.sockets_of(item)
        kind = wakfu_sublimations.special_kind(item)
        if not count and kind is None:
            continue
        name = names[position]
        entry = index.get(item.id)
        cards.append({
            'position': position, 'name': name, 'level': item.level, 'kind': kind,
            'sockets': range(count),
            'image_url': _picture(name, entry.gfx if entry else None)[0],
            'url': _item_path(item.id, name) if entry else None,
        })
    return cards


def _per_point(texts, lines):
    if not lines:
        return gettext('Not in the totals: its effect depends on the fight.')
    return ', '.join('%+d %s' % (value, _label(texts, key)) for key, value in lines)


def _categories(structure, snap, texts):
    language = _game_language()
    level = snap['level']
    budgets = wakfu_aptitudes.budgets(structure, level)
    caps = wakfu_aptitudes.caps(structure, level)
    table = wakfu_aptitudes.table(structure, level, snap['battleground'])
    found = collections.defaultdict(list)
    for ident, (category, _cap, lines, _notes) in sorted(table.abilities.items()):
        found[category].append({
            'id': ident, 'name': structure.aptitude_ability_names[(ident, language)],
            'cap': caps[ident], 'single': structure.aptitude_abilities[ident][1] == 1,
            'per_point': _per_point(texts, lines)})
    return [{'id': category, 'budget': budgets[category], 'abilities': found[category],
             'name': structure.aptitude_category_names[(category, language)]}
            for category in sorted(budgets) if found[category]]


@functools.lru_cache(maxsize=1)
def _scrolls_of_the_game(stamp):
    with contextlib.closing(data.connect()) as conn:
        return frozenset(row[0] for row in conn.execute('SELECT item FROM sublimations'))


def _offered(block, snap, choices):
    """The sublimations to pick from: the chosen ones, then one scroll the game has per effect."""
    chosen = {ident for one in (choices, wakfu_enchant.solver_choices(snap))
              for ident in (*one.sublimations.values(), *one.specials.values())}
    known = _scrolls_of_the_game(data._stamp())
    seen = {row for ident, row in block.SUBLIMATIONS.items() if ident in chosen}
    for ident, row in sorted(block.SUBLIMATIONS.items()):
        if ident in chosen:
            yield ident, row
        elif ident in known and row not in seen:
            seen.add(row)
            yield ident, row


def _script_data(structure, snap, char, choices, texts, names):
    language = _game_language()
    worn = wakfu_enchant.worn_items(structure, snap)
    runes = sorted(wakfu_runes.valued(structure).values(), key=lambda rune: rune.id)
    block = wakfu_sublimations.load()
    normal, special = [], []
    for ident, (_state, _level, kind, pattern) in _offered(block, snap, choices):
        name = texts.sublimations[ident]
        if kind == wakfu_sublimations.KIND_NORMAL:
            normal.append([ident, name, '-'.join(map(str, pattern))])
        else:
            special.append([ident, name, kind])
    return {
        'result': wakfu_enchant.revision(snap, char),
        'lang': _game_text_lang(),
        'urls': {name: reverse('wakfu:enchant_' + name, args=(char.pk,))
                 for name in ('preview', 'save', 'reset')},
        'choices': _choices_json(choices),
        'edited': wakfu_enchant.is_edited(char, snap),
        'runes': [{'id': rune.id, 'colour': rune.colour,
                   'name': rune.names.get(language) or rune.names[GAME_TEXT_LANGUAGE],
                   'doubles': sorted(rune.doubles),
                   'values': [wakfu_runes.value(rune, tier, False)
                              for tier in range(1, len(rune.costs) + 1)],
                   'doubled': [wakfu_runes.value(rune, tier, True)
                               for tier in range(1, len(rune.costs) + 1)],
                   'allowed': {position: wakfu_runes.allowed_tier(rune, item.level)
                               for position, item in worn.items()}}
                  for rune in runes],
        'white': wakfu_runes.WHITE,
        'sublimations': sorted(normal, key=lambda one: (one[1], one[0])),
        'specials': sorted(special, key=lambda one: (one[1], one[0])),
        'reading': _reading(structure, snap, choices, names),
        'texts': {
            'colours': [gettext('No colour'), gettext('Red'), gettext('Green'), gettext('Blue'),
                        gettext('White')],
            'empty': gettext('Empty'),
            'none': gettext('No sublimation'),
            'level': gettext('Level %(level)s: +%(value)s'),
            'fits': gettext('Fits the sockets'),
            'other': gettext('Needs another colour order'),
            'unsaved': gettext('Changes not saved yet'),
            'same': gettext('Nothing to save'),
            'saved': gettext('Saved'),
            'failed': gettext('That did not work. Check your connection and try again.'),
            'stale': gettext('This build has a new result. Reload the page.'),
            'refused': gettext('Not saved: fix the points listed above.'),
            'full': gettext('No points left in this category.'),
            'runeOut': gettext('Rune taken out: %(rune)s does not fit this colour.'),
        },
    }


def _choices_json(choices):
    return {'runes': {position: [list(one) for one in sockets]
                      for position, sockets in choices.runes.items()},
            'sublimations': choices.sublimations, 'specials': choices.specials,
            'aptitudes': choices.aptitudes}


def _editor_choices(structure, snap, choices):
    worn = wakfu_enchant.worn_items(structure, snap)
    return choices._replace(
        runes={position: sockets[:wakfu_runes.sockets_of(worn[position])]
               for position, sockets in choices.runes.items() if position in worn},
        aptitudes={ident: points for ident, points in choices.aptitudes.items()
                   if ident in structure.aptitude_abilities})


def editor_context(char):
    """The `editor` of chardata/wakfu/enchant_editor.html, None for a build with no result."""
    snap = wakfu_enchant.stored_result(char)
    if snap is None:
        return None
    structure = get_structure(data.GAME_VERSION)
    texts = _texts(data._stamp(), _game_language())
    names = _worn_names(structure, snap)
    choices = _editor_choices(structure, snap, wakfu_enchant.choices_of(char, snap))
    return {
        'lang': _game_text_lang(),
        'title': texts.characteristics,
        'cards': _item_cards(structure, snap, names),
        'categories': _categories(structure, snap, texts),
        'data': json_for_script(_script_data(structure, snap, char, choices, texts, names)),
    }


@never_cache
@require_safe
def enchant(request, char_id):
    char = get_char_or_raise(request, char_id)
    return set_response(request, 'chardata/wakfu/enchant.html', {
        'char_id': char.pk,
        'editor': editor_context(char),
        'game_text_lang': _game_text_lang(),
    }, char)


def _answer(status, **payload):
    return HttpResponseJson(json.dumps(payload), status=status)


def _read_request(request, char_id, parse=wakfu_enchant.parse):
    """(char, snapshot, structure, Choices or None, error response or None)."""
    char = get_char_or_raise(request, char_id)
    snap = wakfu_enchant.stored_result(char)
    if snap is None:
        raise Http404
    structure = get_structure(data.GAME_VERSION)
    try:
        payload = json.loads(request.body)
        if not isinstance(payload, dict):
            raise ValueError('an object is expected')
        if payload.get('result') != wakfu_enchant.revision(snap, char):
            return char, snap, structure, None, _answer(409, error='stale')
        choices = parse(structure, snap, payload)
    except (ValueError, RecursionError):
        return char, snap, structure, None, _answer(400, error='malformed')
    return char, snap, structure, choices, None


@require_POST
def enchant_preview(request, char_id):
    _char, snap, structure, choices, error = _read_request(request, char_id)
    if error is not None:
        return error
    return _answer(200, reading=_reading(structure, snap, choices, _worn_names(structure, snap)))


@require_POST
def enchant_save(request, char_id):
    char, snap, structure, choices, error = _read_request(request, char_id)
    if error is not None:
        return error
    reading = _reading(structure, snap, choices, _worn_names(structure, snap))
    if reading['problems']:
        return _answer(400, error='refused', reading=reading)
    try:
        wakfu_enchant.save(char, snap, choices)
    except wakfu_enchant.StaleResult:
        return _answer(409, error='stale')
    remove_cache_for_char(char.pk)
    return _answer(200, result=wakfu_enchant.revision(snap, char), reading=reading)


@require_POST
def enchant_reset(request, char_id):
    char, snap, structure, choices, error = _read_request(
        request, char_id, lambda _structure, held, _payload: wakfu_enchant.solver_choices(held))
    if error is not None:
        return error
    choices = _editor_choices(structure, snap, choices)
    try:
        wakfu_enchant.reset(char, snap)
    except wakfu_enchant.StaleResult:
        return _answer(409, error='stale')
    remove_cache_for_char(char.pk)
    return _answer(200, result=wakfu_enchant.revision(snap, char),
                   choices=_choices_json(choices),
                   reading=_reading(structure, snap, choices, _worn_names(structure, snap)))
