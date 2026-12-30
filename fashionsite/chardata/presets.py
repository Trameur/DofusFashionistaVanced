# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Presets shared by the doors that create a build: styles, element choices, boxes, priorities, modes."""

import importlib
import logging
import math
import pickle
from collections import namedtuple

from django.utils.formats import number_format
from django.utils.translation import gettext, gettext_lazy, pgettext_lazy

from chardata.char_blobs import read_char_blob
from chardata.default_elements import version_element
from chardata.models import Char
from chardata.options import set_setup_choices
from chardata.smart_build import (ASPECT_TO_NAME, get_char_aspects, get_elements,
                                  get_standard_weights, inert_aspects, level_minimums,
                                  set_char_aspects, vit_follows_the_level)
from chardata.stats_weights import get_stats_weights
from chardata.translation_util import localized_stat_name
from chardata.version_compat import class_exists_in_version, first_class_with_data
from fashionistapulp.dofus_constants import CHARACTER_CLASSES, percent_resist_cap
from fashionistapulp.game_versions import DEFAULT_VERSION, GAME_VERSIONS
from fashionistapulp.model import EFFECTIVE_HP_MINIMUM
from fashionistapulp.structure import get_current_game_version, get_structure

logger = logging.getLogger(__name__)


# For a class default_elements/<version>.json does not list
CLASS_DEFAULT_ELEMENT = {
    'Iop': 'str',
    'Cra': 'agi',
    'Sram': 'agi',
    'Xelor': 'cha',
    'Eniripsa': 'int',
    'Feca': 'int',
    'Sacrier': 'agi',
    'Sadida': 'cha',
    'Enutrof': 'cha',
    'Osamodas': 'cha',
    'Ecaflip': 'cha',
    'Pandawa': 'str',
    'Eliotrope': 'cha',
    'Huppermage': 'int',
    'Ouginak': 'agi',
    'Masqueraider': 'agi',
    'Foggernaut': 'int',
    'Rogue': 'agi',
    'Forgelance': 'str',
    'Bellaphone': 'cha',
}
FALLBACK_ELEMENT = 'str'

Style = namedtuple('Style', 'key label build_name_word aspects')

STYLES = (
    Style('solo_pvm', gettext_lazy('Solo PvM: focus damage'), gettext_lazy('solo PvM'),
          frozenset({'glasscannon'})),
    Style('group_pvm', gettext_lazy('Group PvM: tanky / support'), gettext_lazy('group PvM'),
          frozenset({'vit', 'res'})),
    Style('pvp', gettext_lazy('PvP: critical hits'), gettext_lazy('PvP'),
          frozenset({'pvp', 'crit'})),
    Style('farm', gettext_lazy('Farm / Level-up: Prospecting & Wisdom'), gettext_lazy('farm'),
          frozenset({'wis', 'pp'})),
)
STYLE_BY_KEY = {style.key: style for style in STYLES}
DEFAULT_STYLE = 'solo_pvm'

ELEMENT_BOXES = ('str', 'int', 'cha', 'agi', 'omni')
NO_ELEMENT = 'none'
ELEMENT_CHOICES = ELEMENT_BOXES + (NO_ELEMENT,)
NO_ELEMENT_LABEL = gettext_lazy('None (XP or Prospecting mule)')
FOCUS_COLUMNS = (('balanced', 'vit', 'glasscannon', 'dam', 'heal', 'aprape', 'mprape', 'crit'),
                 ('res', 'wis', 'pp', 'pods', 'trap', 'summon', 'pushback', 'noncrit'))
FOCUS_LIMIT = 2

ELEMENT_DAMAGE = {'str': 'earthdam', 'int': 'firedam', 'cha': 'waterdam', 'agi': 'airdam'}
DAMAGE_STATS = ('pow', 'dam', 'neutdam') + tuple(ELEMENT_DAMAGE.values()) + (
    'cridam', 'perspedam', 'perweadam', 'permedam', 'perrandam')
SECOND_ELEMENT_SHARE = 0.5

Priority = namedtuple('Priority', 'key label aspects')

PRIORITIES = (
    Priority('balanced', gettext_lazy('No priority'), frozenset()),
    Priority('damage', pgettext_lazy('Priority', 'Damage'), frozenset({'glasscannon'})),
    Priority('defense', gettext_lazy('Defense'), frozenset({'vit', 'res'})),
    Priority('heals', pgettext_lazy('Priority', 'Heals'), frozenset({'heal'})),
)
PRIORITY_BY_KEY = {priority.key: priority for priority in PRIORITIES}
DEFAULT_PRIORITY = 'balanced'

PlayMode = namedtuple('PlayMode', 'key label boxes')

PLAY_MODES = (
    PlayMode('general', gettext_lazy('General (all content)'), frozenset()),
    PlayMode('pvm_solo', gettext_lazy('Solo PvM'), frozenset()),
    PlayMode('koli_1v1', gettext_lazy('Kolossium 1v1'), frozenset({'pvp', 'duel'})),
    PlayMode('koli_2v2', gettext_lazy('Kolossium 2v2'), frozenset({'pvp'})),
    PlayMode('koli_3v3', gettext_lazy('Kolossium 3v3'), frozenset({'pvp'})),
    PlayMode('aggression_1v1', gettext_lazy('Aggression 1v1'), frozenset({'pvp', 'duel'})),
    PlayMode('group_pvp', gettext_lazy('Group PvP (prisms, perceptors)'), frozenset({'pvp'})),
)
PLAY_MODE_BY_KEY = {mode.key: mode for mode in PLAY_MODES}
DEFAULT_PLAY_MODE = 'general'
MODE_OPTION_BOXES = frozenset({'pvp', 'duel'})

