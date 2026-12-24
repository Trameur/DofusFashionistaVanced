# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The pages that create a Wakfu build and change its settings."""

import contextlib
import dataclasses
import functools
import pickle

from django.http import HttpResponseRedirect, JsonResponse
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext, gettext_lazy, pgettext, pgettext_lazy
from django.views.decorators.http import require_POST, require_safe

from chardata import wakfu_build_options as options
from chardata import wakfu_encyclopedia_data
from chardata.anon_projects import get_anon_char_id, remember_anon_char
from chardata.create_project_view import (guest_create_refused, has_too_many_projects,
                                          is_anon_cant_create, note_guest_create,
                                          wants_to_publish)
from chardata.fashion_action import GUARD_BUDGET_SECONDS
from chardata.guest_replace import guest_replace_asked
from chardata.image_store import list_static_dir
from chardata.models import Char
from chardata.search_effort import effort_context
from chardata.util import (get_char_or_raise, json_for_script, remove_cache_for_char, safe_int,
                           set_response)
from chardata.wakfu_builds import renamed
from chardata.wakfu_encyclopedia_view import ENGLISH_ONLY_LANGUAGES, GAME_TEXT_LANGUAGE
from chardata.wakfu_game_text import TextSource
from fashionistapulp import wakfu_aptitudes, wakfu_companions
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.wakfu_model import SOLVE
from fashionistapulp.wakfu_slots import RARITIES
from static_s3.templatetags.static_s3 import static

GAME = 'wakfu'
BY_HAND = 'hand'
MOVEMENTS = (0, 25, 50, 75, 100)
FOUND_ITEMS = 12

ELEMENTS = (('fire', gettext_lazy('Fire')), ('water', gettext_lazy('Water')),
            ('earth', gettext_lazy('Earth')), ('air', gettext_lazy('Air')))
# Ankama's element ids, which name the icons
ELEMENT_IDS = {'fire': 1, 'water': 2, 'earth': 3, 'air': 4}
ROLES = (('damage', pgettext_lazy('wakfu', 'Damage')), ('tank', gettext_lazy('Tank')),
         ('heal', gettext_lazy('Healing')), ('support', gettext_lazy('Support')),
         ('placement', gettext_lazy('Positioning')), ('hindrance', gettext_lazy('Hindrance')),
         ('mule', gettext_lazy('Mule (Prospecting and Wisdom)')))
REACHES = (('melee', pgettext_lazy('wakfu', 'Melee')), ('distance', gettext_lazy('Distance')),
           ('mixed', gettext_lazy('Both ranges')))
TARGETS = (('single', gettext_lazy('Single target')), ('area', gettext_lazy('Area')))
CONTENTS = (('pvm', gettext_lazy('Monsters')), ('pvp', gettext_lazy('Players')))

MESSAGES = {
    options.CLASS: gettext_lazy('Pick a class.'),
    options.LEVEL: gettext_lazy('The level is a whole number from 1 to %(top)d.'),
    options.ROLE: gettext_lazy('Pick a role.'),
    options.REACH: gettext_lazy('Pick the range you hit from: melee, distance or both.'),
    options.ELEMENTS: gettext_lazy(
        'Pick at least one element. Only a mule goes without.'),
    options.ROLE_UNREADABLE: gettext_lazy(
        'At this level we find no spell of this class for this role. Pick another role.'),
    options.APTITUDES: gettext_lazy(
        'Your characteristic points go over what this level gives.'),
    options.COMPANION: gettext_lazy('This level is out of reach for a pet or a mount.'),
    options.RUNES: gettext_lazy('This rune level does not exist.'),
    options.STATE: gettext_lazy(
        'One of your character conditions is out of range. Citizen points need a nation.'),
    options.MINIMUMS: gettext_lazy('A minimum is a whole number from 0 to %(ceiling)d.'),
    options.RARITY: gettext_lazy('Keep at least one rarity.'),
    options.LOCKED: gettext_lazy(
        'A locked item is above the level of your character. Unlock it or raise the level.'),
    options.LOWEST_LEVEL: gettext_lazy(
        'The lowest item level is above the level of your character. Lower it or raise the level.'),
}


def _message(code, structure):
    return MESSAGES[code] % {'top': options.top_level(structure),
                             'ceiling': options.MINIMUM_CEILING}


