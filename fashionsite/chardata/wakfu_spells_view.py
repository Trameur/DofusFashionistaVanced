# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu spell pages: the spells of each class, and those of a build with its deck and
its best turn. Every figure is computed by wakfu_turn."""

import collections
import types

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseRedirect, QueryDict
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext, gettext_lazy as _, ngettext, pgettext_lazy

from chardata import (wakfu_build_options, wakfu_builds, wakfu_counted, wakfu_deck, wakfu_enchant,
                      wakfu_page_turn, wakfu_solution)
from chardata import wakfu_spells_data as data
from chardata.build_name import display_name
from chardata.official_site import _slugify_name
from chardata.util import get_char_encoded_or_raise, get_char_or_raise, safe_int, set_response
from chardata.wakfu_create_view import solution_url
from chardata.wakfu_page_turn import (ALLY_ARMOR, DAMAGE, GOAL_OF_PRESET, GOALS, HEAL, SELF_ARMOR,
                                      best_turn, with_an_answer)
from chardata.wakfu_encyclopedia_view import (ENGLISH_ONLY_LANGUAGES, GAME_TEXT_LANGUAGE,
                                              SITE_ORIGIN, _breadcrumb_jsonld, _language_links,
                                              _moved, _url_language)
from fashionistapulp import (wakfu_criteria, wakfu_defense, wakfu_family, wakfu_legality,
                             wakfu_sublimations, wakfu_turn, wakfu_value)
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import SUPPORTED_LANGUAGES, get_supported_language
from static_s3.templatetags.static_s3 import static

ORIENTATIONS = collections.OrderedDict((
    ('front', _('Facing the enemy')), ('side', _('From the side')), ('rear', _('From behind'))))
REACHES = collections.OrderedDict((('melee', pgettext_lazy('wakfu', 'Melee')), ('distance', _('Distance'))))
ELEMENTS = collections.OrderedDict((
    ('fire', _('Fire')), ('water', _('Water')), ('earth', _('Earth')), ('air', _('Air'))))
DAMAGE_NAMES = {
    'fire': _('Fire damage'), 'water': _('Water damage'), 'earth': _('Earth damage'),
    'air': _('Air damage'), 'light': _('Light damage')}
#: The totals the page lets the reader change, in the order it shows them
SHEET_KEYS = (
    'ap', 'mp', 'wp', 'ferocity', wakfu_value.ELEMENTAL_MASTERY,
    'dmg_fire_percent', 'dmg_water_percent', 'dmg_earth_percent', 'dmg_air_percent',
    'melee_dmg', 'ranged_dmg', 'critical_bonus', 'backstab_bonus', 'berserk_dmg',
    'heal_in_percent', 'final_dmg_in_percent')
SHEET_LIMIT = 100000
POINTS = frozenset(('ap', 'mp', 'wp'))
#: The most AP, MP or WP a reader can type, to bound the time a turn takes
POINTS_LIMIT = 50


def beside_the_totals():
    """{stat key: base value} the game shows in a sheet and the value model adds itself."""
    return {'ferocity': int(wakfu_value.rule('base_critical_hit_percent'))}


STAT_NAMES = {
    'ferocity': _('Critical hit'),
    'final_dmg_in_percent': _('damage inflicted'),
    'final_heal_in_percent': _('healing performed'),
    'final_dmg_critical_percent': _('damage inflicted on critical hits'),
    'final_dmg_normal_percent': _('damage inflicted on normal hits'),
    'final_dmg_light_percent': _('damage inflicted with Light'),
    'final_dmg_fire_percent': _('damage inflicted in the Fire element'),
    'final_dmg_water_percent': _('damage inflicted in the Water element'),
    'final_dmg_earth_percent': _('damage inflicted in the Earth element'),
    'final_dmg_air_percent': _('damage inflicted in the Air element'),
    'final_heal_critical_percent': _('healing performed on critical hits'),
    'final_heal_normal_percent': _('healing performed on normal hits'),
    'hp_percent': _('health points'),
    'indirect_dmg': _('indirect damage'),
    'osamodas_summon_cooldown': _('turns before a new summon'),
}
PERCENT_STATS = frozenset((
    'armor_given_percent', 'armor_received_percent', 'block', 'ferocity', 'final_dmg_in_percent',
    'final_heal_in_percent', 'hp_percent', 'indirect_dmg', 'final_dmg_critical_percent',
    'final_dmg_normal_percent', 'final_dmg_light_percent', 'final_heal_critical_percent',
    'final_heal_normal_percent')) | frozenset(wakfu_value.ELEMENT_DAMAGE.values())

CONDITION_NAMES = {
    wakfu_turn.ENEMY: _('cast on an enemy'),
    wakfu_turn.EVENT: _('lands on a later event, not on the cast'),
    wakfu_turn.OTHERWISE: _('when the condition before it does not hold'),
    wakfu_turn.PICTURED: _('cast on one kind of target'),
    wakfu_turn.OBJECT: _('cast on an object'),
    wakfu_turn.STILL: _('the caster has not moved this turn'),
    'damage bonus': _('a percent damage bonus'),
    wakfu_turn.GAIN: _('gives AP or WP'),
    wakfu_turn.BONUS: _('gives a bonus to damage or Critical Hit'),
    wakfu_turn.HEAL_BONUS: _('gives a bonus to heals or Critical Hit'),
    'repeat': _('repeats or doubles its effects'),
    'next cast': _('changes a later cast'),
    'carrying': _('the Pandawa carries a target'),
    'bounce': _('bounces to another enemy'),
    'summon target': _('the target is a summon'),
    'portal': _('through a portal'),
    'turret': _('a turret is on the field'),
    'enutrof form': _('in Enutrof form'),
}
#: Conditions the game names itself, by the French name of the state
CONDITION_STATES = {
    wakfu_turn.BERSERK: 'Berserk', wakfu_turn.AURA: 'Bellaura', 'serein': 'Serein',
    'exalte': 'Exalté', 'fourbe': 'Fourbe', 'fuyard': 'Fuyard',
    'precise shot': 'Tir précis', 'dragon form': 'Forme draconique',
    'phorzerker form': 'Phorzerker'}
UNREAD_FIGURE = _('a figure we could not read')
UNNAMED_CONDITION = _("under a condition of the spell's text")

#: Why an effect of a passive stays out of the totals, by family of the generated block
NOT_COUNTED = {
    'D': _('it depends on the turn'),
    'E': _('the fight settles it'),
    'F': _('a heal that needs a trigger'),
    'G': _('armor or resistance that needs a trigger'),
    'H': _('AP, MP or WP that need a trigger or a condition'),
    'I': _('an effect that is not a stat'),
    'J': _('the game files give no figure for it'),
}
REFUSALS = {
    wakfu_deck.ACTIVE_UNKNOWN: _('This class cannot take one of these spells.'),
    wakfu_deck.ACTIVE_LEVEL: _('One of these spells unlocks above the level of the build.'),
    wakfu_deck.ACTIVE_TWICE: _('A spell can be in the deck only once.'),
    wakfu_deck.ACTIVE_SLOTS: _('There are more active spells than open slots at this level.'),
    wakfu_legality.PASSIVE_UNKNOWN: _('This class cannot take one of these spells.'),
    wakfu_legality.PASSIVE_CLASS: _('This class cannot take one of these spells.'),
    wakfu_legality.PASSIVE_LEVEL: _('One of these spells unlocks above the level of the build.'),
    wakfu_legality.PASSIVE_TWICE: _('A spell can be in the deck only once.'),
    wakfu_legality.PASSIVE_SLOTS: _('There are more passives than open slots at this level.'),
}
ARMOR_FOR = {'allies': _('Armor for allies'), 'caster': _('Armor for the caster')}
NO_ROLE = types.SimpleNamespace(damage_inflicted=0)
NO_TOTALS = collections.Counter()


def _whole(number):
    return int(round(number))


def _condition_name(key, heading, idx):
    for negation in (wakfu_turn.NOT, 'not '):
        if key.startswith(negation):
            inner = key[len(negation):]
            if inner.startswith(wakfu_turn.NOT):
                return _condition_name(inner[len(wakfu_turn.NOT):], heading, idx)
            name = _condition_name(inner, heading, idx)
            if name == heading == 'Sinon':
                return str(CONDITION_NAMES[wakfu_turn.OTHERWISE])
            if name == str(UNNAMED_CONDITION):
                return name
            return gettext('not: %(condition)s') % {'condition': name}
    if key in CONDITION_STATES:
        return idx.states.get(CONDITION_STATES[key], CONDITION_STATES[key])
    if key in CONDITION_NAMES:
        return str(CONDITION_NAMES[key])
    if idx.language == wakfu_turn.TEXT_LANGUAGE and heading:
        return heading
    return str(UNNAMED_CONDITION)


def _marks(row, idx):
    """What a row needs to land, in words; nothing for a row that always lands."""
    heading = getattr(row, 'heading', '')
    marks = [_condition_name(key, heading, idx)
             for key in sorted(row.conditions - wakfu_turn.DEFAULT_CONDITIONS)]
    marks += [_condition_name('not ' + key, heading, idx) for key in sorted(row.unless)]
    return list(dict.fromkeys(marks))


class Sheet:
    """What the figures of a page are read with: totals, reach, side and Berserk."""

    def __init__(self, totals=NO_TOTALS, reach=None, orientation='front', berserk=False,
                 aura=None):
        self.totals = totals
        self.reach = reach
        self.orientation = orientation
        self.berserk = berserk
        self.aura = aura

    def accepted(self, row, reach):
        found = set(wakfu_turn.DEFAULT_CONDITIONS)
        if self.berserk or wakfu_turn.BERSERK in row.conditions:
            found.add(wakfu_turn.BERSERK)
        return frozenset(found | set(wakfu_page_turn.aura_condition(self.aura, reach)))

    def damage(self, spell, row):
        """(normal hit, critical hit) of one damage row, one hit on one target."""
        reach = wakfu_turn.natural_reach(spell, self.reach)
        accepted = self.accepted(row, reach)
        inflicted = wakfu_turn.inflicted_on(NO_ROLE, self.totals, accepted, self.aura)
        one = row._replace(hits=1)
        return tuple(_whole(wakfu_turn._hit(one, self.totals, reach, self.orientation,
                                            accepted, inflicted, chance)) for chance in (0, 1))

    def heal(self, spell, row):
        if row.percent:
            return row.base, row.critical
        reach = wakfu_turn.natural_reach(spell, self.reach)
        accepted = self.accepted(row, reach)
        performed = wakfu_turn.heals_performed(self.totals, accepted, self.aura)
        one = row._replace(hits=1)
        return tuple(_whole(wakfu_turn._heal_worth(
            one, spell, self.totals, reach, accepted, chance, performed)) for chance in (0, 1))

    def armor(self, row):
        """[(name, (normal, critical))] of one armor row, one entry a side when they differ."""
        sides = set(row.recipients or ())
        shown = [(side, tuple(_whole(one * wakfu_defense.armor_gain(self.totals, side))
                              for one in (row.base, row.critical)))
                 for side in ('allies', 'caster')
                 if side in sides or side == 'caster' and 'allies' not in sides]
        if len(shown) == 2 and shown[0][1] == shown[1][1]:
            return [(_('Armor for the caster and allies'), shown[0][1])]
        return [(ARMOR_FOR[side], figures) for side, figures in shown]


def _row_context(row, name, element, figures, marks):
    if row.mode == 'adds':
        marks = marks + [gettext('added to the hit')]
    elif row.mode == 'instead':
        marks = marks + [gettext('replaces the hit')]
    return {
        'name': str(name), 'element': element or '', 'normal': figures[0],
        'critical': figures[1], 'percent': bool(getattr(row, 'percent', False)),
        'hits': row.hits if row.hits > 1 else 0, 'area': bool(row.area), 'marks': marks,
        'conditional': bool(marks)}


def _plain_rows(class_id, family, idx):
    """{spell id: ids of the heal or armor rows that land on a plain target}: their figure
    is in the text of the spell and they ask for no state, passive or summon."""
    plain = {}
    for spell in getattr(data.figures(class_id, data.TOP_LEVEL), family):
        text = data.figures_of_the_text(idx.spells[spell.id])
        context = wakfu_turn._context(spell, family, wakfu_turn.natural_reach(spell, None), {}, ())
        plain[spell.id] = {row.id for row in spell.rows if row.base in text
                           and wakfu_family.row_holds(row, spell, context)}
    return plain


def _shown_rows(rows, plain, idx, marks_of=lambda row: []):
    """[(row, marks)] of the heal or armor rows of a spell: one the client switched off is left
    out, and so is one the text does not explain when its figure is shown already."""
    unnamed, read = [str(UNNAMED_CONDITION)], []
    for row in rows:
        if wakfu_family.never_lands(row):
            continue
        marks = marks_of(row)
        if not marks and row.id not in plain:
            marks = [gettext('with %(passive)s in the deck') % {'passive': idx.spells[one].name}
                     for one in wakfu_family.passives_asked(row) if one in idx.spells] or unnamed
        read.append((row, marks))

    def figure(row):
        return (row.element, row.base, row.critical, row.percent, row.recipients)

    shown, held = [], {figure(row) for row, marks in read if not marks}
    for row, marks in read:
        key = figure(row) if marks == unnamed else (figure(row), tuple(marks))
        if marks and key in held:
            continue
        held.add(key)
        shown.append((row, marks))
    return shown


def _left_out(class_id, family, idx):
    """The ids of the active spells whose text gives a heal or armor no row shows."""
    figures = {spell.id: spell for spell in getattr(data.figures(class_id, data.TOP_LEVEL), family)}
    plain, texts = _plain_rows(class_id, family, idx), data.english_lines(class_id)
    if family == 'armor':
        return {ident for ident in idx.by_breed.get(class_id, ())
                if not idx.spells[ident].passive
                and not (ident in figures and figures[ident].rows)
                and data.lines_that_give(texts[ident], family)}
    found = set()
    for ident in idx.by_breed.get(class_id, ()):
        rows = figures[ident].rows if ident in figures else ()
        shown = _shown_rows(rows, plain.get(ident, ()), idx, lambda row: _marks(row, idx))
        if not idx.spells[ident].passive and data.heals_left_out(
                texts[ident], [row.base for row, _marked in shown]):
            found.add(ident)
    return found


def _rows_by_spell(class_id, level, sheet, idx):
    """{spell id: (rows, notes)} of the damage, the heals and the armor of a class."""
    figures = data.figures(class_id, level)
    plain = {family: _plain_rows(class_id, family, idx) for family in ('heal', 'armor')}
    rows, notes = collections.defaultdict(list), collections.defaultdict(list)
    for spell in figures.damage:
        for row in spell.rows:
            rows[spell.id].append(_row_context(
                row, DAMAGE_NAMES[row.element], row.element, sheet.damage(spell, row),
                _marks(row, idx)))
        if spell.skipped:
            notes[spell.id].append(gettext(
                'This spell holds a damage figure we could not read; its text gives it.'))
    for spell in figures.heal:
        for row, marks in _shown_rows(spell.rows, plain['heal'].get(spell.id, ()), idx,
                                      lambda row: _marks(row, idx)):
            rows[spell.id].append(_row_context(
                row, _('Healing'), row.element, sheet.heal(spell, row), marks))
    for ident in _left_out(class_id, 'heal', idx):
        notes[ident].append(gettext(
            'This spell also heals in a way we do not compute; its text says how.'))
    for spell in figures.armor:
        for row, marks in _shown_rows(spell.rows, plain['armor'].get(spell.id, ()), idx):
            for name, both in sheet.armor(row):
                rows[spell.id].append(_row_context(
                    row, name, 'armor', both, marks))
    for ident in _left_out(class_id, 'armor', idx):
        notes[ident].append(gettext(
            'This spell also gives armor in a way we do not compute; its text says how.'))
    return {ident: (rows[ident], notes[ident]) for ident in set(rows) | set(notes)}


def _cast_limits(casts):
    """The uses per turn, per target and the cooldown of a spell, in words."""
    turn, target, cooldown = casts or (0, 0, 0)
    words = []
    if turn:
        words.append(ngettext('%(count)s use per turn', '%(count)s uses per turn', turn)
                     % {'count': turn})
    if target:
        words.append(ngettext('%(count)s use per target', '%(count)s uses per target', target)
                     % {'count': target})
    if cooldown:
        words.append(ngettext('%(count)s turn of cooldown', '%(count)s turns of cooldown',
                              cooldown) % {'count': cooldown})
    return words


def _spell_context(spell, level, idx, found=((), ())):
    path, is_placeholder = data.spell_icon(spell)
    labels = idx.stat_labels
    return {
        'id': spell.id, 'name': spell.name, 'description': spell.description,
        'lines': spell.lines, 'critical_lines': spell.critical_lines,
        'icon_url': static(path), 'icon_is_placeholder': is_placeholder,
        'branch': spell.branch or '', 'passive': spell.passive, 'unlock': spell.unlock,
        'locked': spell.unlock is not None and spell.unlock > level,
        'costs': [{'value': value, 'label': labels.get(key, key.upper()), 'key': key}
                  for key, value in (('ap', spell.ap), ('mp', spell.mp), ('wp', spell.wp))
                  if value] + [
                      {'value': most if least == most else '%d-%d' % (least, most),
                       'label': wakfu_page_turn.resource_name(key, most), 'key': key}
                      for key, least, most in spell.resources],
        'low': spell.low, 'high': spell.high, 'limits': _cast_limits(spell.casts),
        'rows': list(found[0]), 'notes': list(found[1])}


def _sections(class_id, level, sheet, idx):
    """The spells of a class then those every class can take, one group per branch."""
    found = _rows_by_spell(class_id, level, sheet, idx)

    def group(key, name, spells):
        return {'key': key, 'name': str(name),
                'spells': [_spell_context(one, level, idx, found.get(one.id, ((), ())))
                           for one in spells]}

    own = [idx.spells[ident] for ident in idx.by_breed.get(class_id, ())]
    shared = [idx.spells[ident] for ident in idx.by_breed.get(data.EVERY_CLASS, ())]
    groups = [group(branch, ELEMENTS[branch],
                    [one for one in own if one.branch == branch]) for branch in data.BRANCHES]
    groups.append(group('class', _('Class spells'), [
        one for one in own if one.branch is None and not one.passive]))
    groups.append(group('passives', _('Passives'), [one for one in own if one.passive]))
    groups.append(group('every-class', _('Spells every class can take'), shared))
    return [one for one in groups if one['spells']]


def _text_language(language):
    return GAME_TEXT_LANGUAGE if language in ENGLISH_ONLY_LANGUAGES else ''


def _class_path(breed, name):
    return reverse('wakfu:class_spells', kwargs={
        'class_id': breed, 'slug': _slugify_name(name, '')})


def _class_context(breed, name):
    return {'id': breed, 'name': name, 'url': _class_path(breed, name),
            'icon_url': static(data.CLASS_ICON % breed)}


def _urls(path_in):
    """{language: absolute url}; path_in(language) runs under that language."""
    urls = {}
    for language in SUPPORTED_LANGUAGES:
        with translation.override(language):
            urls[language] = SITE_ORIGIN + path_in(language)
    return urls


def _read_level(request):
    level = safe_int(request.GET.get('level'), None)
    return data.TOP_LEVEL if level is None else max(1, min(level, data.TOP_LEVEL))


def spell_classes(request):
    language = get_supported_language()
    idx = data.index(language)
    alternates = _urls(lambda _language: reverse('wakfu:spell_classes'))
    canonical = alternates[_url_language(request)]
    return set_response(request, 'chardata/wakfu/spells_classes.html', {
        'classes': [_class_context(*one) for one in idx.classes],
        'game_text_lang': _text_language(language),
        'canonical_url': canonical,
        'alternate_urls': alternates,
        'hreflang_urls': alternates,
        'breadcrumb_jsonld': _breadcrumb_jsonld([
            ('Dofus Fashionista', SITE_ORIGIN + '/'),
            (gettext('Wakfu spells'), canonical)]),
    })


def class_spells(request, class_id, slug=None):
    language = get_supported_language()
    idx = data.index(language)
    class_id = int(class_id)
    name = dict(idx.classes).get(class_id)
    if name is None:
        raise Http404('no such class')
    alternates = _urls(lambda one: _class_path(
        class_id, wakfu_builds.class_names(one)[class_id]))
    moved = _moved(request, alternates)
    if moved:
        return moved
    url_language = _url_language(request)
    canonical = alternates[url_language]
    with translation.override(url_language):
        parent = SITE_ORIGIN + reverse('wakfu:spell_classes')
    level = _read_level(request)
    actives, passives = wakfu_deck.slots_open(level)
    return set_response(request, 'chardata/wakfu/spells_class.html', {
        'class_name': name,
        'this_class': _class_context(class_id, name),
        'classes': [_class_context(*one) for one in idx.classes],
        'level': level,
        'top_level': data.TOP_LEVEL,
        'sections': _sections(class_id, level, Sheet(), idx),
        'active_slots': actives,
        'passive_slots': passives,
        'game_text_lang': _text_language(language),
        'canonical_url': canonical,
        'alternate_urls': _language_links(request, alternates, level),
        'hreflang_urls': alternates,
        'breadcrumb_jsonld': _breadcrumb_jsonld([
            ('Dofus Fashionista', SITE_ORIGIN + '/'),
            (gettext('Wakfu spells'), parent),
            (name, canonical)]),
    })


def set_of(char, class_id):
    """The WakfuSolution the result page shows, None without a set of the build's class."""
    stored = wakfu_solution.read(char)
    if stored is None or stored.class_id != class_id:
        return None
    return wakfu_enchant.edited_solution(get_structure('wakfu'), char, stored)


