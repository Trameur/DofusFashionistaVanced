# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build of ours as a WakForge build code and as a deck code of the game."""

import collections

from django.utils.translation import gettext

from chardata import wakfu_build_file, wakfu_forge_code
from chardata.wakfu_outside_build import GAME
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language

ACTIVES, PASSIVES = wakfu_forge_code.ACTIVES, wakfu_forge_code.PASSIVES
# The deck of a Bellaphone starts with the stone it plays, which no build of ours holds
STONE_CLASS = 20

# code: '' where there is none, notes then says why; else what the code does not hold
Code = collections.namedtuple('Code', 'code notes')


def _elements(lines):
    return tuple(key.split('_')[1] for key in lines[0]) if lines else ()


def _forge(structure, payload, actives, passives):
    held = payload.get('set', {})
    choices = payload['choices']
    breed = held.get('class_id') or choices['class_id']
    if breed not in wakfu_forge_code.BREEDS:
        return Code('', [gettext('WakForge does not have this class.')])
    enchanted = dict(held, **payload.get('enchantment', {}))
    slots = {}
    for position, ident in held.get('worn', {}).items():
        slots[position] = wakfu_forge_code.Slot(
            ident, _elements(held['spread'].get(position)),
            tuple((colour, rune, tier)
                  for colour, rune, tier in enchanted['runes'].get(position, ())
                  if rune is not None),
            enchanted['sublimations'].get(position))
    special = {structure.get_item_by_id(held['worn'][position]).rarity: ident
               for position, ident in enchanted.get('specials', {}).items()}
    points = enchanted.get('aptitudes') or {}
    if not held and isinstance(choices['aptitudes'], dict):
        points = choices['aptitudes']
    code = wakfu_forge_code.write(wakfu_forge_code.Sheet(
        breed, held.get('level') or payload['level'], points, slots, actives, passives,
        special.get(wakfu_forge_code.EPIC), special.get(wakfu_forge_code.RELIC)))
    notes = [gettext('The name of the build and the role you play.')]
    if held.get('levels'):
        notes.append(gettext('The level of the pet and of the mount.'))
    for ident, spent in sorted(points.items()):
        if spent and ident not in wakfu_forge_code.APTITUDES:
            names = structure.aptitude_ability_names
            notes.append('%s: %d' % (names.get((ident, get_supported_language()))
                                     or names.get((ident, 'en'), ident), spent))
    if any(len(lines) > 1 and _elements(lines[1:]) != _elements(lines)
           for lines in held.get('spread', {}).values()):
        notes.append(gettext('The elements of a second line spread over several elements.'))
    return Code(code, notes)


def _deck(breed, actives, passives):
    if not actives and not passives:
        return Code('', [gettext('This build has no spell deck yet: choose one on its spells '
                                 'page.')])
    if breed == STONE_CLASS:
        return Code('', [gettext('The deck code of this class also names its stone, which we '
                                 'do not hold.')])
    return Code('-'.join(str(one) for held, most in ((actives, ACTIVES), (passives, PASSIVES))
                         for one in (*held, *(0,) * most)[:most]), [])


def codes(char):
    """(WakForge Code, deck Code) of a build, None without the choices a build starts from."""
    payload = wakfu_build_file.export_build(char)
    if payload is None:
        return None
    deck = payload.get('deck') or {'passives': payload.get('set', {}).get('passives', ())}
    actives = tuple(deck.get('actives', ()))
    passives = tuple(deck.get('passives', ()))
    return (_forge(get_structure(GAME), payload, actives, passives),
            _deck(payload['choices']['class_id'], actives, passives))
