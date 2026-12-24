# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The fields a browser posts from the Wakfu creation page, for the tests."""

from fashionistapulp.wakfu_slots import RARITIES


def wakfu_form(**changes):
    """A valid damage build; a field given as None is left out of the post."""
    form = {
        'charname': '', 'project': '', 'level': '110', 'class': '8', 'role': 'damage',
        'reach': 'melee', 'target': 'single', 'element': ['fire'], 'content': 'pvm',
        'movement': '0', 'budget': 'maximum',
        'rarity': [str(number) for number in RARITIES if number], 'min_item_level': '',
        'aptitudes': 'solve', 'runes': 'on', 'rune_tier': '', 'sublimations': 'on',
        'passives': 'on', 'pet_level': '', 'mount_level': '', 'wakfu_gauge': '0',
        'stasis_gauge': '0', 'nation': '0', 'citizenship': '0', 'company_rank': '0',
    }
    form.update(changes)
    return {name: value for name, value in form.items() if value is not None}