def sheet_totals(worn, class_id):
    """{stat key: total} of a set, of a character with no equipment without one.

    The states count here and the passives do not: the page adds those of its deck.
    """
    if worn is None:
        return wakfu_value.bare_totals(
            wakfu_criteria.base_values(get_structure('wakfu'), class_id))
    totals = collections.Counter(worn.sheet_totals)
    totals.update(_state_lines(worn))
    return totals


def _lines_of_states(worn):
    """{state id: {stat key: value}} of a set; a short record holds no line."""
    return {row[0][1]: row[-1] if isinstance(row[-1], dict) else {}
            for row in worn.states if row[0][0] == 'state'}


def _state_lines(worn):
    """{stat key: value} the states of a set gave with the passives of the search."""
    found = collections.Counter()
    for lines in _lines_of_states(worn).values():
        found.update(lines)
    return found


def _fight_reports(passives, totals, level, class_id, worn):
    """The reports of the passives and, with a set, of its states beside them, read on totals,
    which hold what the states of the set gave."""
    choices = [(wakfu_sublimations.PASSIVE, ident) for ident in passives]
    block = wakfu_sublimations.load()
    if worn is None or block is None:
        return wakfu_sublimations.fight_lines(choices, totals, level, class_id)[1]
    choices += [(wakfu_sublimations.SUBLIMATION, row[0])
                for given in (worn.sublimations, worn.specials) for row in given.values()]
    choices += [(wakfu_sublimations.GEAR, ident) for ident in worn.item_per_slot.values()
                if ident in block.GEAR_STATES]
    reading = collections.Counter(totals)
    reading.subtract(_state_lines(worn))
    reading.update(worn.base)
    weapons = [get_structure('wakfu').get_item_by_id(ident)
               for position, ident in worn.item_per_slot.items()
               if position in wakfu_legality.WEAPON_POSITIONS]
    return wakfu_sublimations.fight_lines(
        choices, reading, level, class_id,
        weapon_types={item.type for item in weapons if item is not None})[1]


