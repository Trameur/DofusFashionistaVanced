# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The option groups of /setup/ and of the build details page, stored only for the groups the player changed."""
from types import SimpleNamespace

from django.utils.translation import gettext, ngettext

from chardata.base_stats_view import posted_distribution
from chardata.char_blobs import read_char_blob
from chardata.lock_forbid import (add_items_to_exclusions, get_default_exclusions,
                                  remove_items_from_exclusions)
from chardata.models import Char
from chardata.dracorune_locks import locks_above_count
from chardata.options import DOFUS_OPTIONS, get_available_options, get_options, initial_build_options
from chardata.options_view import (apply_posted_dofus, inventory_source_context, options_state,
                                   store_posted_options)
from chardata.required_passives import (FIELD as PASSIVE_FIELD, OFFERED_FIELD,
                                        known_required_passives, offered_passives, passive_entries,
                                        required_passive_names)
from chardata.setup_preview import MAX_LEVEL
from chardata.wizard_view import HUNDRED
from fashionistapulp.dofus_constants import max_scroll_for_version
from fashionistapulp.exo_options import (EXO_GLOBAL, EXO_ON_A_PIECE, EXO_OPTIONS, EXO_PLACEMENT_OPTION,
                                         EXO_PLACEMENTS, exo_count)
from fashionistapulp.model import REQUIRED_PASSIVES_OPTION, TRANSCENDENCE_OPTION
from fashionistapulp.structure import get_structure

GROUP_FIELD = 'setup_options'
GROUPS = ('exos', 'dracorunes', 'transcendence', 'mounts', 'dofus', 'passives', 'scrolls', 'points',
          'inventory')
EDIT_GROUPS = ('temporix', 'exos', 'dracorunes', 'transcendence', 'mounts', 'policy', 'dofus',
               'passives', 'prysmaradite', 'trophies', 'shields', 'inventory')
DOFUS_ADD_FIELD = 'dofus_add'
DOFUS_REMOVE_FIELD = 'dofus_remove'
# What fashion_action.get_options reads when the key is not stored
SOLVER_DEFAULTS = {'dragoturkey': True, 'seemyool': True, 'rhineetle': True,
                   'prysmaradite': False, 'trophies': True, 'shields': True, 'dofus': True}
EXO_FIELDS = tuple(option for _key, option in EXO_OPTIONS)
EXO_PLACEMENT_FIELD = EXO_PLACEMENT_OPTION
MOUNT_FIELDS = ('dragoturkey', 'seemyool', 'rhineetle')
DOFUS_GROUP_OPTIONS = ('prysmaradite', 'trophies')
DRACORUNE_FIELD = 'dracorunes'
TRANSCENDENCE_FIELD = TRANSCENDENCE_OPTION
SCROLL_FIELD = 'scrolling'
POINTS_FIELD = 'choose_stats'
INVENTORY_FIELD = 'inventory_mode'
FOLDER_FIELD = 'inventory_folder'
POLICY_FIELD = 'dofus'
TEMPORIX_FIELD = 'temporix'
SHIELDS_FIELD = 'shields'
CHECKED = 'on'


def posted_groups(post, groups=GROUPS):
    return set(post.getlist(GROUP_FIELD)) & set(groups)


def _option_keys(group, available):
    if group == 'exos':
        return EXO_FIELDS + ((EXO_PLACEMENT_FIELD,) if available.get('exo_placed') else ())
    if group == 'dracorunes':
        return (DRACORUNE_FIELD,) if available.get('dracorune_slots') else ()
    if group == 'transcendence':
        return (TRANSCENDENCE_FIELD,) if available.get('transcendence_slots') else ()
    if group == 'mounts':
        return tuple(name for name in MOUNT_FIELDS if available.get(name))
    if group == 'dofus':
        return tuple(name for name in DOFUS_GROUP_OPTIONS if available.get(name))
    if group == 'policy':
        return (POLICY_FIELD,)
    if group == 'temporix':
        return (TEMPORIX_FIELD,) if available.get('temporix') else ()
    if group == 'shields':
        return (SHIELDS_FIELD,) if available.get('shields') else ()
    if group == 'inventory':
        return (INVENTORY_FIELD, FOLDER_FIELD)
    if group == 'passives':
        return (REQUIRED_PASSIVES_OPTION,) if passive_entries() else ()
    return ()