def _refusal(code, structure, form):
    message = _message(code, structure)
    if code == options.LOCKED:
        too_high = ['%s (%s %d)' % (one['name'], gettext('Level'), one['level'])
                    for one in form['locked'] if one['level'] > (form['level'] or 0)]
        return '%s %s' % (message, ', '.join(too_high)) if too_high else message
    if code != options.ROLE_UNREADABLE:
        return message
    breed = next(one['id'] for one in form['classes'] if one['checked'])
    refused = options.refused_roles(breed, form['level'])
    return '%s %s %s' % (message, gettext('Roles that work:'), ', '.join(
        str(label) for role, label in ROLES if role not in refused))


def _whole(post, name):
    """(value, readable): None for an empty field, readable False for one that is no number."""
    raw = (post.get(name) or '').strip()
    if not raw:
        return None, True
    value = safe_int(raw, None)
    return value, value is not None


def _ids(post, name, known):
    found = []
    for raw in post.getlist(name):
        ident = safe_int(raw, None)
        if ident in known and ident not in found:
            found.append(ident)
    return found


def _posted(request, structure, base, old_level=None):
    """(level, WakfuChoices, set of refusal codes) of the form; base keeps what the form does
    not show. old_level: the level of the stored build base comes from."""
    post = request.POST
    refused = set()

    def number(name, code):
        value, readable = _whole(post, name)
        if not readable:
            refused.add(code)
        return value

    preset = None
    try:
        preset = options.preset_of(post.get('role'), post.get('reach'),
                                   post.get('target') or 'single')
    except options.WakfuChoiceError as error:
        refused.add(error.code)

    items = {item.id for item in structure.get_items_list()}
    forbidden = _ids(post, 'forbidden', items)
    positions = dict(base.locked)
    minimums = {key: number('min_' + key, options.MINIMUMS) for key in options.MINIMUM_STATS}
    aptitudes = post.get('aptitudes')
    if aptitudes == BY_HAND:
        spent = {ident: number('apt_%d' % ident, options.APTITUDES)
                 for ident in structure.aptitude_abilities}
        aptitudes = {ident: points for ident, points in spent.items() if points}
    elif aptitudes not in (SOLVE, options.APTITUDES_OFF):
        aptitudes = base.aptitudes

    state = {name: number(name, options.STATE)
             for name in ('wakfu_gauge', 'stasis_gauge', 'nation', 'company_rank')}
    state = {name: value for name, value in state.items() if value}
    citizenship = number('citizenship', options.STATE)
    if citizenship:
        state['citizenship'] = {state.get('nation', 0): citizenship}

    movement = safe_int(post.get('movement'), 0)
    level = number('level', options.LEVEL)
    choices = dataclasses.replace(
        base,
        class_id=number('class', options.CLASS),
        preset=preset,
        elements=tuple(key for key, _label in ELEMENTS if key in post.getlist('element')),
        content=post.get('content') if post.get('content') in dict(CONTENTS) else 'pvm',
        movement=movement / 100 if movement in MOVEMENTS and movement else None,
        battleground=bool(post.get('battleground')),
        budget=(post.get('budget') if post.get('budget') in options.BUDGETS
                else options.MAXIMUM),
        rarities_out=tuple(sorted(set(RARITIES) - set(_ids(post, 'rarity', set(RARITIES))))),
        min_item_level=min(options.top_level(structure),
                           max(0, safe_int(post.get('min_item_level'), 0))),
        minimums={key: value for key, value in minimums.items() if value is not None},
        proposed=tuple(key for key in base.proposed
                       if minimums.get(key) == base.minimums.get(key)),
        locked=tuple((ident, positions.get(ident)) for ident in _ids(post, 'locked', items)
                     if ident not in forbidden),
        forbidden=tuple(sorted(forbidden)),
        aptitudes=aptitudes,
        pet_level=number('pet_level', options.COMPANION),
        mount_level=number('mount_level', options.COMPANION),
        runes=options.ON if post.get('runes') else options.OFF,
        rune_tier=number('rune_tier', options.RUNES) or None,
        sublimations=options.ON if post.get('sublimations') else options.OFF,
        passives=SOLVE if post.get('passives') else options.OFF,
        state=state)
    refused |= {problem.code for problem in options.problems(structure, level, choices)}
    if options.LEVEL not in refused and choices.min_item_level > level:
        refused.add(options.LOWEST_LEVEL)
    if options.REACH in refused:
        refused.discard(options.ROLE)
    if old_level is not None and options.LEVEL not in refused:
        choices = options.at_level(level, choices, old_level, base,
                                   safe_int(post.get('minimums_level'), None))
    return level, choices, refused


def _pictures(folder):
    """{file name: url} of a folder of game pictures, empty where they are not built."""
    return {name: static('%s/%s' % (folder, name)) for name in list_static_dir(folder)}