def _stat_name(key, idx):
    return str(STAT_NAMES[key]) if key in STAT_NAMES else idx.stat_labels.get(key, '')


def _stat_text(key, value, idx):
    number = '%+g' % round(value, 2)
    return '%s%s %s' % (number, '%' if key in PERCENT_STATS else '', _stat_name(key, idx))


def passive_effects(passives, totals, level, class_id, idx, worn=None):
    """({stat key: value} the passives add, [context of each passive]). With a set, the first
    holds too what its states give more, or less, than the totals hold of them."""
    reports = _fight_reports(passives, totals, level, class_id, worn)
    added = collections.Counter()
    for report in reports.values():
        added.update(report.lines)
    if worn is not None and wakfu_sublimations.load() is not None:
        added.subtract(_state_lines(worn))
    added = {key: value for key, value in added.items() if value}
    choices = [(wakfu_sublimations.PASSIVE, ident) for ident in passives]
    block = wakfu_sublimations.load()
    shown = []
    for key in choices:
        entry, report = block.PASSIVES[key[1]], reports[key]
        families = {family for family, _ident, _reason in entry['uncounted']}
        counts = entry['lines'] or entry['shares'] or entry['conversions']
        if not families and not counts:
            families = {'J'}
        context = _spell_context(idx.spells[key[1]], level, idx)
        context.update(
            counted=[_stat_text(stat, value, idx)
                     for stat, value in sorted(report.lines.items()) if value],
            condition_missed=bool(counts and not any(report.lines.values())),
            not_counted=[str(NOT_COUNTED[family]) for family in sorted(families)]
            or [gettext('part of its text')] * (wakfu_counted.counted(
                entry, idx.spells[key[1]].lines) == wakfu_counted.PART))
        shown.append(context)
    return added, shown