AP_FLOOR_MARK = 'ap_before_floor'
WEIGHTS_ONLY_OPTION = 'weights_only'

GUARD_DEFAULT_PERCENT = 10
GUARD_PERCENTS = (0, 5, 10, 15, 20)
GUARD_KIND = {'damage': 'effective_hp', 'defense': 'turn', 'heals': 'turn'}
PERCENT_RESIST_KEYS = ('neutresper', 'earthresper', 'fireresper', 'waterresper', 'airresper')
TURN_GUARD_ADV_MINS = {'str': ('powstr', 'damstr'), 'int': ('powint', 'damint'),
                       'cha': ('powcha', 'damcha'), 'agi': ('powagi', 'damagi')}
TURN_GUARD_EXACT = ('ap',)
ALWAYS_GUARDED = frozenset({'ap', 'mp', 'range'})
PRIORITY_PUSHES = {'damage': frozenset({'ch', 'cridam'})}

VERSION_PRESETS = {
    'dofus3': {'styles': ('solo_pvm', 'group_pvm', 'pvp', 'farm'),
               'option_boxes': ('pvp', 'duel'),
               'modes': ('general', 'pvm_solo', 'koli_1v1', 'koli_2v2', 'koli_3v3'),
               'box_modes': {'pvp': 'koli_3v3', 'duel': 'koli_1v1'}},
    'beta': {'styles': ('solo_pvm', 'group_pvm', 'pvp', 'farm'),
             'option_boxes': ('pvp', 'duel'),
             'modes': ('general', 'pvm_solo', 'koli_1v1', 'koli_2v2', 'koli_3v3'),
             'box_modes': {'pvp': 'koli_3v3', 'duel': 'koli_1v1'}},
    'dofus2': {'styles': ('solo_pvm', 'group_pvm', 'pvp', 'farm'),
               'option_boxes': ('pvp', 'duel'),
               'modes': ('general', 'pvm_solo', 'koli_1v1', 'koli_2v2', 'koli_3v3'),
               'box_modes': {'pvp': 'koli_3v3', 'duel': 'koli_1v1'}},
    'touch': {'styles': ('solo_pvm', 'group_pvm', 'pvp', 'farm'),
              'option_boxes': ('pvp', 'duel'),
              'modes': ('general', 'pvm_solo', 'koli_1v1', 'koli_3v3'),
              'box_modes': {'pvp': 'koli_3v3', 'duel': 'koli_1v1'}},
    'retro': {'styles': ('solo_pvm', 'group_pvm', 'pvp', 'farm'),
              'option_boxes': ('pvp', 'duel'),
              'modes': ('general', 'pvm_solo', 'aggression_1v1', 'group_pvp'),
              'box_modes': {'pvp': 'group_pvp', 'duel': 'aggression_1v1'}},
}
VERSION_PRESETS['touchbeta'] = VERSION_PRESETS['touch']
VERSION_PRESETS['retrobeta'] = VERSION_PRESETS['retro']


MULE_BOXES = frozenset({'wis', 'pp', 'pods'})


class Recipe(namedtuple('Recipe', 'key label focus priority mode guard_pct')):
    """What a preset chip fills in on the setup page, never an element."""

    @property
    def mule(self):
        return bool(self.focus) and set(self.focus) <= MULE_BOXES

    @property
    def group(self):
        return _GROUP_OF_RECIPE[self.key][0]

    @property
    def group_title(self):
        return _GROUP_OF_RECIPE[self.key][1]


def _recipe(key, label, focus=(), priority=DEFAULT_PRIORITY, mode=DEFAULT_PLAY_MODE,
            guard_pct=None):
    return Recipe(key, label, tuple(focus), priority, mode, guard_pct)


RECIPES = (
    _recipe('balanced', gettext_lazy('All-round')),
    _recipe('damage', gettext_lazy('Damage dealer'), priority='damage'),
    _recipe('glass_cannon', ASPECT_TO_NAME['glasscannon'], focus=('glasscannon',)),
    _recipe('tank', gettext_lazy('Tank'), priority='defense'),
    _recipe('healer', gettext_lazy('Healer'), priority='heals'),
    _recipe('critical', ASPECT_TO_NAME['crit'], focus=('crit',), priority='damage'),
    _recipe('fixed_damage', ASPECT_TO_NAME['dam'], focus=('dam',)),
    _recipe('no_crit', ASPECT_TO_NAME['noncrit'], focus=('noncrit',)),
    _recipe('ap_removal', ASPECT_TO_NAME['aprape'], focus=('aprape',)),
    _recipe('mp_removal', ASPECT_TO_NAME['mprape'], focus=('mprape',)),
    _recipe('pusher', gettext_lazy('Pusher'), focus=('pushback',)),
    _recipe('summoner', gettext_lazy('Summoner'), focus=('summon',)),
    _recipe('trapper', gettext_lazy('Trapper'), focus=('trap',)),
) + tuple(_recipe(mode.key, mode.label, mode=mode.key) for mode in PLAY_MODES if mode.boxes) + (
    _recipe('xp_mule', gettext_lazy('XP mule'), focus=('wis',)),
    _recipe('prospecting_mule', gettext_lazy('Prospecting mule'), focus=('pp',)),
    _recipe('farm', gettext_lazy('Farm'), focus=('wis', 'pp')),
    _recipe('pod_carrier', gettext_lazy('Pod carrier'), focus=('pods',)),
)