def class_tiles(structure, texts, chosen=None):
    pictures = _pictures('chardata/classes/wakfu/portrait80')
    tiles = []
    for breed in sorted(structure.get_breed_names()):
        name = texts.breed_name(breed)
        tiles.append({'id': breed, 'name': name, 'initials': name[:2],
                      'checked': breed == chosen,
                      'picture': pictures.get('%d0.webp' % breed)})
    return tiles


def _pills(pairs, chosen):
    chosen = chosen if isinstance(chosen, (tuple, set)) else (chosen,)
    return [{'key': key, 'label': label, 'checked': key in chosen} for key, label in pairs]


def element_pills(chosen=()):
    pictures = _pictures('chardata/elements/wakfu')
    return [dict(one, picture=pictures.get('%d.webp' % ELEMENT_IDS[one['key']]))
            for one in _pills(ELEMENTS, tuple(chosen))]


def _budget_rows(structure, chosen):
    def tier(budget):
        return options.budget_rune_tier(structure, budget) or options.top_rune_tier(structure)
    rows = (
        (options.ACCESSIBLE, gettext('Accessible'),
         gettext('No relic, no epic, runes up to level %(tier)d.')),
        (options.REALISTIC, gettext('Realistic'),
         gettext('Relic and epic allowed, runes up to level %(tier)d.')),
        (options.MAXIMUM, pgettext('wakfu', 'Maximum'),
         gettext('Relic and epic allowed, runes up to level %(tier)d, the highest.')))
    return [{'key': key, 'label': label, 'text': text % {'tier': tier(key)},
             'checked': key == chosen} for key, label, text in rows]


def _aptitude_groups(structure, level, language, chosen):
    spent = chosen if isinstance(chosen, dict) else {}
    budgets = wakfu_aptitudes.budgets(structure, level)
    caps = wakfu_aptitudes.caps(structure, options.top_level(structure))
    groups = []
    for category in sorted(structure.aptitude_categories):
        abilities = sorted(ident for ident, (of_category, _cap)
                           in structure.aptitude_abilities.items() if of_category == category)
        groups.append({
            'id': category,
            'name': structure.aptitude_category_names[(category, language)],
            'budget': budgets[category],
            'spent': sum(spent.get(ident, 0) for ident in abilities),
            'unlocks': json_for_script(sorted(structure.aptitude_categories[category])),
            'abilities': [{'id': ident, 'cap': caps[ident], 'points': spent.get(ident),
                           'name': structure.aptitude_ability_names[(ident, language)]}
                          for ident in abilities]})
    return groups


def _items(ids, by_id, rarity_names):
    return [{'id': ident, 'name': by_id[ident].name, 'level': by_id[ident].level,
             'rarity': rarity_names.get(by_id[ident].rarity, '')}
            for ident in ids if ident in by_id]


@functools.lru_cache(maxsize=16)
def _stat_names(_stamp, language):
    with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
        return wakfu_encyclopedia_data.stat_labels(conn, language)