def state_changes(passives, totals, level, class_id, idx, worn):
    """[context of each state of a set whose lines the passives or the totals change]"""
    if worn is None or wakfu_sublimations.load() is None:
        return []
    held = _lines_of_states(worn)
    now = {key: report.lines for key, report in _fight_reports(
        passives, totals, level, class_id, worn).items() if not isinstance(key, tuple)}
    moved = {}
    for ident in sorted(set(held) | set(now)):
        change = collections.Counter(now.get(ident, {}))
        change.subtract(held.get(ident, {}))
        if any(change.values()):
            moved[ident] = change
    looks = data.state_looks(moved, idx.language)
    return [{'name': looks[ident][0], 'icon_url': static(looks[ident][1]),
             'icon_is_placeholder': looks[ident][2],
             'change': [_stat_text(stat, value, idx)
                        for stat, value in sorted(change.items()) if value],
             'condition_missed': not any(now.get(ident, {}).values())}
            for ident, change in moved.items()]


def _asked(query, totals, made_for, class_id, has_deck):
    """The reader's settings of the turn; what is not asked comes from made_for, the set of the
    build or its choices."""
    sheet, beside = collections.Counter(totals), beside_the_totals()
    for key in SHEET_KEYS:
        value = safe_int(query.get('s_' + key), None)
        if value is not None:
            low, high = (0, POINTS_LIMIT) if key in POINTS else (-SHEET_LIMIT, SHEET_LIMIT)
            sheet[key] = max(low, min(value, high)) - beside.get(key, 0)
    elements = [one for one in ELEMENTS if one in query.getlist('element')]
    reach = query.get('reach')
    goal = query.get('goal')
    if made_for is not None and 'goal' not in query:
        elements = [one for one in ELEMENTS if one in made_for.elements]
        reach = wakfu_page_turn.reach_of(made_for.preset, class_id)
        goal = GOAL_OF_PRESET.get(made_for.preset, DAMAGE)
    goal = goal if goal in GOALS else DAMAGE
    known = tuple(REACHES) + (
        (wakfu_page_turn.BOTH,) if goal == DAMAGE or 'goal' in query else ())
    orientation = query.get('side')
    return types.SimpleNamespace(
        totals=sheet, elements=elements, reach=reach if reach in known else None, goal=goal,
        target=wakfu_page_turn.target_of(made_for.preset) if made_for is not None else 'single',
        orientation=orientation if orientation in ORIENTATIONS else 'front',
        berserk=query.get('berserk') == '1',
        deck_only=has_deck and query.get('spells') != 'all',
        movement=made_for.movement if made_for is not None else None)


