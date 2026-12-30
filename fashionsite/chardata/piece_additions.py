# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Transcendence rune and exo locks by slot, and addition bans by item ID."""

import pickle

from django.utils.translation import get_language, gettext as _, pgettext

from chardata.char_blobs import read_char_blob
from chardata.forgemagie_transcendance import rune_name
from fashionistapulp.exo_options import exo_per_item, exos_global
from fashionistapulp.model import (ADDITION_BANS, BANNED_DRACORUNE, BANNED_TRANSCENDENCE, EXO_LOCKS,
                                    TRANSCENDENCE_LOCKS, readable_runes,
                                    readable_transcendence_runes)
from fashionistapulp.modelresult import exo_points_shown
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.transcendence_terms import (TRANSCENDENCE_VERSIONS, copy_takes_rune,
                                                 rune_fits, runes_by_stat,
                                                 transcendence_slot_count)

EXO_KEYS = ('ap', 'mp', 'range')
KINDS = (BANNED_DRACORUNE, BANNED_TRANSCENDENCE)
KEYS = (TRANSCENDENCE_LOCKS, EXO_LOCKS, ADDITION_BANS)


def _options(char):
    return read_char_blob(char.options, {}, 'options', char) if char.options else {}


def stored(char, key):
    """Read the option as a dict, or return an empty dict."""
    value = _options(char).get(key)
    return dict(value) if isinstance(value, dict) else {}


def _save(char, key, value):
    options = read_char_blob(char.options, {}, 'options', char) if char.options else {}
    if value:
        options[key] = value
    else:
        options.pop(key, None)
    char.options = pickle.dumps(options)
    char.save()


def _lines(structure, item):
    lines = {}
    for stat_id, value in item.stats:
        stat = structure.get_stat_by_id(stat_id)
        if stat is not None:
            lines[stat.key] = lines.get(stat.key, 0) + value
    return lines


def _takes_addition(structure, item, raised=()):
    if item is None:
        return False
    gelano = structure.get_item_by_name('Gelano (#1)')
    return ((gelano is None or gelano.id != item.id)
            and copy_takes_rune(structure.get_type_name_by_id(item.type),
                                getattr(item, 'weapon_key', None),
                                overed=any(key not in EXO_KEYS for key in raised),
                                exo_carrier=any(key in EXO_KEYS for key in raised)))


def exos_placed(version):
    return version in TRANSCENDENCE_VERSIONS and not exo_per_item(version)


def fitting_runes(version, item, rolled=None):
    """Return eligible transcendence runes. rolled maps stat keys to changed values."""
    if not transcendence_slot_count(version):
        return []
    runes = readable_transcendence_runes(version)
    structure = get_structure(version)
    if not runes or item is None:
        return []
    lines = _lines(structure, item)
    raised = [key for key, value in (rolled or {}).items() if value > lines.get(key, 0)]
    if not _takes_addition(structure, item, raised):
        return []
    lines.update(rolled or {})
    return [rune for rune in runes if rune_fits(rune, lines.get(rune['stat_key']))]


def offered_runes(runes, kept_ids=()):
    """Keep the top rune per stat and any requested IDs in input order."""
    best = {stat: group[0]['id'] for stat, group in runes_by_stat(runes).items()}
    wanted = set(best.values()) | {rune_id for rune_id in kept_ids if rune_id}
    return [rune for rune in runes if rune['id'] in wanted]


def fitting_exos(version, item):
    """Return exo stat keys for stats the item's lines do not raise."""
    structure = get_structure(version)
    if not exos_placed(version) or not _takes_addition(structure, item):
        return []
    lines = _lines(structure, item)
    return [key for key in EXO_KEYS if lines.get(key, 0) <= 0]


def _item(version, inclusions, slot):
    item_id = inclusions.get(slot) if isinstance(inclusions, dict) else None
    return get_structure(version).get_item_by_id(item_id) if item_id else None


def _rune_stat(version, rune_id):
    return next((rune['stat_key'] for rune in readable_transcendence_runes(version)
                 if rune['id'] == rune_id), None)


def valid_transcendence_locks(locks, inclusions, version):
    """Return {slot: rune ID} for locked pieces that can still take the rune."""
    if not locks or not isinstance(locks, dict):
        return {}
    found = {}
    for slot, rune_id in sorted(locks.items(), key=repr):
        if not isinstance(rune_id, int) or isinstance(rune_id, bool):
            continue
        item = _item(version, inclusions, slot)
        if item is not None and any(rune['id'] == rune_id for rune in fitting_runes(version, item)):
            found[slot] = rune_id
    return found