def _form(structure, name, char_name, level, choices):
    language = get_supported_language()
    index = wakfu_encyclopedia_data.index(language)
    rarity_names = dict(index.rarities)
    by_id = {item.id: item for item in index.items}
    pictures = _pictures('chardata/rarity/wakfu')
    with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
        texts = TextSource(conn, language)
        classes = class_tiles(structure, texts, choices.class_id)
        rarities = [{'key': number, 'label': texts.rarity_name(number),
                     'checked': number not in choices.rarities_out,
                     'picture': pictures.get('%d.webp' % number)}
                    for number in sorted(RARITIES)]
    stat_names = _stat_names(wakfu_encyclopedia_data._stamp(), language)
    top = options.top_level(structure)
    shown_level = level if level and 1 <= level <= top else top
    damage = choices.role == 'damage'
    return {
        'name': name, 'char_name': char_name, 'level': level, 'top_level': top,
        'classes': classes,
        'elements': element_pills(choices.elements),
        'roles': _pills(ROLES, choices.role or 'damage'),
        'reaches': _pills(REACHES, choices.reach if damage else None),
        'targets': _pills(TARGETS, choices.target if damage else 'single'),
        'contents': _pills(CONTENTS, choices.content),
        'movements': [{'key': share, 'checked': share == round(100 * (choices.movement or 0))}
                      for share in MOVEMENTS],
        'battleground': choices.battleground,
        'budgets': _budget_rows(structure, choices.budget),
        'rarities': rarities,
        'min_item_level': choices.min_item_level or None,
        'minimums': [{'key': key, 'label': stat_names.get(key, key),
                      'value': choices.minimums.get(key)} for key in options.MINIMUM_STATS],
        'locked': _items([one[0] for one in choices.locked], by_id, rarity_names),
        'forbidden': _items(choices.forbidden, by_id, rarity_names),
        'point_modes': _pills(
            ((SOLVE, gettext('Chosen for you')), (BY_HAND, gettext('By hand')),
             (options.APTITUDES_OFF, gettext('Left out'))),
            BY_HAND if isinstance(choices.aptitudes, dict) else choices.aptitudes),
        'aptitudes': _aptitude_groups(structure, shown_level, language, choices.aptitudes),
        'pet_top': wakfu_companions.highest_cap(structure, 'PET'),
        'mount_top': wakfu_companions.highest_cap(structure, 'MOUNT'),
        'pet_level': choices.pet_level, 'mount_level': choices.mount_level,
        'runes': choices.runes == options.ON,
        'rune_tiers': [{'key': tier, 'checked': tier == choices.rune_tier}
                       for tier in range(1, options.top_rune_tier(structure) + 1)],
        'sublimations': choices.sublimations == options.ON,
        'passives': choices.passives == SOLVE,
        'wakfu_gauge': choices.state.get('wakfu_gauge', 0),
        'stasis_gauge': choices.state.get('stasis_gauge', 0),
        'company_rank': choices.state.get('company_rank', 0),
        'citizenship': next(iter(choices.state.get('citizenship', {}).values()), 0),
        'nations': [{'key': ident, 'label': structure.get_nation_names()[(ident, language)],
                     'checked': ident == choices.state.get('nation', 0)}
                    for ident in structure.get_nation_ids()],
    }


def _page(request, template, form, refused, structure, **more):
    refusals = {code: _refusal(code, structure, form) for code in options.CODES if code in refused}
    params = {'form': form, 'refusals': refusals, 'refusal_list': list(refusals.values()),
              'game_text_lang': (GAME_TEXT_LANGUAGE
                                 if get_supported_language() in ENGLISH_ONLY_LANGUAGES else ''),
              'effort': effort_context(GUARD_BUDGET_SECONDS)}
    params.update(more)
    response = set_response(request, template, params)
    if refused:
        response.status_code = 400
    return response


def solution_url(char_id):
    """The result page of a build, None while no such route is served."""
    try:
        return reverse('wakfu:solution', args=(char_id,))
    except NoReverseMatch:
        return None


def _setup_url(char_id):
    return reverse('wakfu:project_setup', args=(char_id,))


def _creation_page(request, structure, form, refused=(), too_many_creations=False):
    held = get_anon_char_id(request, GAME) if is_anon_cant_create(request) else None
    form['starting_minimums'] = json_for_script(options.STARTING_MINIMUMS)
    return _page(request, 'chardata/wakfu/create.html', form, refused, structure,
                 held_url=_setup_url(held) if held else None,
                 too_many_builds=has_too_many_projects(request),
                 too_many_creations=too_many_creations, publish_default=wants_to_publish(request))


@require_safe
def setup(request):
    """?class, ?level and ?element, sent by the home page, are ticked in the form."""
    structure = get_structure(GAME)
    top = options.top_level(structure)
    breed = safe_int(request.GET.get('class'), None)
    asked = request.GET.getlist('element')
    level = safe_int(request.GET.get('level'), None)
    level = level if level and 1 <= level <= top else top
    return _creation_page(request, structure, _form(
        structure, '', '', level,
        options.WakfuChoices(
            class_id=breed if breed in structure.get_breed_names() else None,
            elements=tuple(key for key, _label in ELEMENTS if key in asked),
            minimums=options.starting_minimums(level))))


def _class_name(breed):
    with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
        return TextSource(conn, 'en').breed_name(breed)


def _class_id(structure, char):
    return next((breed for breed in structure.get_breed_names()
                 if _class_name(breed) == char.char_class), None)


def _text(request, field):
    return (request.POST.get(field) or '').strip()[:Char._meta.get_field('name').max_length]


def _write(char, name, char_name, level, choices):
    char.char_class = _class_name(choices.class_id)
    char.level = level
    char.name = renamed(name, char.char_class, level)
    char.char_name = char_name
    options.store(char, choices)