def _spell_names(idents, idx):
    return ', '.join(dict.fromkeys(idx.spells[one].name for one in idents if one in idx.spells))


def _conditional_groups(entries, idx):
    """[{condition, spells}] of the conditional rows a turn counted or left out."""
    groups = collections.OrderedDict()
    for ident, _position, keys, heading in entries:
        keys = [key for key in keys if key not in wakfu_turn.DEFAULT_CONDITIONS]
        text = ', '.join(dict.fromkeys(_condition_name(key, heading, idx) for key in keys))
        groups.setdefault(text or str(UNNAMED_CONDITION), []).append(ident)
    return [{'condition': text, 'spells': _spell_names(idents, idx)}
            for text, idents in groups.items()]


def _unmodelled_groups(turn, idx):
    groups = collections.OrderedDict()
    for idents, key, detail in turn.unmodelled:
        if key in (wakfu_turn.GAUGE, wakfu_turn.STATE):
            name = (detail if idx.language == wakfu_turn.TEXT_LANGUAGE
                    else idx.states.get(detail))
            text = name or gettext('a gauge or a state of the class')
        else:
            text = str(CONDITION_NAMES.get(key, UNREAD_FIGURE))
        groups.setdefault(text, []).extend(idents)
    return [{'condition': text, 'spells': _spell_names(idents, idx)}
            for text, idents in groups.items()]