def _edit_option_keys(group, available):
    if group == 'dofus':
        return ()
    if group in DOFUS_GROUP_OPTIONS:
        return (group,) if available.get(group) else ()
    return _option_keys(group, available)


def _store_groups(request, char, groups, option_keys=_option_keys):
    available = get_available_options()
    keys = [key for group in groups for key in option_keys(group, available)]
    if keys:
        store_posted_options(request, char, keys)


def _within_level(request, char):
    """The request without the required passives whose every source is above the build's level."""
    too_high = [PASSIVE_FIELD % spell_id for spell_id, level, _items, _sets in offered_passives()
                if level > char.level]
    if not any(name in request.POST for name in too_high):
        return request
    post = request.POST.copy()
    for name in too_high:
        post.pop(name, None)
    return SimpleNamespace(POST=post, user=request.user)


def apply_option_groups(request, char):
    """Stores each group the player changed as the wizard stores it; a group left alone keeps the new build's defaults."""
    groups = posted_groups(request.POST)
    if not groups:
        return
    request = _within_level(request, char)
    _store_groups(request, char, sorted(groups, key=lambda group: (group == 'inventory', group)))
    if 'dofus' in groups:
        apply_posted_dofus(request, char)
    if 'points' in groups:
        char.allow_points_distribution = posted_distribution(request.POST)


def apply_edit_option_groups(request, char):
    """Stores the options of each group the build details page marks as changed, as /optionspost/ stores them."""
    groups = posted_groups(request.POST, EDIT_GROUPS)
    _store_groups(request, char, [group for group in EDIT_GROUPS if group in groups],
                  _edit_option_keys)


def _posted_dofus_ids(post, field):
    structure = get_structure()
    ids = []
    for key in post.getlist(field):
        item = structure.get_item_by_name(DOFUS_OPTIONS[key]) if key in DOFUS_OPTIONS else None
        if item is not None:
            ids.append(int(item.id))
    return ids


def apply_edit_dofus_group(request, char):
    """Forbids the Dofus the page unchecked and allows the ones it checked, leaving every other Dofus as stored."""
    if 'dofus' not in posted_groups(request.POST, EDIT_GROUPS):
        return
    forbid = _posted_dofus_ids(request.POST, DOFUS_ADD_FIELD)
    allow = _posted_dofus_ids(request.POST, DOFUS_REMOVE_FIELD)
    both = set(forbid) & set(allow)
    add_items_to_exclusions(char, [item_id for item_id in forbid if item_id not in both])
    remove_items_from_exclusions(char, [item_id for item_id in allow if item_id not in both])


def creation_scroll(post, full):
    """What every characteristic is scrolled to at creation: fully, unless the player picked less."""
    if 'scrolls' not in posted_groups(post):
        return full
    choice = post.get(SCROLL_FIELD)
    if choice == 'clean':
        return 0
    if choice == 'hundred':
        return min(HUNDRED, full)
    return full


def _exo_value(value, per_item):
    if per_item:
        return str(exo_count(value))
    if value == 'gelano':
        return value
    return 'yes' if value is True else 'no'


def _level_values(game_version, level, available):
    options = initial_build_options(game_version, level)
    values = {name: _exo_value(options.get(name), available['exo_per_item'])
              for name in EXO_FIELDS}
    for name in _option_keys('mounts', available) + _option_keys('dofus', available):
        if name in options:
            values[name] = CHECKED if options[name] else None
    return values


def _ladder(game_version, available):
    ladder = []
    for level in range(1, MAX_LEVEL + 1):
        values = _level_values(game_version, level, available)
        if not ladder or ladder[-1][1] != values:
            ladder.append([level, values])
    return ladder