RECIPE_GROUPS = (
    ('roles', gettext_lazy('Roles'), ('balanced', 'damage', 'glass_cannon', 'tank', 'healer')),
    ('specialties', gettext_lazy('Specialties'),
     ('critical', 'fixed_damage', 'no_crit', 'ap_removal', 'mp_removal', 'pusher', 'summoner', 'trapper')),
    ('pvp', gettext_lazy('PvP'), tuple(mode.key for mode in PLAY_MODES if mode.boxes)),
    ('mules', gettext_lazy('Mules and farming'), ('xp_mule', 'prospecting_mule', 'farm', 'pod_carrier')),
)
_GROUP_OF_RECIPE = {key: (group, title) for group, title, keys in RECIPE_GROUPS for key in keys}


def _offers(recipe, game_version, entry):
    """Whether the setup page of the version shows every control the recipe sets."""
    focus_boxes_offered = {aspect for column in FOCUS_COLUMNS for aspect in column
                           if aspect not in inert_aspects(game_version)}
    modes_offered = entry.get('modes', (DEFAULT_PLAY_MODE,))
    return (set(recipe.focus) <= focus_boxes_offered
            and recipe.priority in PRIORITY_BY_KEY
            and recipe.mode in modes_offered)


for _version, _entry in VERSION_PRESETS.items():
    _entry['recipes'] = tuple(recipe for recipe in RECIPES if _offers(recipe, _version, _entry))


WAKFU_REGISTRY = 'fashionistapulp.wakfu_presets'
_wakfu_entry = None


def _wakfu_site_entry():
    """The Wakfu entry of the registry, or the KeyError of a version without presets."""
    global _wakfu_entry
    try:
        registry = importlib.import_module(WAKFU_REGISTRY)
    except ModuleNotFoundError as error:
        if error.name != WAKFU_REGISTRY:
            raise
        raise KeyError('wakfu') from None
    if _wakfu_entry is None or _wakfu_entry[0] is not registry:
        _wakfu_entry = (registry, registry.site_entry())
    return _wakfu_entry[1]


def version_presets(game_version):
    known = GAME_VERSIONS.get(game_version)
    if known is not None and not known.dofus:
        if game_version == 'wakfu':
            return _wakfu_site_entry()
        return VERSION_PRESETS[game_version]
    return VERSION_PRESETS.get(game_version, VERSION_PRESETS[DEFAULT_VERSION])


def setup_recipes(game_version):
    """The recipes the setup page of the version shows as preset chips, in display order."""
    return list(version_presets(game_version).get('recipes', ()))


def play_styles(game_version):
    """[(key, label)] the quick start offers on this version."""
    return [(key, STYLE_BY_KEY[key].label)
            for key in version_presets(game_version)['styles']]


def offered_style(style, game_version):
    """The style if this version offers it, else the default one."""
    if style in version_presets(game_version)['styles']:
        return style
    return DEFAULT_STYLE


def version_class(char_class, game_version):
    """The class a build gets on the version: its own, else the version's first class."""
    if char_class in CHARACTER_CLASSES and class_exists_in_version(char_class, game_version):
        return char_class
    return first_class_with_data(CHARACTER_CLASSES, game_version) or CHARACTER_CLASSES[0]


def default_element(char_class, game_version=None, level=None):
    """The class's element in the version's table at the nearest level, else the shared one. No door applies it."""
    return (version_element(char_class, game_version, level)
            or CLASS_DEFAULT_ELEMENT.get(char_class, FALLBACK_ELEMENT))


def element_choices():
    """[(key, label)] of the element question of the quick start and the Smart Build."""
    return ([(key, ASPECT_TO_NAME[key]) for key in ELEMENT_BOXES]
            + [(NO_ELEMENT, NO_ELEMENT_LABEL)])


def offered_element(element):
    """The element choice if it is one of the list, else None."""
    return element if element in ELEMENT_CHOICES else None


def element_aspects(element):
    """The aspects an element choice sets, none for NO_ELEMENT; ValueError for an unknown one."""
    if element in (None, NO_ELEMENT):
        return set()
    if element not in ELEMENT_BOXES:
        raise ValueError('not an element choice: %r' % (element,))
    return {element}


def style_aspects(style, element=None):
    preset = STYLE_BY_KEY.get(style)
    aspects = set(preset.aspects) if preset is not None else set()
    return aspects | element_aspects(element)


def setup_columns(game_version):
    """The four box columns of the setup page, the version's inert aspects included."""
    return ([list(ELEMENT_BOXES), list(version_presets(game_version)['option_boxes'])]
            + [list(column) for column in FOCUS_COLUMNS])


def setup_boxes(game_version):
    return {aspect for column in setup_columns(game_version) for aspect in column}


def focus_boxes(aspects):
    return {aspect for column in FOCUS_COLUMNS for aspect in column
            if aspect in aspects and aspect != 'balanced'}


def within_focus_limit(aspects):
    return len(focus_boxes(aspects)) <= FOCUS_LIMIT


def capped_focus(aspects, preferred=()):
    """At most FOCUS_LIMIT focus boxes: the preferred ones first, then column order."""
    focus = focus_boxes(aspects)
    order = [aspect for aspect in preferred if aspect in focus]
    order += [aspect for column in FOCUS_COLUMNS for aspect in column
              if aspect in focus and aspect not in order]
    return (set(aspects) - focus) | set(order[:FOCUS_LIMIT])


def priorities():
    return [(priority.key, priority.label) for priority in PRIORITIES]


def play_modes(game_version):
    """[(key, label)] the setup page offers on this version, the default mode first."""
    keys = version_presets(game_version).get('modes', (DEFAULT_PLAY_MODE,))
    return [(key, PLAY_MODE_BY_KEY[key].label) for key in keys]