def _turn_context(found, asked, level, idx, limits):
    if found is None:
        return None
    turn, worths = found.turn, found.worths
    casts = wakfu_page_turn.in_a_row(turn.casts)
    settings = turn.settings
    assumed = [key for key in settings['conditions'] if key not in wakfu_turn.DEFAULT_CONDITIONS]
    return {
        'value': wakfu_page_turn.whole(found),
        'targets': found.targets,
        'goal': asked.goal,
        'goal_name': str(GOALS[asked.goal]),
        'not_computed': asked.goal != DAMAGE and not casts and bool(turn.unmodelled),
        'casts': [dict(_spell_context(idx.spells[ident], level, idx), times=times,
                       each=_whole(worths[ident]), total=_whole(worths[ident] * times))
                  for ident, times in casts],
        'elements': [{'key': key, 'name': str(DAMAGE_NAMES[key]), 'value': _whole(value)}
                     for key, value in sorted(turn.elements.items(), key=lambda one: -one[1])
                     if asked.goal == DAMAGE and value],
        'ap': settings['ap'], 'mp': settings['mp'], 'wp': settings['wp'],
        'gauge': wakfu_page_turn.gauge(found),
        'casts_per_spell': None if limits else settings['casts_per_spell'],
        'assumed': [_condition_name(key, '', idx) for key in assumed],
        'counted': _conditional_groups(turn.counted, idx),
        'dropped': _conditional_groups(turn.dropped, idx),
        'unmodelled': _unmodelled_groups(turn, idx),
    }