def defaults_at(table, level):
    """What the untouched groups post at this level; a Dofus above it is greyed out and posts nothing."""
    values = dict(table['base'])
    for start, row in table['ladder']:
        if start > level:
            break
        values.update(row)
    for key, needed in table['levels'].items():
        if needed > level:
            values[key] = None
    return values


def _folders(request, game_version):
    if not request.user.is_authenticated:
        return []
    from chardata.inventory_view import get_user_folders
    return [{'id': folder.id, 'name': folder.name, 'count': folder.items.count()}
            for folder in get_user_folders(request.user, game_version)]


def _levels(dofuses, passives):
    levels = {entry['key']: entry['level'] for entry in dofuses}
    levels.update((entry['field'], entry['level']) for entry in passives)
    return levels


def more_options_context(request, char, game_version):
    """The /setup/ "More options" section, drawn with the defaults of the page's level."""
    return more_options_for(char, game_version, _folders(request, game_version))


def more_options_for(char, game_version, folders):
    """The "More options" section of a build of this version and level, offering the item source of `folders`."""
    available = get_available_options()
    structure = get_structure()
    excluded = set(get_default_exclusions(char))
    dofuses = []
    base = {}
    for entry in available['dofuses']:
        item = structure.get_item_by_name(DOFUS_OPTIONS[entry['key']])
        dofuses.append(dict(entry, level=item.level))
        base[entry['key']] = None if item.id in excluded else CHECKED
    if available['trophies']:
        base['trophies'] = CHECKED
    if available.get('exo_placed'):
        base[EXO_PLACEMENT_FIELD] = EXO_ON_A_PIECE
    if available.get('dracorune_slots'):
        base[DRACORUNE_FIELD] = '0'
    if available.get('transcendence_slots'):
        base[TRANSCENDENCE_FIELD] = '0'
    base[SCROLL_FIELD] = 'fully'
    distributed = Char._meta.get_field('allow_points_distribution').default
    base[POINTS_FIELD] = POINTS_FIELD if distributed else None
    groups = [['exos', list(_option_keys('exos', available))],
              ['dracorunes', list(_option_keys('dracorunes', available))],
              ['transcendence', list(_option_keys('transcendence', available))],
              ['mounts', list(_option_keys('mounts', available))],
              ['dofus', [entry['key'] for entry in dofuses] + list(_option_keys('dofus', available))],
              ['scrolls', [SCROLL_FIELD]],
              ['points', [POINTS_FIELD]]]
    passives = passive_entries(structure)
    for entry in passives:
        base[entry['field']] = None
    groups.insert(5, ['passives', [entry['field'] for entry in passives]])
    if folders:
        base[INVENTORY_FIELD] = 'all'
        groups.append(['inventory', [INVENTORY_FIELD]])
    table = {'groups': [group for group in groups if group[1]],
             'base': base,
             'ladder': _ladder(game_version, available),
             'levels': _levels(dofuses, passives),
             'passives': [entry['field'] for entry in passives]}
    return {'per_item': available['exo_per_item'],
            'exo_placed': available.get('exo_placed', False),
            'exo_slots': available['exo_slots'],
            'gelano': available['gelano'],
            'dracorune_slots': available.get('dracorune_slots', 0),
            'transcendence_slots': available.get('transcendence_slots', 0),
            'mounts': _option_keys('mounts', available),
            'dofuses': dofuses,
            'passives': passives,
            'passives_offered': OFFERED_FIELD,
            'prysmaradite': available['prysmaradite'],
            'trophies': available['trophies'],
            'hundred': max_scroll_for_version(game_version) > HUNDRED,
            'folders': folders,
            'level': char.level,
            'defaults': defaults_at(table, char.level),
            'table': table}


def _policy_value(policy, available):
    if policy == 'lightset':
        return policy if available['set_limit_trophies'] else 'yes'
    if policy == 'cawwot':
        return policy
    return 'yes' if policy else 'no'


def shown_state(char):
    """options_state, with the value the solver uses for a key the build does not store."""
    state = options_state(char)
    stored = read_char_blob(char.options, {}, 'options', char) if char.options else {}
    for key, value in SOLVER_DEFAULTS.items():
        if key not in stored:
            state[key] = value
    return state