def mode_boxes(game_version):
    """{mode: {option box: ticked}} for the modes of this version; the default mode leaves the boxes alone."""
    return {key: {} if key == DEFAULT_PLAY_MODE
            else {box: box in PLAY_MODE_BY_KEY[key].boxes for box in sorted(MODE_OPTION_BOXES)}
            for key, _label in play_modes(game_version)}


def option_column_modes(game_version):
    """[(key, label)] the Options column lists on this version; none ticked is the default mode."""
    return [(key, label) for key, label in play_modes(game_version) if key != DEFAULT_PLAY_MODE]


def option_box_labels(game_version):
    """{option box: label} in the modes' words: pvp is any PvP mode, duel the version's 1v1 one."""
    labels = {'pvp': gettext_lazy('PvP')}
    duel_mode = version_presets(game_version).get('box_modes', {}).get('duel')
    if duel_mode in PLAY_MODE_BY_KEY:
        labels['duel'] = PLAY_MODE_BY_KEY[duel_mode].label
    return labels


def shown_play_mode(aspects, play_mode, game_version):
    """The mode the Options column ticks: the stored one if its boxes match, else the one the boxes stand for."""
    offered = dict(play_modes(game_version))
    boxes = set(aspects) & set(version_presets(game_version).get('option_boxes', ()))
    mode = PLAY_MODE_BY_KEY.get(play_mode)
    if play_mode != DEFAULT_PLAY_MODE and play_mode in offered and set(mode.boxes) == boxes:
        return play_mode
    stands_for = version_presets(game_version).get('box_modes', {})
    for box in ('duel', 'pvp'):
        if box in boxes and stands_for.get(box) in offered:
            return stands_for[box]
    return DEFAULT_PLAY_MODE


def offered_priority(priority):
    return priority if priority in PRIORITY_BY_KEY else DEFAULT_PRIORITY


def offered_play_mode(play_mode, game_version):
    """The mode if this version offers it, else the default one."""
    if play_mode in dict(play_modes(game_version)):
        return play_mode
    return DEFAULT_PLAY_MODE


def stored_choices(char):
    """(priority, play mode) of a build; a missing or unknown one reads as the default."""
    options = read_char_blob(char.options, {}, 'options', char)
    game_version = getattr(char, 'game_version', None) or DEFAULT_VERSION
    return (offered_priority(options.get('priority')),
            offered_play_mode(options.get('play_mode'), game_version))


def plays_an_element(char):
    """Whether the build has an element box or weighs a damage stat; a mule's Chance only stands for Prospecting."""
    if get_elements(get_char_aspects(char)):
        return True
    weights = get_stats_weights(char, persist=False)
    return any((weights.get(key) or 0) > 0 for key in DAMAGE_STATS)


def weights_only_offered(game_version):
    """Whether a search of this version can add anything to the weights, which the box turns off."""
    from chardata.crit_curve import VERSIONS as CRIT_VERSIONS
    from chardata.fashion_action import prices_spell_modifiers
    from chardata.spell_modifiers import spell_modifier_table
    from chardata.weapon_terms import VERSIONS as WEAPON_HIT_VERSIONS
    return (game_version in WEAPON_HIT_VERSIONS or game_version in CRIT_VERSIONS
            or (prices_spell_modifiers() and bool(spell_modifier_table(game_version).get('items'))))


def weights_only(char):
    """Whether the search follows the weights alone; a build that never chose counts the best turn."""
    blob = getattr(char, 'options', None)
    return bool(blob) and read_char_blob(blob, {}, 'options', char).get(WEIGHTS_ONLY_OPTION) is True


def posted_weights_only(post, char):
    """The box of a setup form; a form without it keeps the build's own."""
    # An unticked box sends nothing; the hidden weights_only_choice says the box was there
    if post.get('weights_only_choice') is None:
        return weights_only(char)
    return post.get(WEIGHTS_ONLY_OPTION) is not None


def counts_damage(char):
    """Whether the build's solves and score count damage beyond its weights: it has an element and did not opt out."""
    return plays_an_element(char) and not weights_only(char)


def posted_choices(post, char):
    """(priority, play mode) of a setup form; a field it does not send keeps the build's own."""
    priority, play_mode = stored_choices(char)
    game_version = getattr(char, 'game_version', None) or DEFAULT_VERSION
    if post.get('priority') is not None:
        priority = offered_priority(post.get('priority'))
    if post.get('play_mode') is not None:
        play_mode = offered_play_mode(post.get('play_mode'), game_version)
    return priority, play_mode


def with_mode_boxes(aspects, play_mode):
    """The aspects with exactly the boxes the mode ticks; the default mode leaves them as they are."""
    mode = PLAY_MODE_BY_KEY.get(play_mode)
    if mode is None or play_mode == DEFAULT_PLAY_MODE:
        return set(aspects)
    return (set(aspects) - MODE_OPTION_BOXES) | set(mode.boxes)


def solved_aspects(aspects, priority):
    """The aspects the weights and minimums are computed from: the boxes plus the priority's."""
    return set(aspects) | PRIORITY_BY_KEY[offered_priority(priority)].aspects


def _guard_choice(guard_pct):
    if guard_pct is None:
        return {}
    guard_pct = offered_guard(guard_pct)
    return {'guard_pct': None if guard_pct == GUARD_DEFAULT_PERCENT else guard_pct}


def _weights_only_choice(chosen):
    return {} if chosen is None else {WEIGHTS_ONLY_OPTION: True if chosen else None}


def _stored_choices(priority, play_mode):
    return {'priority': None if priority == DEFAULT_PRIORITY else priority,
            'play_mode': None if play_mode == DEFAULT_PLAY_MODE else play_mode}