def _slots(level, chosen, idx, levels):
    """One entry per slot of the game: open or not, the level it opens at, the spell in it."""
    filled = [ident for ident in chosen if ident in idx.spells]
    slots = []
    for need in levels:
        opened = need <= level
        ident = filled.pop(0) if opened and filled else None
        slots.append({'level': need, 'open': opened,
                      'spell': _spell_context(idx.spells[ident], level, idx) if ident else None})
    return slots


def _deck_context(deck, class_id, level, idx, errors):
    active_levels, passive_levels = wakfu_deck.slot_levels()
    choices = {False: [], True: []}
    for breed in (class_id, data.EVERY_CLASS):
        for ident in idx.by_breed.get(breed, ()):
            spell = idx.spells[ident]
            chosen = deck.passives if spell.passive else deck.actives
            choices[spell.passive].append(dict(
                _spell_context(spell, level, idx), chosen=ident in chosen))
    return {
        'errors': errors,
        'kinds': [
            {'field': 'active', 'name': gettext('Active spells'), 'choices': choices[False],
             'slots': _slots(level, deck.actives, idx, active_levels)},
            {'field': 'passive', 'name': gettext('Passives'), 'choices': choices[True],
             'slots': _slots(level, deck.passives, idx, passive_levels)}],
    }


def _without_a_deck(worn, class_id, level, unlocks):
    """The passives of the set, the deck of a build that saved none."""
    return wakfu_deck.playable(wakfu_deck.Deck((), worn.passives if worn else ()),
                               class_id, level, unlocks)


def _turn_of_the_set(worn, found, asked, usual):
    """The figure of the turn the page of the build shows, when this page shows another one while its
    reader changed no setting; None otherwise."""
    if worn is None or found is None or not wakfu_page_turn.shows_figure(worn.preset):
        return None
    if any(getattr(asked, name) != getattr(usual, name)
           for name in ('totals', 'elements', 'orientation', 'berserk')):
        return None
    own = wakfu_page_turn.turn_of_set(worn)
    if own is None or asked.goal != own.goal or asked.reach not in (usual.reach, own.reach):
        return None
    damage = wakfu_page_turn.whole(own)
    return damage if damage != wakfu_page_turn.whole(found) else None


def _posted_deck(request):
    def ids(name):
        read = (safe_int(one, None) for one in request.POST.getlist(name))
        return tuple(dict.fromkeys(one for one in read if one is not None))
    return wakfu_deck.Deck(ids('active'), ids('passive'))


