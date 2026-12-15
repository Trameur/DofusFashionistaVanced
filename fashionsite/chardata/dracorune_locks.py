# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Dracorune a player cannot take off a locked piece: options key {slot: variant key}, kept only while the slot stays locked on that piece."""

import pickle

from chardata.char_blobs import read_char_blob
from fashionistapulp import dracorune_terms, dracorunes
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, slots_for
from fashionistapulp.model import readable_runes
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure

KEY = 'dracorune_locks'


def stored_locks(char):
    """{slot: variant key} the build holds, empty when none."""
    if not char.options:
        return {}
    locks = read_char_blob(char.options, {}, 'options', char).get(KEY)
    return dict(locks) if isinstance(locks, dict) else {}


def valid_locks(locks, inclusions, version):
    """The entries whose slot is locked on a piece that still takes that rune, {slot: variant key}."""
    runes = readable_runes(version) if locks and isinstance(locks, dict) else None
    if not runes or not isinstance(inclusions, dict):
        return {}
    structure = get_structure(version)
    found = {}
    for slot, key in sorted(locks.items(), key=repr):
        item = structure.get_item_by_id(inclusions.get(slot)) if inclusions.get(slot) else None
        if item is None or not isinstance(key, str):
            continue
        if dracorune_terms.offers(item, key, structure, runes):
            found[slot] = key
    return found


def _save(char, locks):
    options = read_char_blob(char.options, {}, 'options', char)
    if locks:
        options[KEY] = locks
    else:
        options.pop(KEY, None)
    char.options = pickle.dumps(options)
    char.save()


def drop_changed_locks(char, new_inclusions):
    """Forgets the rune of every slot whose lock is gone or holds another piece than the one saved now."""
    locks = stored_locks(char)
    if not locks:
        return
    from chardata.lock_forbid import get_inclusions_dict
    old_inclusions = get_inclusions_dict(char)
    kept = {slot: key for slot, key in locks.items()
            if new_inclusions.get(slot) and new_inclusions.get(slot) == old_inclusions.get(slot)}
    if kept != locks:
        _save(char, kept)


def record_lock(char, slot, item_id):
    """Locks the rune the saved solution puts on that slot's piece, nothing when it carries none."""
    if readable_runes(char.game_version) is None:
        return
    _store(char, slot, _rune_in_solution(char, slot, item_id))


def lock_rune(char, slot, item_id, key):
    """Locks the variant key on the slot's locked piece, no rune when key is None; True when the slot now holds key."""
    from chardata.lock_forbid import get_inclusions_dict
    if (readable_runes(char.game_version) is None
            or get_inclusions_dict(char).get(slot) != item_id):
        return False
    _store(char, slot, key)
    if key is not None and stored_locks(char).get(slot) == key:
        from chardata.piece_additions import lift_bar
        from fashionistapulp.model import BANNED_DRACORUNE
        lift_bar(char, item_id, BANNED_DRACORUNE)
    return stored_locks(char).get(slot) == key


def _store(char, slot, key):
    locks = stored_locks(char)
    if key is None:
        locks.pop(slot, None)
    else:
        locks[slot] = key
    from chardata.lock_forbid import get_inclusions_dict
    locks = valid_locks(locks, get_inclusions_dict(char), char.game_version)
    if locks != stored_locks(char):
        _save(char, locks)


def rune_slots(version):
    """The version's slots a Dracorune goes on, none without a runes file."""
    runes = readable_runes(version)
    return [slot for slot in slots_for(version)
            if dracorunes.eligible(SLOT_NAME_TO_TYPE[slot], runes)]


def locked_runes(char):
    """{slot: (variant key, label)} of the locked pieces that keep a Dracorune."""
    from chardata.lock_forbid import get_inclusions_dict
    from chardata.solution_result import dracorune_label
    locks = stored_locks(char)
    if not locks:
        return {}
    inclusions = get_inclusions_dict(char)
    runes = readable_runes(char.game_version)
    structure = get_structure(char.game_version)
    found = {}
    for slot, key in valid_locks(locks, inclusions, char.game_version).items():
        worn = ModelResultItem(structure.get_item_by_id(inclusions[slot]), None, (key, runes))
        found[slot] = (key, dracorune_label(worn) if worn.dracorune else None)
    return found


def _rune_in_solution(char, slot, item_id):
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    placed = (getattr(minimal, 'dracorunes', None) or {}).get(slot)
    if (not placed or getattr(minimal, 'item_per_slot', {}).get(slot) != item_id
            or placed[0] != item_id):
        return None
    return placed[1]


def forget_stale_locks(char, options):
    """options without the entries of slots no longer locked on a piece taking that rune."""
    from chardata.lock_forbid import get_inclusions_dict
    locks = options.get(KEY)
    if not locks:
        return options
    kept = valid_locks(locks, get_inclusions_dict(char), char.game_version)
    options = dict(options)
    if kept:
        options[KEY] = kept
    else:
        options.pop(KEY)
    return options


def locks_above_count(char, options):
    """True when the runes of locked pieces outnumber the runes the build allows."""
    locks = options.get(KEY)
    if not locks:
        return False
    from chardata.lock_forbid import get_inclusions_dict
    from fashionistapulp.model import dracorune_count
    return len(valid_locks(locks, get_inclusions_dict(char), char.game_version)) > dracorune_count(options)