def recomputed_setup(char, aspects, priority=DEFAULT_PRIORITY, play_mode=DEFAULT_PLAY_MODE):
    """(boxes, weights, minimums) the preset gives at the build's class and level, whatever it stores."""
    boxes = with_mode_boxes(aspects, play_mode)
    solved = solved_aspects(boxes, priority)
    probe = Char(char_class=char.char_class, level=char.level, game_version=char.game_version,
                 aspects=pickle.dumps(solved))
    return boxes, get_standard_weights(probe), level_minimums(probe, solved)


def preset_minimums(char):
    """{stat name: minimum} the site writes for the build's class, level, boxes and priority."""
    priority, play_mode = stored_choices(char)
    solved = solved_aspects(with_mode_boxes(get_char_aspects(char), play_mode), priority)
    return level_minimums(Char(char_class=char.char_class, level=char.level,
                               game_version=char.game_version), solved)


def followed_minimums(char, written=None):
    """The names of the build's minimums still at written, the site's own."""
    written = preset_minimums(char) if written is None else written
    saved = read_char_blob(char.minimum_stats, {}, 'minimum_stats', char)
    followed = [name for name, value in written.items() if saved.get(name) == value]
    if followed and written['Range'] == 0 and 'Range' not in saved:
        followed.append('Range')
    return followed


def _move_minimums(char, written):
    preset = preset_minimums(char)
    moved = {name: preset[name] for name in followed_minimums(char, written)
             if preset[name] != written[name]}
    if moved:
        saved = read_char_blob(char.minimum_stats, {}, 'minimum_stats', char)
        char.minimum_stats = pickle.dumps(dict(saved, **moved))


def apply_edit_choices(char, aspects, priority=DEFAULT_PRIORITY, play_mode=DEFAULT_PLAY_MODE,
                       recompute=False, guard_pct=None, keep=False, weights_only=None, written=None):
    """Setup choices of the build details page: only recompute rewrites the weights, and minimums still at written follow the preset."""
    if written is None:
        written = preset_minimums(char)
    boxes = _store_edit_choices(char, aspects, priority, play_mode, recompute, guard_pct, keep,
                                weights_only)
    _move_minimums(char, written)
    return boxes


def _store_edit_choices(char, aspects, priority, play_mode, recompute, guard_pct, keep, weights_only):
    beside = dict(_guard_choice(guard_pct), **_weights_only_choice(weights_only))
    if keep and not recompute:
        boxes = with_mode_boxes(aspects, play_mode)
        set_char_aspects(char, boxes, False)
        set_setup_choices(char, dict(beside, **_stored_choices(priority, play_mode)))
        return boxes
    if not recompute:
        return apply_setup_choices(char, aspects, priority, play_mode, False, guard_pct=guard_pct,
                                   weights_only=weights_only)
    boxes, weights, _minimums = recomputed_setup(char, aspects, priority, play_mode)
    char.stats_weight = pickle.dumps(weights)
    set_char_aspects(char, boxes, False)
    set_setup_choices(char, dict(beside, **_stored_choices(priority, play_mode)))
    return boxes


def apply_setup_choices(char, aspects, priority=DEFAULT_PRIORITY, play_mode=DEFAULT_PLAY_MODE,
                        reset=True, set_minimums=True, guard_pct=None, weights_only=None):
    """Setup choices of the setup page; without a reset only the boxes, the safeguard and weights_only change."""
    beside = dict(_guard_choice(guard_pct), **_weights_only_choice(weights_only))
    if not reset:
        set_char_aspects(char, aspects, False)
        # Neither changes the weights
        set_setup_choices(char, beside)
        return set(aspects)
    boxes = with_mode_boxes(aspects, play_mode)
    solved = solved_aspects(boxes, priority)
    if solved != boxes:
        set_char_aspects(char, solved, True, set_minimums)
        set_char_aspects(char, boxes, False)
    else:
        set_char_aspects(char, boxes, True, set_minimums)
    set_setup_choices(char, dict(beside, **_stored_choices(priority, play_mode)))
    return boxes


def default_build_weights(char):
    """The weights the build's boxes and priority give, without saving them."""
    priority, _play_mode = stored_choices(char)
    if priority == DEFAULT_PRIORITY:
        return get_standard_weights(char)
    solved = solved_aspects(get_char_aspects(char), priority)
    return get_standard_weights(Char(
        char_class=char.char_class, level=char.level, game_version=char.game_version,
        aspects=pickle.dumps(solved)))


def reapply_build_weights(char):
    """smart_build.reapply_weights, counting the build's priority too."""
    char.stats_weight = pickle.dumps(default_build_weights(char))


def choices_line(char):
    """{'mode': label, 'priority': label} when the build has a non-default choice, else None."""
    priority, play_mode = stored_choices(char)
    if priority == DEFAULT_PRIORITY and play_mode == DEFAULT_PLAY_MODE:
        return None
    return {'mode': PLAY_MODE_BY_KEY[play_mode].label,
            'priority': PRIORITY_BY_KEY[priority].label}


def offered_guard(percent):
    """The safeguard percent if the setup page offers it, else the default."""
    try:
        percent = int(percent)
    except (TypeError, ValueError):
        return GUARD_DEFAULT_PERCENT
    return percent if percent in GUARD_PERCENTS else GUARD_DEFAULT_PERCENT


def stored_guard(char):
    return offered_guard(read_char_blob(char.options, {}, 'options', char).get('guard_pct'))


def posted_guard(post, char):
    """Safeguard percent of a setup form; a form without the field keeps the build's own."""
    if post.get('guard_pct') is None:
        return stored_guard(char)
    return offered_guard(post.get('guard_pct'))


def guard_plan(char):
    """(kind, percent) of the safeguard a solve of this build applies, None without a priority."""
    priority, _play_mode = stored_choices(char)
    if priority == DEFAULT_PRIORITY:
        return None
    return GUARD_KIND[priority], stored_guard(char)