def valid_exo_locks(locks, inclusions, version, runes=None):
    """Return {slot: stat key} with one exo per stat and no rune on the same slot or stat."""
    if not locks or not isinstance(locks, dict):
        return {}
    runes = valid_transcendence_locks(runes, inclusions, version)
    taken = {_rune_stat(version, rune_id) for rune_id in runes.values()}
    found = {}
    for slot, key in sorted(locks.items(), key=repr):
        item = _item(version, inclusions, slot)
        if (not isinstance(key, str) or item is None or slot in runes or key in taken
                or key not in fitting_exos(version, item)):
            continue
        found[slot] = key
        taken.add(key)
    return found


def offered_kinds(version):
    kinds = []
    if readable_runes(version) is not None:
        kinds.append(BANNED_DRACORUNE)
    if transcendence_slot_count(version) and readable_transcendence_runes(version):
        kinds.append(BANNED_TRANSCENDENCE)
    return kinds


def valid_bans(bans, version):
    """Return {current item ID: sorted kinds} for known items and supported bans."""
    if not bans or not isinstance(bans, dict):
        return {}
    offered = offered_kinds(version)
    structure = get_structure(version)
    found = {}
    for item_id, kinds in sorted(bans.items(), key=repr):
        if (not isinstance(item_id, int) or isinstance(item_id, bool)
                or not isinstance(kinds, (list, tuple))
                or structure.get_item_by_id(item_id) is None):
            continue
        item_id = structure.current_item_id(item_id)
        kept = {kind for kind in kinds if isinstance(kind, str) and kind in offered}
        if kept:
            found[item_id] = sorted(kept.union(found.get(item_id, ())))
    return found


def model_options(options, inclusions, version):
    """Return the valid, nonempty rune locks, exo locks and item bans for the solver."""
    found = {}
    runes = valid_transcendence_locks(options.get(TRANSCENDENCE_LOCKS), inclusions, version)
    if runes:
        found[TRANSCENDENCE_LOCKS] = runes
    exos = valid_exo_locks(options.get(EXO_LOCKS), inclusions, version, runes)
    if exos:
        found[EXO_LOCKS] = exos
    bans = valid_bans(options.get(ADDITION_BANS), version)
    if bans:
        found[ADDITION_BANS] = bans
    return found


def forget_stale(char, options):
    """Return options with invalid locks and bans removed."""
    from chardata.lock_forbid import get_inclusions_dict
    if not any(options.get(key) for key in KEYS):
        return options
    kept = model_options(options, get_inclusions_dict(char), char.game_version)
    options = dict(options)
    for key in KEYS:
        if kept.get(key):
            options[key] = kept[key]
        else:
            options.pop(key, None)
    return options


def drop_changed_locks(char, new_inclusions):
    """Clear rune and exo locks when a slot loses or changes its locked item."""
    from chardata.lock_forbid import get_inclusions_dict
    old_inclusions = None
    for key in (TRANSCENDENCE_LOCKS, EXO_LOCKS):
        locks = stored(char, key)
        if not locks:
            continue
        if old_inclusions is None:
            old_inclusions = get_inclusions_dict(char)
        kept = {slot: value for slot, value in locks.items()
                if new_inclusions.get(slot) and new_inclusions.get(slot) == old_inclusions.get(slot)}
        if kept != locks:
            _save(char, key, kept)


def record_lock(char, slot, item_id):
    """Copy the saved solution's rune or exo lock for this item."""
    if char.game_version not in TRANSCENDENCE_VERSIONS:
        return
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    if minimal is None or getattr(minimal, 'item_per_slot', {}).get(slot) != item_id:
        return
    rune = (getattr(minimal, 'transcendences', None) or {}).get(slot)
    if rune and rune[0] == item_id:
        lock_transcendence(char, slot, item_id, rune[1])
    exo = (getattr(minimal, 'placed_exos', None) or {}).get(slot)
    if exo and exo[0] == item_id:
        lock_exo(char, slot, item_id, exo[1])


def _locked_on(char, slot, item_id):
    from chardata.lock_forbid import get_inclusions_dict
    return get_inclusions_dict(char).get(slot) == item_id


