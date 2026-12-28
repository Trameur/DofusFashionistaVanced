# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The transcendence runes, Dracorunes and exos an imported build puts on its pieces, and what else it holds beside them."""

from chardata import dracorune_import, piece_additions
from chardata.char_blobs import read_char_blob
from chardata.forgemagie_transcendance import rune_name
from chardata.options import get_options, set_setup_choices
from chardata.solution import set_minimal_solution
from fashionistapulp import dracorune_terms
from fashionistapulp.exo_options import EXO_OPTIONS
from fashionistapulp.model import (TRANSCENDENCE_OPTION, readable_runes,
                                   readable_transcendence_runes, transcendence_count)
from fashionistapulp.structure import (get_current_game_version, get_structure,
                                       set_current_game_version)
from fashionistapulp.temporix import version_has_temporix
from fashionistapulp.transcendence_terms import dracorune_kind, rune_allowed_on

KEYS = ('dracorunes', 'transcendences', 'placed_exos')


def rune_for(version, item, rune_id, rolled=None, dracorune=None):
    """The transcendence rune of that id when the piece can take it with its rolls and its Dracorune, else None."""
    rune = next((rune for rune in piece_additions.fitting_runes(version, item, rolled)
                 if rune['id'] == rune_id), None)
    if rune is None or not rune_allowed_on(dracorune_kind(dracorune) if dracorune else None,
                                           rune['stat_key']):
        return None
    return rune


def _raised(version, item, key, rolled):
    """Whether the rolls already bring that line of the piece above its own."""
    stat = get_structure(version).get_stat_by_key(key)
    own = sum(value for stat_id, value in item.stats if stat is not None and stat_id == stat.id)
    return (rolled or {}).get(key, own) > own


def held_by(version, item, sent, rolled, taken_exos):
    """({field: value} of sent the piece can hold, [the other fields]); sent has 'dracorune', 'transcendence' or 'exo'."""
    kept, refused = {}, []
    key = sent.get('dracorune')
    if key is not None and dracorune_terms.offers(item, key, get_structure(version),
                                                  readable_runes(version)):
        kept['dracorune'] = key
    rune_id = sent.get('transcendence')
    if rune_id is not None and rune_for(version, item, rune_id, rolled, kept.get('dracorune')):
        kept['transcendence'] = rune_id
    exo = sent.get('exo')
    if (isinstance(exo, str) and exo not in taken_exos and not _raised(version, item, exo, rolled)
            and 'transcendence' not in kept
            and exo in piece_additions.fitting_exos(version, item)):
        kept['exo'] = exo
    for field in ('dracorune', 'transcendence', 'exo'):
        if sent.get(field) is not None and field not in kept:
            refused.append(field)
    return kept, refused


def merged(build, read):
    """{key: [(item id, value)]} of a link's build and of the text around it, the link's first."""
    found = {}
    for key in KEYS:
        ours = list((build or {}).get(key) or [])
        held = {item_id for item_id, _value in ours}
        found[key] = ours + [entry for entry in read.get(key) or [] if entry[0] not in held]
    return found


def rune_names(pairs, version, language):
    """['Rune name (item name)'] for [(item id, transcendence rune id)]."""
    runes = {rune['id']: rune for rune in readable_transcendence_runes(version)}
    names = dracorune_import.item_names([item_id for item_id, _rune_id in pairs], version, language)
    return ['%s (%s)' % (rune_name(runes[rune_id], language), name)
            for (_item_id, rune_id), name in zip(pairs, names) if rune_id in runes]


def set_options(char, build, read):
    """Turns on what the build's options must say before its gear is placed."""
    if (build or {}).get('temporix') or read.get('temporix'):
        if version_has_temporix(char.game_version):
            set_setup_choices(char, {'temporix': True})


def put_on_solution(char, additions):
    """Writes the runes and the placed exos on the char's saved solution; call after the gear is placed."""
    dracorune_import.put_on_solution(char, additions)
    runes = {rune['id']: rune for rune in readable_transcendence_runes(char.game_version)}
    picks = [({item_id}, rune_id, runes[rune_id]['stat_key'])
             for item_id, rune_id in additions['transcendences'] if rune_id in runes]
    exos = [({item_id}, key) for item_id, key in additions['placed_exos']]
    if not piece_additions.exos_placed(char.game_version) or not (picks or exos):
        return
    options = get_options(char)
    placed = {key for _ids, key in exos}
    if any(options.get(option) is True and key not in placed for key, option in EXO_OPTIONS):
        exos = None
    previous = get_current_game_version()
    set_current_game_version(char.game_version)
    try:
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        if minimal is None:
            return
        minimal.place_transcendences(picks, exos=exos or None)
        choices = {}
        if minimal.transcendences:
            choices[TRANSCENDENCE_OPTION] = max(transcendence_count(options),
                                                len(minimal.transcendences))
        for key, option in EXO_OPTIONS:
            if exos and key in placed:
                choices[option] = True
        if isinstance(getattr(minimal, 'input', None), dict):
            minimal.input['options'] = dict(minimal.input.get('options') or {}, **choices)
        set_setup_choices(char, choices)
        set_minimal_solution(char, minimal)
    finally:
        set_current_game_version(previous)


def set_look(char, look):
    """The colors and the hidden pieces of the preview."""
    if not look:
        return
    char.colors = ','.join(look.get('colors') or ())
    char.hidden_parts = ','.join(look.get('hidden') or ())
    char.save(update_fields=['colors', 'hidden_parts'])