def _standard_weights(char, aspects, table=True, ap_floor=True, vit_by_level=True):
    build = Char(char_class=char.char_class, level=char.level, game_version=char.game_version,
                 aspects=pickle.dumps(set(aspects)))
    weights = get_standard_weights(build, table=table, vit_by_level=vit_by_level)
    if not ap_floor and AP_FLOOR_MARK in weights:
        weights['ap'] = weights.pop(AP_FLOOR_MARK)
    build.stats_weight = pickle.dumps(weights)
    return get_stats_weights(build, persist=False)


def _weight_generations(char, weights, boxes, solved):
    """The (standard weights at boxes, at solved) of each engine generation, the likeliest one of the stored weights first."""
    marked = AP_FLOOR_MARK in weights
    for vit_by_level in ((True, False) if vit_follows_the_level(char) else (True,)):
        for ap_floor in (marked, not marked):
            for table in (True, False):
                yield (_standard_weights(char, boxes, table, ap_floor, vit_by_level),
                       _standard_weights(char, solved, table, ap_floor, vit_by_level))


def _distance(weights, given):
    """How many weights differ, then whether HP's does: no page edits it, so it tells the generation."""
    return (sum(1 for key, value in weights.items() if value != given.get(key)),
            weights.get('hp') != given.get('hp'))


def weights_untouched(char):
    """Whether the stored weights are those the build's boxes and priority gave, in any engine generation."""
    weights = get_stats_weights(char, persist=False)
    boxes = get_char_aspects(char)
    solved = solved_aspects(boxes, stored_choices(char)[0])
    return any(weights == given for _balanced, given in _weight_generations(char, weights, boxes, solved))


def weights_follow_a_preset(char):
    weights = get_stats_weights(char, persist=False)
    priority, play_mode = stored_choices(char)
    boxes = with_mode_boxes(get_char_aspects(char), play_mode)
    solved = solved_aspects(boxes, priority)
    return any(weights == preset for _balanced, preset in
               _weight_generations(char, weights, boxes, solved))


def move_priority_push(char, old_priority, old_boxes):
    """Swaps the old priority's push on the stored weights for the build's own."""
    stored = get_stats_weights(char, persist=False)
    weights = dict(stored)
    if old_priority != DEFAULT_PRIORITY:
        weights = balanced_weights(char, weights, old_priority, old_boxes, floored=False)
    priority, _play_mode = stored_choices(char)
    pushes = {}
    if priority != DEFAULT_PRIORITY:
        boxes = get_char_aspects(char)
        balanced, with_priority = min(
            _weight_generations(char, weights, boxes, solved_aspects(boxes, priority)),
            key=lambda pair: _distance(weights, pair[0]))
        pushes = {key: with_priority.get(key, 0) - balanced.get(key, 0) for key in weights}
    for key, value in weights.items():
        if not isinstance(value, (int, float)):
            continue
        push = pushes.get(key, 0)
        if value < 0 <= stored.get(key, 0):
            weights[key] = max(value + push, min(push, 0))
        elif push:
            weights[key] = value + push
    char.stats_weight = pickle.dumps(weights)


def balanced_weights(char, weights, priority=None, boxes=None, floored=True):
    """The build's weights less what its priority adds, so the player's own changes stay."""
    if priority is None:
        priority, _play_mode = stored_choices(char)
    if boxes is None:
        boxes = get_char_aspects(char)
    solved = solved_aspects(boxes, priority)
    variants = []
    # Weights of an older engine generation still count as untouched
    for balanced, with_priority in _weight_generations(char, weights, boxes, solved):
        if weights == with_priority:
            return balanced
        variants.append((balanced, with_priority))
    balanced, with_priority = min(variants, key=lambda pair: _distance(weights, pair[1]))
    shifted = {}
    for key, value in weights.items():
        if not isinstance(value, (int, float)):
            shifted[key] = value
            continue
        moved = value - (with_priority.get(key, 0) - balanced.get(key, 0))
        shifted[key] = max(moved, 0) if floored and value >= 0 else moved
    return shifted


def effective_hp(totals):
    """HP / (1 - mean of the five % resists / 100)."""
    mean = sum(totals.get(key, 0) for key in PERCENT_RESIST_KEYS) / 5.0
    return totals.get('hp', 0) / (1 - mean / 100.0)


def shown_effective_hp(totals):
    """effective_hp with each % resist stopped at the game's cap."""
    cap = percent_resist_cap(get_current_game_version())
    return effective_hp(dict(totals, **{key: min(totals.get(key, 0), cap) for key in PERCENT_RESIST_KEYS}))


def guard_reading(char, result, kind):
    """{'solution', 'totals', 'value'}: effective HP or the panel's best turn; 'solver_value' is that HP as the solver counts it."""
    from chardata.solution import get_solution_from_minimal
    solution = get_solution_from_minimal(char, pickle.loads(pickle.dumps(result)),
                                         refresh_base_stats=False)
    reading = {'solution': solution, 'totals': dict(solution.get_stats_total())}
    if kind == 'effective_hp':
        reading['value'] = shown_effective_hp(reading['totals'])
        reading['solver_value'] = effective_hp(reading['totals'])
    else:
        reading['value'] = _panel_turn(char, solution)
    return reading


def cross_reading(char, reading, kind):
    """The other safeguard's measure: the best turn for effective_hp, effective HP for turn."""
    if kind == 'effective_hp':
        return _panel_turn(char, reading['solution'])
    return shown_effective_hp(reading['totals'])