def lock_transcendence(char, slot, item_id, rune_id):
    """Set a rune lock or clear it with None. A new lock clears conflicting exos."""
    from chardata.lock_forbid import get_inclusions_dict
    if not _locked_on(char, slot, item_id):
        return False
    runes = stored(char, TRANSCENDENCE_LOCKS)
    if rune_id is None:
        runes.pop(slot, None)
    else:
        runes[slot] = rune_id
    inclusions = get_inclusions_dict(char)
    runes = valid_transcendence_locks(runes, inclusions, char.game_version)
    if rune_id is not None and runes.get(slot) != rune_id:
        return False
    stat = _rune_stat(char.game_version, rune_id)
    exos = {other: key for other, key in stored(char, EXO_LOCKS).items()
            if other != slot and key != stat} if rune_id is not None else stored(char, EXO_LOCKS)
    _store(char, runes, exos, inclusions)
    if rune_id is not None:
        lift_bar(char, item_id, BANNED_TRANSCENDENCE)
    return True


def lock_exo(char, slot, item_id, key):
    """Set an exo lock or clear it with None. A new lock clears conflicting runes and exos."""
    from chardata.lock_forbid import get_inclusions_dict
    if not _locked_on(char, slot, item_id):
        return False
    inclusions = get_inclusions_dict(char)
    runes = stored(char, TRANSCENDENCE_LOCKS)
    exos = stored(char, EXO_LOCKS)
    if key is None:
        exos.pop(slot, None)
    else:
        if key not in fitting_exos(char.game_version, _item(char.game_version, inclusions, slot)):
            return False
        runes.pop(slot, None)
        runes = {other: rune_id for other, rune_id in runes.items()
                 if _rune_stat(char.game_version, rune_id) != key}
        exos = {other: value for other, value in exos.items() if value != key}
        exos[slot] = key
    _store(char, runes, exos, inclusions)
    return True


def _store(char, runes, exos, inclusions):
    runes = valid_transcendence_locks(runes, inclusions, char.game_version)
    exos = valid_exo_locks(exos, inclusions, char.game_version, runes)
    if runes != stored(char, TRANSCENDENCE_LOCKS):
        _save(char, TRANSCENDENCE_LOCKS, runes)
    if exos != stored(char, EXO_LOCKS):
        _save(char, EXO_LOCKS, exos)


def bar_addition(char, item_id, kind, barred):
    """Set or clear an item ban. Return whether the item exists and the version supports the kind."""
    if kind not in offered_kinds(char.game_version) or get_structure(char.game_version).get_item_by_id(item_id) is None:
        return False
    item_id = get_structure(char.game_version).current_item_id(item_id)
    bans = valid_bans(stored(char, ADDITION_BANS), char.game_version)
    kinds = set(bans.get(item_id) or ())
    if barred:
        kinds.add(kind)
    else:
        kinds.discard(kind)
    bans[item_id] = sorted(kinds)
    bans = valid_bans(bans, char.game_version)
    if bans != stored(char, ADDITION_BANS):
        _save(char, ADDITION_BANS, bans)
    if barred:
        _drop_locks_on(char, item_id, kind)
    return True


def lift_bar(char, item_id, kind):
    bans = valid_bans(stored(char, ADDITION_BANS), char.game_version)
    kinds = [other for other in bans.get(item_id) or () if other != kind]
    if kinds == list(bans.get(item_id) or ()):
        return
    if kinds:
        bans[item_id] = kinds
    else:
        bans.pop(item_id, None)
    _save(char, ADDITION_BANS, bans)


def _drop_locks_on(char, item_id, kind):
    from chardata import dracorune_locks
    from chardata.lock_forbid import get_inclusions_dict
    slots = {slot for slot, locked in get_inclusions_dict(char).items() if locked == item_id}
    if kind == BANNED_TRANSCENDENCE:
        runes = stored(char, TRANSCENDENCE_LOCKS)
        kept = {slot: rune for slot, rune in runes.items() if slot not in slots}
        if kept != runes:
            _save(char, TRANSCENDENCE_LOCKS, kept)
    elif kind == BANNED_DRACORUNE:
        runes = dracorune_locks.stored_locks(char)
        kept = {slot: key for slot, key in runes.items() if slot not in slots}
        if kept != runes:
            dracorune_locks._save(char, kept)


def rune_option_label(rune):
    """Format a rune's game name and its stat bonus."""
    return _('%(item)s: %(changes)s') % {
        'item': rune_name(rune, get_language()),
        'changes': '+%d %s' % (rune['bonus'], _(get_structure().get_stat_by_key(rune['stat_key']).name))}


def exo_option_label(key):
    return _(get_structure().get_stat_by_key(key).name)