def edit_values(char, available=None, state=None):
    """The fields of the build details Options section, as the solver reads the build."""
    available = available or get_available_options()
    state = shown_state(char) if state is None else state
    values = {name: _exo_value(state.get(name, False), available['exo_per_item'])
              for name in EXO_FIELDS}
    if available.get('exo_placed'):
        values[EXO_PLACEMENT_FIELD] = exo_placement_value(state)
    if available.get('dracorune_slots'):
        values[DRACORUNE_FIELD] = str(exo_count(state.get(DRACORUNE_FIELD, 0)))
    if available.get('transcendence_slots'):
        values[TRANSCENDENCE_FIELD] = str(exo_count(state.get(TRANSCENDENCE_FIELD, 0)))
    for name in _option_keys('mounts', available) + _option_keys('dofus', available):
        values[name] = CHECKED if state.get(name) else None
    values[POLICY_FIELD] = _policy_value(state.get('dofus', True), available)
    for entry in available['dofuses']:
        values[entry['key']] = CHECKED if state['dofuses'].get(entry['key']) else None
    required = set(known_required_passives(state))
    for entry in passive_entries():
        values[entry['field']] = CHECKED if entry['spell_id'] in required else None
    if available.get('temporix'):
        values[TEMPORIX_FIELD] = CHECKED if state.get('temporix') else None
    if available.get('shields'):
        values[SHIELDS_FIELD] = 'yes' if state.get('shields', True) else 'no'
    values[INVENTORY_FIELD] = state['inventory_mode']
    folder = state.get('inventory_folder')
    values[FOLDER_FIELD] = None if folder is None else str(folder)
    return values


def exo_placement_value(options):
    """Where the build's exos go, on a piece unless it chose global."""
    value = (options or {}).get(EXO_PLACEMENT_FIELD)
    return value if value in EXO_PLACEMENTS else EXO_ON_A_PIECE


def _named(name, value):
    return gettext('%(name)s: %(value)s') % {'name': name, 'value': value}


def _exo_summary(state, per_item):
    exos = []
    for name, label in (('ap_exo', gettext('AP')), ('mp_exo', gettext('MP')),
                        ('range_exo', gettext('Range'))):
        value = state.get(name, False)
        if per_item:
            if exo_count(value):
                exos.append('%s %d' % (label, exo_count(value)))
        elif value == 'gelano':
            exos.append('%s (%s)' % (label, gettext('Only Gelano')))
        elif value is True:
            exos.append(label)
    return _named(gettext('Exos'), ', '.join(exos) or gettext('None'))


MOUNT_LABELS = (('dragoturkey', 'Dragoturkeys'), ('seemyool', 'Seemyools'), ('rhineetle', 'Rhineetles'))
POLICY_LABELS = {'lightset': 'Remove only trophies that limit sets',
                 'cawwot': 'Allow only Cawwot Dofus'}
SOURCE_LABELS = {'mixed': 'Encyclopedia items + my inventory',
                 'only': 'Only items from my inventory'}