def _panel_turn(char, solution, count_reach=False):
    from chardata.spells_view import _best_combo
    try:
        combo = _best_combo(char, solution, char.game_version or DEFAULT_VERSION,
                            note_without_buffs=False, count_reach=count_reach)
    except Exception:
        logger.exception('could not read the best turn of a guarded solve (char %s)', char.id)
        return None
    return combo['total'] if combo else None


def _kept_share(value, share):
    """The least whole value keeping share of value, never above value; at or below zero, value itself."""
    if value <= 0:
        return value
    return min(value, math.ceil(round(share * value, 6)))


def _at_least(current, value):
    return max(current, value) if isinstance(current, (int, float)) else value


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def guarded_stats(char, balanced):
    """Stat keys the balanced weights value and the priority does not push, plus AP, MP and Range unless weighed below zero."""
    priority, _play_mode = stored_choices(char)
    boxes = get_char_aspects(char)
    plain = _standard_weights(char, boxes, table=False)
    raised = _standard_weights(char, solved_aspects(boxes, priority), table=False)
    pushed = {key for key, value in raised.items()
              if _is_number(value) and value > (plain.get(key) if _is_number(plain.get(key)) else 0)}
    pushed = (pushed | PRIORITY_PUSHES.get(priority, frozenset())) - ALWAYS_GUARDED
    structure = get_structure()
    guarded = []
    for key in set(balanced) | ALWAYS_GUARDED:
        value = balanced.get(key, 0)
        if (not _is_number(value) or key in pushed
                or structure.get_stat_by_key(key) is None):
            continue
        if value > 0 or (key in ALWAYS_GUARDED and value == 0):
            guarded.append(key)
    return sorted(guarded)


def stat_floors(kind, percent, totals, keys):
    """{stat key: least total} the priority solve must keep of the balanced one."""
    share = (100 - percent) / 100.0
    floors = {key: _kept_share(totals.get(key, 0), share) for key in keys}
    if kind == 'turn':
        for key in TURN_GUARD_EXACT:
            floors[key] = max(floors.get(key, 0), int(totals.get(key, 0)))
    return floors


def guard_minimums(minimums, kind, percent, reading, aspects, floors=None):
    """A copy of the build's minimums with the safeguard's floors taken from the balanced solve."""
    share = (100 - percent) / 100.0
    guarded = dict(minimums)
    structure = get_structure()
    for key, floor in (floors or {}).items():
        name = structure.get_stat_by_key(key).name
        guarded[name] = _at_least(guarded.get(name), floor)
    if kind == 'effective_hp':
        if reading.get('value'):
            guarded[EFFECTIVE_HP_MINIMUM] = share * reading.get('solver_value', reading['value'])
        return guarded
    totals = reading['totals']
    adv_mins = dict(guarded.get('adv_mins') or {})
    by_key = {entry['key']: entry for entry in structure.get_adv_mins()}
    for element in get_elements(aspects):
        for key in TURN_GUARD_ADV_MINS[element]:
            entry = by_key[key]
            value = sum(totals.get(structure.get_stat_by_name(name).key, 0)
                        for name in entry['stats'])
            adv_mins[entry['name']] = _at_least(adv_mins.get(entry['name']),
                                                _kept_share(value, share))
    guarded['adv_mins'] = adv_mins
    return guarded


def short_of_floors(floors, totals):
    """The floored stat keys a set's totals fall below."""
    return [key for key in sorted(floors) if totals.get(key, 0) < floors[key]]


def guard_facts(minimal_solution_blob):
    """The safeguard facts a solve recorded, or None."""
    if not minimal_solution_blob:
        return None
    try:
        facts = getattr(pickle.loads(minimal_solution_blob), 'guard', None)
    except Exception:
        return None
    return facts if isinstance(facts, dict) else None


def guard_line(facts):
    """The build page's sentences on the safeguard a solve applied, or None."""
    if not facts:
        return None
    sentences = [sentence for sentence in (_guard_sentence(facts), _trailing_sentence(facts))
                 if sentence]
    return ' '.join(sentences) or None


def _guard_sentence(facts):
    if 'floors' not in facts:
        return _single_quantity_guard_sentence(facts)
    share = 100 - facts['percent']
    if facts.get('balanced_out_of_time'):
        return gettext('Safeguard not applied: the solver ran out of time on the balanced '
                       'build it compares with, so this set does without it.')
    if facts.get('no_reference'):
        return gettext('Safeguard not applied: the solver found no balanced set to compare '
                       'with.')
    if facts.get('out_of_time'):
        return gettext('Safeguard: the solver ran out of time before it found a set for the '
                       'priority, so this is the balanced build.')
    if facts.get('fallback'):
        return gettext('Safeguard not applied: the solver found no set keeping %(share)s%% of '
                       'AP, MP, Range and every other stat with a weight that the priority '
                       'does not aim for, so this set does without it.') % {'share': share}
    structure = get_structure()
    short = [localized_stat_name(structure.get_stat_by_key(key).name)
             for key in facts.get('short') or () if structure.get_stat_by_key(key) is not None]
    if short:
        sentence = gettext('Safeguard: AP, MP, Range and every other stat with a weight that '
                           'the priority does not aim for kept at least %(share)s%% of their '
                           'value in the balanced build, except '
                           '%(stats)s.') % {'share': share, 'stats': ', '.join(short)}
    else:
        sentence = gettext('Safeguard: AP, MP, Range and every other stat with a weight that '
                           'the priority does not aim for kept at least %(share)s%% of their '
                           'value in the balanced build.') % {'share': share}
    return ' '.join(part for part in (sentence, _measure_sentence(facts, share)) if part)


def _figure(value):
    return number_format(int(round(value)), force_grouping=True)