def _build_page(request, char, owned):
    language = get_supported_language()
    idx = data.index(language)
    choices = wakfu_build_options.read(char)
    class_id = choices.class_id if choices is not None else None
    if class_id is None:
        class_id = data.class_of_name(char.char_class)
    worn = set_of(char, class_id)
    level = max(1, min((worn.level if worn is not None else char.level) or 1, data.TOP_LEVEL))
    context = {
        'build_name': display_name(char),
        'level': level,
        'class_name': dict(idx.classes).get(class_id),
        'game_text_lang': _text_language(language),
        'canonical_url': SITE_ORIGIN + request.path,
        'owned': owned,
        'solution_url': solution_url(char.pk) if owned else wakfu_builds.shared_page(char),
        'char_id': char.pk if owned else 0,
    }
    shown = char if owned else None
    if context['class_name'] is None:
        return set_response(request, 'chardata/wakfu/spells_build.html', context, shown)

    unlocks = data.active_unlocks(idx, class_id)
    before = stored = wakfu_deck.read(char)
    signer = signing.Signer(salt='wakfu.deck.%s' % char.pk)
    baseline = request.POST.get('deck_baseline')
    stale = False
    errors = []
    if request.method == 'POST':
        if not owned:
            raise PermissionDenied
        stored = _posted_deck(request)
        broken = wakfu_deck.violations(stored, class_id, level, unlocks)
        if not broken:
            try:
                original, visible = ((before, before) if baseline is None
                                     else signer.unsign_object(baseline))
                wakfu_deck.store(char, stored, wakfu_deck.Deck(*map(tuple, original)),
                                 wakfu_deck.Deck(*map(tuple, visible)))
                return HttpResponseRedirect(request.get_full_path() + '#deck')
            except (signing.BadSignature, wakfu_deck.StaleDeck):
                stale = True
                errors = [gettext('This build has a new result. Reload the page.')]
        else:
            errors = list(dict.fromkeys(str(REFUSALS[rule]) for rule, _text in broken))
    saved = wakfu_deck.playable(stored, class_id, level, unlocks)
    no_deck = stored == wakfu_deck.Deck()
    deck = _without_a_deck(worn, class_id, level, unlocks) if no_deck else saved

    if owned:
        context['deck_baseline'] = (baseline if baseline is not None else
                                    signer.sign_object([before, before if errors else deck]))

    totals, made_for = sheet_totals(worn, class_id), worn or choices
    asked = _asked(request.GET, totals, made_for, class_id, bool(deck.actives))
    usual = _asked(QueryDict(), totals, made_for, class_id, bool(deck.actives))
    added, passives = passive_effects(
        deck.passives, asked.totals, level, class_id, idx, worn)
    if worn is not None and asked.totals == totals and set(deck.passives) == set(worn.passives):
        in_fight, states = collections.Counter(worn.totals), []
    else:
        states = state_changes(deck.passives, asked.totals, level, class_id, idx, worn)
        in_fight = collections.Counter(asked.totals)
        in_fight.update(added)
    limits = data.cast_limits(idx)
    if 'goal' not in request.GET and asked.goal != DAMAGE:
        asked = with_an_answer(asked, in_fight, class_id, level, deck, limits)
    found = best_turn(asked, in_fight, class_id, level, deck, limits)
    set_turn = _turn_of_the_set(worn, found, asked, usual)
    reach, reaches = asked.reach, list(REACHES.items())
    if wakfu_page_turn.BOTH in (reach, usual.reach):
        both = gettext('Both ranges')
        if reach == wakfu_page_turn.BOTH:
            reach = found.reach if found else None
            both += ' (%s)' % REACHES[reach] if reach else ''
        reaches.append((wakfu_page_turn.BOTH, both))
    sheet = Sheet(in_fight, reach, asked.orientation, asked.berserk,
                  data.figures(class_id, level).aura)
    context.update({
        'this_class': _class_context(class_id, context['class_name']),
        'sections': _sections(class_id, level, sheet, idx),
        'turn': _turn_context(found, asked, level, idx, limits),
        'passives': passives,
        'states': states,
        'set_passives': [one['name'] for one in passives] if no_deck else [],
        'set_turn': set_turn,
        'saved_deck': not no_deck and not errors,
        'deck': _deck_context(stored if errors else deck, class_id, level, idx, errors),
        'deck_changed': not errors and saved != stored,
        'has_deck': bool(deck.actives),
        'deck_only': asked.deck_only,
        'from_equipment': worn is not None,
        'sheet_changed': asked.totals != totals,
        'sheet': [{'key': 's_' + key, 'name': _stat_name(key, idx),
                   'value': asked.totals[key] + beside_the_totals().get(key, 0),
                   'percent': key in PERCENT_STATS,
                   'top': POINTS_LIMIT if key in POINTS else None} for key in SHEET_KEYS],
        'goals': [{'key': key, 'name': name, 'on': key == asked.goal}
                  for key, name in GOALS.items()],
        'elements': [{'key': key, 'name': name, 'on': key in asked.elements}
                     for key, name in ELEMENTS.items()],
        'reaches': [{'key': key, 'name': name, 'on': key == asked.reach}
                    for key, name in reaches],
        'sides': [{'key': key, 'name': name, 'on': key == asked.orientation}
                  for key, name in ORIENTATIONS.items()],
        'berserk': asked.berserk,
    })
    response = set_response(request, 'chardata/wakfu/spells_build.html', context, shown)
    if stale:
        response.status_code = 409
    return response


def spells(request, char_id):
    return _build_page(request, get_char_or_raise(request, char_id), True)


def spells_linked(request, char_name, encoded_char_id):
    char = get_char_encoded_or_raise(encoded_char_id)
    if char.game_version != getattr(request, 'game_version', None):
        raise Http404
    return _build_page(request, char, False)