def options_summary(char, available=None, state=None):
    """What the folded Options section says the build is set to."""
    available = available or get_available_options()
    state = shown_state(char) if state is None else state
    parts = []
    if available.get('temporix') and state.get('temporix'):
        parts.append(gettext('TemporiX mode'))
    parts.append(_exo_summary(state, available['exo_per_item']))
    if available.get('exo_placed') and exo_placement_value(state) == EXO_GLOBAL:
        parts.append(_named(gettext('Exo placement'), gettext('Global (+1 without a piece)')))
    for field, label in ((DRACORUNE_FIELD, 'Dracorunes allowed'),
                         (TRANSCENDENCE_FIELD, 'Transcendence runes allowed')):
        count = exo_count(state.get(field, 0))
        if _option_keys(field, available) and count:
            parts.append(_named(gettext(label), count))
    offered = _option_keys('mounts', available)
    allowed = [gettext(label) for name, label in MOUNT_LABELS if name in offered and state.get(name)]
    if len(allowed) < len(offered):
        parts.append(_named(gettext('Mounts'), ', '.join(allowed) or gettext('None')))
    policy = _policy_value(state.get('dofus', True), available)
    if policy != 'yes':
        label = POLICY_LABELS.get(policy, 'No')
        parts.append(_named(gettext('Dofus and trophies'), gettext(label)))
    structure = get_structure()
    forbidden = sum(1 for entry in available['dofuses']
                    if not state['dofuses'].get(entry['key'])
                    and structure.get_item_by_name(DOFUS_OPTIONS[entry['key']]).level <= char.level)
    if forbidden:
        parts.append(ngettext('%(count)s Dofus forbidden', '%(count)s Dofus forbidden',
                              forbidden) % {'count': forbidden})
    passives = required_passive_names(state)
    if passives:
        parts.append(_named(gettext('Required passives'), ', '.join(passives)))
    for name, label in (('prysmaradite', 'Prysmaradite'), ('trophies', 'Trophies')):
        if available.get(name) and not state.get(name):
            parts.append(_named(gettext(label), gettext('No')))
    if available.get('shields') and not state.get(SHIELDS_FIELD, True):
        parts.append(_named(gettext('Shields'), gettext('No')))
    if state['inventory_mode'] in SOURCE_LABELS:
        parts.append(gettext(SOURCE_LABELS[state['inventory_mode']]))
    return ' \u00b7 '.join(parts)


def edit_options_state(char):
    """The Options section values and summary the page replays on Discard and after a save."""
    available = get_available_options()
    state = shown_state(char)
    return {'values': edit_values(char, available, state),
            'summary': options_summary(char, available, state),
            'level': char.level}


def edit_options_context(request, char):
    """The Options section of the build details page, drawn with the build's stored values."""
    available = get_available_options()
    state = shown_state(char)
    values = edit_values(char, available, state)
    structure = get_structure()
    dofuses = [dict(entry, level=structure.get_item_by_name(DOFUS_OPTIONS[entry['key']]).level)
               for entry in available['dofuses']]
    passives = passive_entries(structure)
    folders = inventory_source_context(request, char)['inventory_folders']
    groups = [['temporix', list(_option_keys('temporix', available))],
              ['exos', list(_option_keys('exos', available))],
              ['dracorunes', list(_option_keys('dracorunes', available))],
              ['transcendence', list(_option_keys('transcendence', available))],
              ['mounts', list(_option_keys('mounts', available))],
              ['policy', [POLICY_FIELD]],
              ['dofus', [entry['key'] for entry in dofuses]],
              ['passives', [entry['field'] for entry in passives]],
              ['prysmaradite', list(_edit_option_keys('prysmaradite', available))],
              ['trophies', list(_edit_option_keys('trophies', available))],
              ['shields', list(_option_keys('shields', available))]]
    if folders:
        groups.append(['inventory', [INVENTORY_FIELD, FOLDER_FIELD]])
    table = {'groups': [group for group in groups if group[1]],
             'base': values,
             'ladder': [],
             'levels': _levels(dofuses, passives),
             'passives': [entry['field'] for entry in passives]}
    return {'edit': True,
            'per_item': available['exo_per_item'],
            'exo_placed': available.get('exo_placed', False),
            'exo_slots': available['exo_slots'],
            'gelano': available['gelano'],
            'dracorune_slots': available.get('dracorune_slots', 0),
            'dracorune_locked': locks_above_count(char, get_options(char)),
            'transcendence_slots': available.get('transcendence_slots', 0),
            'mounts': _option_keys('mounts', available),
            'dofuses': dofuses,
            'passives': passives,
            'passives_offered': OFFERED_FIELD,
            'prysmaradite': available['prysmaradite'],
            'trophies': available['trophies'],
            'set_limit_trophies': available['set_limit_trophies'],
            'temporix': available.get('temporix', False),
            'shields': available.get('shields', False),
            'folders': folders,
            'level': char.level,
            'defaults': values,
            'summary': options_summary(char, available, state),
            'table': table}
