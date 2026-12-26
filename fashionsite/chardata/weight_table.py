# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Version-specific optimizer weights from weight_tables/<version>.json."""
import hashlib
import json
import logging
import math
import os
from contextlib import contextmanager
from types import SimpleNamespace

from chardata.version_compat import filter_classes_for_version
from fashionistapulp.dofus_constants import CHARACTER_CLASSES, DAMAGE_TYPES, MAIN_STATS

logger = logging.getLogger(__name__)

GRID_CLASSES = filter_classes_for_version(CHARACTER_CLASSES, 'dofus3')
# The engine supplies weights for classes without shipped table entries.
UNTUNED_CLASSES = ()
TUNED_CLASSES = [char_class for char_class in GRID_CLASSES if char_class not in UNTUNED_CLASSES]

DIRECTORY = os.path.join(os.path.dirname(__file__), 'weight_tables')
VERSIONS = ('dofus3',)
GRID_LEVEL = 200
BANDS = (str(GRID_LEVEL),)
ELEMENT_COUNTS = (1, 2)
SEPARATOR = '+'
SCENARIOS = ('plain', 'glasscannon', 'tank')
SCENARIO_ASPECTS = {'plain': frozenset(), 'glasscannon': frozenset({'glasscannon'}),
                    'tank': frozenset({'vit', 'res'})}
NEUTRAL_ASPECTS = frozenset(MAIN_STATS) | {'omni', 'balanced'}

DAMAGE_STATS = ('dam', 'neutdam', 'earthdam', 'firedam', 'waterdam', 'airdam')
RESIST_STATS = tuple('%sresper' % kind for kind in DAMAGE_TYPES)
TABLE_STATS = (('pow',) + DAMAGE_STATS + ('perspedam', 'perweadam', 'ap', 'hp', 'vit') + RESIST_STATS)
# A duo's characteristic shares sum to the number of elements.
SHARE_STATS = tuple(MAIN_STATS)

_CACHE = {}
_OVERRIDES = {}
_DIGESTS = {}


def element_key(elements):
    """Join element keys in MAIN_STATS order with '+'."""
    return SEPARATOR.join(element for element in MAIN_STATS if element in elements)


def grid_element_sets():
    """Return one- and two-element sets in MAIN_STATS order."""
    singles = [(element,) for element in MAIN_STATS]
    pairs = [(first, second) for index, first in enumerate(MAIN_STATS) for second in MAIN_STATS[index + 1:]]
    return singles + pairs


def weight_scenario(aspects, game_version):
    """Return the scenario for the build's aspects, or None if absent from the table."""
    if game_version not in VERSIONS:
        return None
    others = frozenset(aspects) - NEUTRAL_ASPECTS
    for scenario in SCENARIOS:
        if others == SCENARIO_ASPECTS[scenario]:
            return scenario
    return None


def level_band(level):
    """Return the level band, or None outside the grid."""
    return str(GRID_LEVEL) if level == GRID_LEVEL else None


def load_weight_table(game_version):
    """Use the version's override or table file, or return an empty dict."""
    if game_version in _OVERRIDES:
        return _OVERRIDES[game_version]
    if not game_version or not game_version.isalnum():
        return {}
    if game_version not in _CACHE:
        path = os.path.join(DIRECTORY, '%s.json' % game_version)
        try:
            with open(path, encoding='utf-8') as handle:
                _CACHE[game_version] = json.load(handle)
        except (IOError, OSError, ValueError):
            _CACHE[game_version] = {}
    return _CACHE[game_version]


@contextmanager
def override_weight_table(game_version, table):
    """Use the supplied table for this block. None disables the table."""
    missing = object()
    previous = _OVERRIDES.get(game_version, missing)
    _OVERRIDES[game_version] = table or {}
    try:
        yield
    finally:
        if previous is missing:
            del _OVERRIDES[game_version]
        else:
            _OVERRIDES[game_version] = previous