@require_POST
def create_project(request):
    if has_too_many_projects(request):
        return HttpResponseRedirect(reverse('wakfu:setup'))
    structure = get_structure(GAME)
    level, choices, refused = _posted(request, structure, options.WakfuChoices())
    choices = options.with_proposed(level, choices)
    name, char_name = _text(request, 'project'), _text(request, 'charname')
    too_many_creations = guest_create_refused(request) is not None
    if refused or too_many_creations:
        response = _creation_page(
            request, structure, _form(structure, name, char_name, level, choices), refused,
            too_many_creations)
        if too_many_creations:
            response.status_code = 429
        return response
    asked = guest_replace_asked(request, GAME)
    if asked is not None:
        return asked

    char = new_build(request, name, char_name, level, choices)
    return HttpResponseRedirect(solution_url(char.pk) or _setup_url(char.pk) + '?created=1')


def new_build(request, name, char_name, level, choices, private=False):
    """The stored Char of choices already checked; the caller refuses the creations over a limit."""
    char = Char(game_version=GAME, link_shared=False,
                auto_publish=not private and wants_to_publish(request))
    if not request.user.is_anonymous:
        char.owner = request.user
    char.minimum_stats = pickle.dumps({})
    char.stats_weight = pickle.dumps({})
    char.options = pickle.dumps({})
    _write(char, name, char_name, level, choices)
    if request.user.is_anonymous:
        remember_anon_char(request, char)
        note_guest_create(request)
    return char


def _minimums_text(choices, written):
    """The minimums the site wrote, or the ones the player did, as 'AP 10, MP 4'."""
    names = _stat_names(wakfu_encyclopedia_data._stamp(), get_supported_language())
    return ', '.join('%s %d' % (names.get(key, key), choices.minimums[key])
                     for key in options.MINIMUM_STATS
                     if key in choices.minimums and (key in choices.proposed) == written)


def _settings_page(request, structure, char, form, refused=()):
    held = _held_choices(structure, char)
    form['followed_minimums'] = ' '.join(options.followed_minimums(char.level, held))
    form['minimums_level'] = form['level'] if options.LEVEL not in refused else safe_int(
        request.POST.get('minimums_level'), char.level)
    if form['followed_minimums']:
        form['starting_minimums'] = json_for_script(options.STARTING_MINIMUMS)
    return _page(request, 'chardata/wakfu/setup.html', form, refused, structure,
                 char=char, char_id=char.pk,
                 build=char, solution_url=solution_url(char.pk),
                 created='created' in request.GET, saved='saved' in request.GET,
                 stored_level=char.level, minimums_moved='minimums' in request.GET,
                 written_minimums=_minimums_text(held, True),
                 typed_minimums=_minimums_text(held, False))


def _held_choices(structure, char):
    return (options.read(char)
            or options.WakfuChoices(class_id=_class_id(structure, char)))


@require_safe
def project_setup(request, char_id):
    char = get_char_or_raise(request, char_id)
    structure = get_structure(GAME)
    return _settings_page(request, structure, char, _form(
        structure, renamed(char.name, char.char_class, char.level), char.char_name, char.level,
        _held_choices(structure, char)))


@require_POST
def save_project(request, char_id):
    char = get_char_or_raise(request, char_id)
    structure = get_structure(GAME)
    held = _held_choices(structure, char)
    level, choices, refused = _posted(request, structure, held, char.level)
    name, char_name = _text(request, 'project'), _text(request, 'charname')
    if refused:
        return _settings_page(request, structure, char,
                              _form(structure, name, char_name, level, choices), refused)
    page = options.starting_minimums(level, choices.preset)
    moved = level != char.level and any(
        held.minimums.get(key) != choices.minimums.get(key) == page.get(key)
        for key in options.followed_minimums(char.level, held))
    _write(char, name, char_name, level, choices)
    remove_cache_for_char(char.pk)
    if request.POST.get('see') and solution_url(char.pk):
        return HttpResponseRedirect(solution_url(char.pk))
    return HttpResponseRedirect(_setup_url(char.pk) + '?saved=1' + ('&minimums=1' if moved else ''))


@require_safe
def setup_items(request):
    """The equipment a text finds, for the lock and forbid lists."""
    text = (request.GET.get('q') or '').strip()
    if len(text) < 2:
        return JsonResponse({'items': []})
    index = wakfu_encyclopedia_data.index(get_supported_language())
    names = dict(index.rarities)
    found = wakfu_encyclopedia_data.filter_items(index, {
        'q': text, 'max_level': safe_int(request.GET.get('level'), None),
        'orders': [('level', 'desc')]})
    return JsonResponse({'items': [
        {'id': item.id, 'name': item.name, 'level': item.level,
         'rarity': names.get(item.rarity, '')} for item in found[:FOUND_ITEMS]]})
