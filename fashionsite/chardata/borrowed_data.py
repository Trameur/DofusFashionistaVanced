# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a beta takes from its live game because no source describes the beta, see update_data_touch.py and update_data_retro.py."""

from fashionistapulp.game_versions import main_of

PETS, MOUNTS, DROPS, MONSTERS = 'pets', 'mounts', 'drops', 'monsters'

BORROWERS = {
    PETS: ('touchbeta', 'retrobeta'),
    MOUNTS: ('touchbeta',),
    DROPS: ('retrobeta',),
    MONSTERS: ('retrobeta',),
}


def lender(game_version, kind):
    """The live version this kind of data comes from, or None when the version has its own."""
    return main_of(game_version) if game_version in BORROWERS[kind] else None