def table_cell(char_class, aspects, level, game_version):
    """Return the shipped weight cell or None for engine weights."""
    scenario = weight_scenario(aspects, game_version)
    band = level_band(level)
    if scenario is None or band is None:
        return None
    from chardata.smart_build import get_elements
    elements = get_elements(aspects)
    if len(elements) not in ELEMENT_COUNTS:
        return None
    table = load_weight_table(game_version)
    if not table:
        return None
    key = element_key(elements)
    cell = ((((table.get('cells') or {}).get(char_class) or {}).get(key) or {}).get(scenario) or {}).get(band)
    if not cell or cell.get('status') != 'shipped':
        logger.info('no weight cell for %s %s %s %s on %s: the engine weighs it', char_class, key, scenario, band,
                    game_version)
        return None
    return cell


def apply_weight_table(w, char, aspects, unit, tuning):
    """Apply the cell ratios times unit and return the keys that were updated."""
    game_version = getattr(char, 'game_version', None) or 'dofus3'
    cell = table_cell(char.char_class, aspects, char.level, game_version)
    if cell is None or not unit:
        return []
    written = []
    zeroed = tuning.get('zero_stats', ())
    for stat, entry in (cell.get('ratios') or {}).items():
        if stat not in TABLE_STATS + SHARE_STATS or stat not in w or stat in zeroed or entry.get('weak'):
            continue
        value = entry.get('value')
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            continue
        w[stat] = value * unit
        written.append(stat)
    return written


def engine_weights(char_class, elements, scenario, game_version, level=GRID_LEVEL):
    """Return the engine's weights for a grid build without table weights."""
    from chardata.smart_build import _set_weights
    char = SimpleNamespace(char_class=char_class, level=level, game_version=game_version)
    return _set_weights(char, set(elements) | SCENARIO_ASPECTS[scenario], apply=False, table=False)


def unit_of(elements, scenario):
    """Return the base weight of one played characteristic."""
    from chardata.smart_build import ENGINE_PARAMS
    factor = ENGINE_PARAMS['attack_factor'][len(elements)]
    if scenario == 'glasscannon':
        factor *= ENGINE_PARAMS['glasscannon_attack']
    return factor * ENGINE_PARAMS['b']


def engine_ratios(char_class, elements, scenario, game_version):
    """Return {stat: engine weight / unit}, including equal shares for a duo."""
    weights = engine_weights(char_class, elements, scenario, game_version)
    unit = float(unit_of(elements, scenario))
    ratios = {stat: weights[stat] / unit for stat in TABLE_STATS}
    if len(elements) == 2:
        ratios.update({element: 1.0 for element in elements})
    return ratios


def engine_digest(game_version, classes=None):
    """Hash the grid's engine weights and ENGINE_PARAMS."""
    from chardata.smart_build import ENGINE_PARAMS
    classes = tuple(GRID_CLASSES if classes is None else classes)
    if (game_version, classes) not in _DIGESTS:
        _DIGESTS[(game_version, classes)] = _compute_engine_digest(game_version, ENGINE_PARAMS, classes)
    return _DIGESTS[(game_version, classes)]


def _compute_engine_digest(game_version, engine_params, classes=None):
    digest = hashlib.sha1()
    digest.update(json.dumps(engine_params, sort_keys=True, default=list).encode('utf-8'))
    for char_class in (GRID_CLASSES if classes is None else classes):
        for elements in grid_element_sets():
            for scenario in SCENARIOS:
                weights = engine_weights(char_class, elements, scenario, game_version)
                digest.update(json.dumps([char_class, element_key(elements), scenario, sorted(weights.items())],
                                         default=repr).encode('utf-8'))
    return digest.hexdigest()


def cell_table(char_class, elements, scenario, ratios, band=BANDS[0]):
    entries = {stat: {'value': value, 'weak': False} for stat, value in (ratios or {}).items()}
    cell = {'status': 'shipped', 'ratios': entries}
    return {'cells': {char_class: {element_key(elements): {scenario: {band: cell}}}}}
