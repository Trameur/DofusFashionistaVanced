# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The lines a copied build carries beside its pieces and rolls: sex, TemporiX, weapon element, runes, placed exos."""

import re
from functools import lru_cache

from django.utils.translation import gettext as _
from django.utils.translation import override, pgettext

from chardata.forgemagie_transcendance import rune_name
from chardata.inventory_view import _ocr_normalize
from chardata.translation_util import LOCALIZED_ELEMENTS
from chardata.weapon_forge_text import KIND_LABELS, conversion_line
from fashionistapulp import dracorune_terms, dracorunes, weapon_forge
from fashionistapulp.dofus_constants import NEUTRAL
from fashionistapulp.model import readable_runes, readable_transcendence_runes
from fashionistapulp.structure import get_structure
from fashionistapulp.temporix import version_has_temporix

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
TEMPORIX_LINE = 'TemporiX'
ON_A_PIECE = ('dracorune', 'transcendence', 'exo')
_EXO_LINE = re.compile(r'exo\s*:\s*(\S.*)$', re.I)


def sex_line(char):
    """"Sex: Female", None for a male build, which a pasted text is by default."""
    return '%s: %s' % (_('Sex'), _('Female')) if char.gender == 1 else None


def temporix_line(char):
    from chardata.options import get_options
    return (TEMPORIX_LINE if version_has_temporix(char.game_version)
            and get_options(char).get('temporix') else None)


def weapon_lines(char):
    """One line per neutral weapon line whose element the build keeps by choice."""
    found = []
    for kind, choice in weapon_forge.read_choice(char.weapon_forge).items():
        found.append(_neutral_line(kind) if choice is None
                     else conversion_line(char.game_version, kind, *choice))
    return found


def piece_lines(result_item, exos_are_placed):
    """The rune and the placed exo of a worn piece, a line each."""
    from chardata.solution_result import dracorune_label, transcendence_label
    found = [transcendence_label(result_item), dracorune_label(result_item)]
    exo = getattr(result_item, 'assumed_exo', None) if exos_are_placed else None
    if exo:
        found.append('%s: %s 1' % (pgettext('exo mark on an item', 'Exo'),
                                   _({'ap': 'AP', 'mp': 'MP', 'range': 'Range'}[exo])))
    return [line for line in found if line]


def _neutral_line(kind):
    return '%s: %s' % (KIND_LABELS[kind], LOCALIZED_ELEMENTS[NEUTRAL])


def _line_key(line):
    return _ocr_normalize(line).replace(' :', ':')


def _words(line):
    return tuple(sorted(_ocr_normalize(line).replace(',', ' ').split()))


@lru_cache(maxsize=None)
def _lines_of(version):
    """{normalised line: (what, value)} of the lines a version can write, in the five languages."""
    found = {}

    def add(line, what, value):
        found.setdefault(_line_key(line), (what, value))

    if version_has_temporix(version):
        add(TEMPORIX_LINE, 'temporix', True)
    structure = get_structure(version)
    for language in LANGUAGES:
        with override(language):
            add('%s: %s' % (_('Sex'), _('Female')), 'gender', 1)
            add('%s: %s' % (_('Sex'), _('Male')), 'gender', 0)
            for kind in weapon_forge.kinds(version):
                add(_neutral_line(kind), 'weapon_forge', (kind, None))
                for element, tier in weapon_forge.offer(version, kind):
                    add(conversion_line(version, kind, element, tier, language),
                        'weapon_forge', (kind, (element, tier)))
            for rune in readable_transcendence_runes(version):
                stat = structure.get_stat_by_key(rune['stat_key'])
                if stat is not None:
                    add('%s: +%d %s' % (rune_name(rune, language), rune['bonus'], _(stat.name)),
                        'transcendence', rune['id'])
    return found


@lru_cache(maxsize=None)
def _dracorune_names(version):
    return frozenset(_ocr_normalize(name) for rune in (readable_runes(version) or {}).get('runes', ())
                     for name in rune['names'].values())


@lru_cache(maxsize=256)
def _variants_of(version, item_id):
    """({words of a variant's line: its key}, {rune name: [keys]}) of a piece, in the five languages."""
    from chardata.solution_result import dracorune_change_label
    runes = readable_runes(version)
    structure = get_structure(version)
    item = structure.get_item_by_id(item_id)
    by_line, by_name = {}, {}
    if not dracorune_terms.is_eligible(item, structure, runes):
        return by_line, by_name
    base = {}
    for stat_id, value in item.stats:
        key = structure.get_stat_by_id(stat_id).key
        base[key] = base.get(key, 0) + value
    for variant in dracorune_terms.item_variants(item, runes, structure):
        moved = dict(base)
        for stat_id, change in variant.delta:
            key = structure.get_stat_by_id(stat_id).key
            moved[key] = moved.get(key, 0) + change
        rune = dracorunes.rune_of(variant.key, runes)
        for language in LANGUAGES:
            with override(language):
                name = dracorunes.rune_name(rune, language)
                by_line.setdefault(_words(dracorune_change_label(name, base, moved)), variant.key)
            by_name.setdefault(_ocr_normalize(name or ''), set()).add(variant.key)
    return by_line, by_name


def _dracorune(line, item, version):
    """The variant of the piece whose rune and moved lines the text names, else None."""
    by_line, by_name = _variants_of(version, item.id)
    key = by_line.get(_words(line))
    of_the_rune = by_name.get(_ocr_normalize(line.partition(':')[0]), ())
    if key is None and len(of_the_rune) == 1:
        key, = of_the_rune
    return key


def read(line, version, item, under_our_header):
    """(what, value) of such a line, value None when its piece cannot be told, or None for any other line."""
    name = _ocr_normalize(line.partition(':')[0])
    if name in _dracorune_names(version) and ':' in line:
        return 'dracorune', _dracorune(line, item, version) if item is not None else None
    found = _lines_of(version).get(_line_key(line))
    if found is not None:
        return found
    exo = _EXO_LINE.match(line) if under_our_header else None
    if exo:
        from chardata.text_build_import import _lit_exos
        options = [(option, count) for option, count in _lit_exos(exo.group(1)).items() if count]
        if len(options) == 1:
            option, count = options[0]
            return 'exo', option[:-len('_exo')] if count == 1 else None
    return None
