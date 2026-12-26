# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The passives a build can require when more than one piece or set grants them, as the Options section shows and posts them."""
import weakref

from django.utils.translation import gettext, ngettext

from chardata.char_blobs import read_char_blob
from fashionistapulp.model import REQUIRED_PASSIVES_OPTION, required_passives
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language

FIELD = 'passive_%d'
OFFERED_FIELD = 'passives_offered'

_offered_cache = weakref.WeakKeyDictionary()


def offered_passives(structure=None):
    """[(spell id, level, item ids, [(set id, pieces)])] of the passives a lock cannot ask for: those not granted by one item alone."""
    structure = structure or get_structure()
    cached = _offered_cache.get(structure)
    if cached is not None:
        return cached
    available = {item.id: item for item in structure.get_available_items_list()}
    sets = {item_set.id: item_set for item_set in structure.get_sets_list()}
    offered = []
    for spell_id, passive in sorted(structure.passive_sources.items()):
        items = [item_id for item_id in passive.items if item_id in available]
        levels = [available[item_id].level or 0 for item_id in items]
        set_sources = []
        for set_id, pieces in passive.sets:
            item_set = sets.get(set_id)
            worn = sorted(available[item_id].level or 0 for item_id in
                          (item_set.items if item_set else ()) if item_id in available)
            if len(worn) >= pieces:
                set_sources.append((set_id, pieces))
                levels.append(worn[pieces - 1])
        if set_sources or len(items) > 1:
            offered.append((spell_id, min(levels), items, set_sources))
    _offered_cache[structure] = offered
    return offered


def known_required_passives(options, structure=None, level=None):
    """The required passives of the stored options this version can still give with its available items."""
    structure = structure or get_structure()
    offered = {spell_id for spell_id, needed, _items, _sets in offered_passives(structure)
               if level is None or needed <= level}
    return tuple(spell_id for spell_id in required_passives(options) if spell_id in offered)


def _or(names):
    text = names[0]
    for name in names[1:]:
        text = gettext('%(first)s or %(second)s') % {'first': text, 'second': name}
    return text


def passive_entries(structure=None, language=None):
    """The offered passives as the Options section lists them, named in the page's language."""
    structure = structure or get_structure()
    language = language or get_supported_language()
    entries = []
    for spell_id, level, items, set_sources in offered_passives(structure):
        sources = []
        for item_id in items:
            item = structure.get_item_by_id(item_id)
            sources.append(item.localized_names.get(language) or item.name)
        for set_id, pieces in set_sources:
            item_set = structure.get_set_by_id(set_id)
            set_name = item_set.localized_names.get(language) or item_set.name
            sources.append(ngettext('%(count)s piece of %(set)s', '%(count)s pieces of %(set)s',
                                    pieces) % {'count': pieces, 'set': set_name})
        entries.append({'spell_id': spell_id,
                        'field': FIELD % spell_id,
                        'name': structure.passive_sources[spell_id].name(language),
                        'sources': _or(sources),
                        'level': level})
    return sorted(entries, key=lambda entry: entry['name'].lower())


def posted_required_passives(post, char=None):
    """The passives the posted section requires, None when nothing is to be stored: a build that never required one keeps its options as they are."""
    if OFFERED_FIELD not in post:
        return None
    chosen = [spell_id for spell_id, _level, _items, _sets in offered_passives()
              if post.get(FIELD % spell_id) == 'on']
    stored = read_char_blob(char.options, {}, 'options', char) if char is not None and char.options else {}
    if not chosen and REQUIRED_PASSIVES_OPTION not in stored:
        return None
    return chosen


def required_passive_names(options, structure=None, language=None):
    structure = structure or get_structure()
    language = language or get_supported_language()
    return [structure.passive_sources[spell_id].name(language)
            for spell_id in known_required_passives(options, structure)]