def _measure_sentence(facts, share):
    """What the priority set holds of the quantity its kind reports, next to the balanced build's."""
    balanced, kept = facts.get('balanced'), facts.get('kept')
    if not balanced or balanced <= 0 or kept is None:
        return None
    values = {'share': share, 'balanced': _figure(balanced), 'kept': _figure(kept)}
    if facts['kind'] != 'effective_hp':
        return gettext('Best turn: %(kept)s, against %(balanced)s for the balanced '
                       'build.') % values
    if kept >= share / 100.0 * balanced - 0.5:
        return gettext('Effective HP: %(kept)s, against %(balanced)s for the balanced '
                       'build.') % values
    values['reached'] = int(100 * kept / balanced)
    return gettext('Effective HP at %(reached)s%% of the balanced build (%(kept)s of '
                   '%(balanced)s), short of the %(share)s%% aimed for.') % values


def _single_quantity_guard_sentence(facts):
    """For solutions whose safeguard covers one quantity only."""
    share = 100 - facts['percent']
    if facts.get('no_reference'):
        return gettext('Safeguard not applied: the solver found no balanced set to compare '
                       'with.')
    if facts.get('no_turn'):
        return gettext("Safeguard not applied: the balanced build's best turn could not be "
                       "computed.")
    if facts.get('out_of_time'):
        return gettext('Safeguard: the solver ran out of time before it found a set for the '
                       'priority, so this is the balanced build.')
    balanced, kept = facts.get('balanced'), facts.get('kept')
    if not balanced or balanced <= 0:
        return None
    values = {'share': share, 'balanced': _figure(balanced)}
    hp = facts['kind'] == 'effective_hp'
    if facts.get('fallback'):
        if hp:
            return gettext("Safeguard not applied: the solver found no set keeping %(share)s%% "
                           "of the balanced build's effective HP (%(balanced)s), so this set "
                           "does without it.") % values
        return gettext("Safeguard not applied: the solver found no set keeping %(share)s%% of "
                       "the balanced build's best turn (%(balanced)s), so this set does "
                       "without it.") % values
    if kept is None:
        return None
    values['kept'] = _figure(kept)
    if kept >= share / 100.0 * balanced - 0.5:
        if hp:
            return gettext('Safeguard: effective HP at least %(share)s%% of the balanced build '
                           '(%(kept)s of %(balanced)s).') % values
        return gettext('Safeguard: best turn at least %(share)s%% of the balanced build '
                       '(%(kept)s of %(balanced)s).') % values
    values['reached'] = int(100 * kept / balanced)
    if hp:
        return gettext('Safeguard: effective HP at %(reached)s%% of the balanced build '
                       '(%(kept)s of %(balanced)s), short of the %(share)s%% aimed for.') % values
    return gettext('Safeguard: best turn at %(reached)s%% of the balanced build '
                   '(%(kept)s of %(balanced)s), short of the %(share)s%% aimed for.') % values


def _trailing_sentence(facts):
    """Said when the set is behind the balanced build on both effective HP and best turn."""
    values = [facts.get(key) for key in ('kept', 'balanced', 'other_kept', 'other_balanced')]
    if any(value is None for value in values):
        return None
    kept, balanced, other_kept, other_balanced = (int(round(value)) for value in values)
    if kept >= balanced or other_kept >= other_balanced:
        return None
    if facts['kind'] == 'effective_hp':
        turn, hp = (other_kept, other_balanced), (kept, balanced)
    else:
        turn, hp = (kept, balanced), (other_kept, other_balanced)
    return gettext('This set trails the balanced build on both counts: best turn %(turn)s '
                   'against %(balanced_turn)s, effective HP %(hp)s against '
                   '%(balanced_hp)s.') % {
                       'turn': _figure(turn[0]), 'balanced_turn': _figure(turn[1]),
                       'hp': _figure(hp[0]), 'balanced_hp': _figure(hp[1])}


def element_stat_points(char_class, level, game_version):
    """{element: {stat key: characteristic points per point}}, as the build weights price them."""
    points = {}
    for element, damage in ELEMENT_DAMAGE.items():
        weights = get_standard_weights(Char(char_class=char_class, level=level,
                                            game_version=game_version,
                                            aspects=pickle.dumps({element})))
        points[element] = {element: 1}
        for stat in (damage, 'neutdam') if element == 'str' else (damage,):
            points[element][stat] = weights.get(stat, 0) / weights[element]
    return points


def strong_elements(points):
    """Top two elements with SECOND_ELEMENT_SHARE of the main one's points; all four make omni."""
    ranked = sorted(ELEMENT_DAMAGE, key=lambda element: points.get(element, 0), reverse=True)
    main = points.get(ranked[0], 0)
    if main <= 0:
        return set()
    strong = [element for element in ranked
              if points.get(element, 0) >= SECOND_ELEMENT_SHARE * main]
    if len(strong) == len(ranked):
        return set(strong) | {'omni'}
    return set(strong[:2])


def gear_elements(structure, item_ids, char_class, level, game_version, overrides=None):
    """The strong_elements of the stats the gear gives."""
    counted = {element: [(structure.stat_dict_key[key].id, weight)
                         for key, weight in stats.items() if key in structure.stat_dict_key]
               for element, stats in element_stat_points(char_class, level,
                                                         game_version).items()}
    points = dict.fromkeys(counted, 0)
    for item_id in item_ids:
        item = structure.get_item_by_id(item_id)
        if item is None:
            continue
        values = dict(item.stats or ())
        values.update((overrides or {}).get(item_id) or {})
        for element, stats in counted.items():
            points[element] += sum(weight * values.get(stat_id, 0)
                                   for stat_id, weight in stats)
    return strong_elements(points)