def locked_additions(char):
    """Return {slot: [label]} for locked runes and exos."""
    from chardata.lock_forbid import get_inclusions_dict
    options = _options(char)
    if not options.get(TRANSCENDENCE_LOCKS) and not options.get(EXO_LOCKS):
        return {}
    kept = model_options(options, get_inclusions_dict(char), char.game_version)
    runes = {rune['id']: rune for rune in readable_transcendence_runes(char.game_version)}
    found = {}
    for slot, rune_id in kept.get(TRANSCENDENCE_LOCKS, {}).items():
        found.setdefault(slot, []).append(rune_option_label(runes[rune_id]))
    for slot, key in ({} if exos_global(options) else kept.get(EXO_LOCKS, {})).items():
        found.setdefault(slot, []).append(
            pgettext('exo to forge on an item', 'Exo %(stat)s') % {'stat': exo_option_label(key)})
    return found


def removed_locks_text(char, before, slot):
    """Name the locks of before, from locked_additions, that the other pieces no longer hold, or return ''."""
    from chardata.lock_forbid import get_inclusions_dict
    after = locked_additions(char)
    inclusions = get_inclusions_dict(char)
    found = []
    for other, labels in before.items():
        item = _item(char.game_version, inclusions, other)
        gone = [label for label in labels if label not in after.get(other, ())]
        if other != slot and item is not None and gone:
            found.append(_('Lock removed: %(item)s (%(addition)s)') % {
                'item': get_structure(char.game_version).get_item_name_in_language(item, get_supported_language()),
                'addition': ', '.join(gone)})
    return ' / '.join(found)


def _global_exo_keys(options):
    return exo_points_shown(options, ()) if exos_global(options) else set()


def _unused_lock_text(rune_stat, exo, given, not_given):
    """Say why the locked rune or exo is not used, or return ''. given and not_given are the stat keys with and without a global exo."""
    if rune_stat in given:
        return _('The locked rune is not used: the global %(stat)s exo is on.') % {'stat': exo_option_label(rune_stat)}
    if exo in given:
        return _('The locked exo is not used: the global %(stat)s exo is on.') % {'stat': exo_option_label(exo)}
    if exo in not_given:
        return _('The locked exo is not used: exos are set to Global.')
    return ''


def card_controls(char, items, solved_options=None):
    """Add rune locks, exo locks and ban controls to worn item cards. solved_options are those the shown set was solved with."""
    from chardata.lock_forbid import get_inclusions_dict
    version = char.game_version
    kinds = offered_kinds(version)
    options = _options(char)
    inclusions = get_inclusions_dict(char)
    kept = model_options(options, inclusions, version)
    bans = kept.get(ADDITION_BANS, {})
    labels = {BANNED_DRACORUNE: _('No Dracorune'),
              BANNED_TRANSCENDENCE: _('No transcendence rune')}
    structure = get_structure(version)
    global_exos = exos_global(options)
    solved_options = solved_options or {}
    given_now, given_then = _global_exo_keys(options), _global_exo_keys(solved_options)
    given = given_now & given_then
    not_given = (set(EXO_KEYS) - given_now - given_then
                 if global_exos and exos_global(solved_options) else set())
    solved_locks = solved_options.get(TRANSCENDENCE_LOCKS) or {}
    for result_item in items:
        result_item.addition_controls = None
        item = (structure.get_item_by_id(result_item.id)
                if result_item.item_added and result_item.id is not None else None)
        if item is None:
            continue
        exos = [] if global_exos else fitting_exos(version, item)
        solved = getattr(result_item, 'transcendence_rune', None) or {}
        locked = inclusions.get(result_item.slot) == item.id
        rune = kept.get(TRANSCENDENCE_LOCKS, {}).get(result_item.slot, '') if locked else ''
        runes = offered_runes(fitting_runes(version, item), (rune, solved.get('id')))
        controls = {
            'locked': locked,
            'runes': [(offered['id'], rune_option_label(offered)) for offered in runes],
            'rune': rune,
            'solved_rune': solved.get('id', ''),
            'exos': [(key, exo_option_label(key)) for key in exos],
            'exo': kept.get(EXO_LOCKS, {}).get(result_item.slot, '') if locked else '',
            'solved_exo': getattr(result_item, 'assumed_exo', None) or '',
            'bans': [(kind, labels[kind], kind in bans.get(item.id, ())) for kind in kinds],
        }
        left_out = rune and rune == solved_locks.get(result_item.slot) and rune != solved.get('id')
        controls['unused_text'] = _unused_lock_text(
            _rune_stat(version, rune) if left_out else None, controls['exo'], given, not_given)
        free = _("Optimizer's choice")
        controls['rune_text'] = dict(controls['runes']).get(controls['rune'], free)
        controls['exo_text'] = dict(controls['exos']).get(controls['exo'], free)
        if controls['runes'] or controls['exos'] or controls['bans']:
            result_item.addition_controls = controls
