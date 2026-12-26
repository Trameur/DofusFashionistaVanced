"""Class availability by game version."""

from chardata.spell_reference import get_spell_reference
from fashionistapulp.dofus_constants import CHARACTER_CLASSES


def _classes_without_spells(game_version, classes=CHARACTER_CLASSES):
    return set(classes) - set(get_spell_reference(game_version))


CLASSES_NOT_IN_VERSION = {
    'dofus3': _classes_without_spells('dofus3', {'Bellaphone'}),
    'beta': set(),
    'dofus2': {'Forgelance', 'Bellaphone'},
    # Dofus Retro has only the original 12 classes.
    'retro': {'Forgelance', 'Bellaphone', 'Eliotrope', 'Huppermage', 'Ouginak',
              'Masqueraider', 'Foggernaut', 'Rogue'},
    # Touch lists classes present in its spell files.
    'touch': _classes_without_spells('touch'),
    'touchbeta': _classes_without_spells('touchbeta'),
    'retrobeta': {'Forgelance', 'Bellaphone', 'Eliotrope', 'Huppermage', 'Ouginak',
                  'Masqueraider', 'Foggernaut', 'Rogue'},
}


def filter_classes_for_version(classes, game_version):
    excluded = CLASSES_NOT_IN_VERSION.get(game_version, set())
    if not excluded:
        return list(classes)
    return [c for c in classes if c not in excluded]


def class_exists_in_version(char_class, game_version):
    return char_class not in CLASSES_NOT_IN_VERSION.get(game_version, set())


CLASSES_AWAITING_DATA = {
    'dofus3': set(),
    'beta': set(),
    'dofus2': set(),
    'touch': set(),
    'retro': set(),
}
CLASSES_AWAITING_DATA['touchbeta'] = CLASSES_AWAITING_DATA['touch']
CLASSES_AWAITING_DATA['retrobeta'] = CLASSES_AWAITING_DATA['retro']


def classes_with_data(classes, game_version):
    waiting = CLASSES_AWAITING_DATA.get(game_version, set())
    return [c for c in filter_classes_for_version(classes, game_version) if c not in waiting]


def first_class_with_data(classes, game_version):
    found = classes_with_data(classes, game_version)
    return found[0] if found else None
