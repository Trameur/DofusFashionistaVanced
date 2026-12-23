# -*- coding: utf-8 -*-
# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The item ids the site gives itself, and the old ones saved builds still hold."""

# Synthesized rows: fixed ids, far above anything the scrapers hand out
GELANO_IDS = {'Gelano (#1)': 990000001, 'Gelano (#2)': 990000011}

# Maxed pet variants start at these ids (itemscraper/store_*_pet_bonuses.py)
PET_VARIANT_ID_BASE = {'dofus3': None, 'beta': None, 'dofus2': None,
                       'retro': 10_000_000, 'touch': 200_000_000}
PET_VARIANT_ID_BASE['touchbeta'] = PET_VARIANT_ID_BASE['touch']
PET_VARIANT_ID_BASE['retrobeta'] = PET_VARIANT_ID_BASE['retro']

# Old Gelano ids (max(item id) + 1), still used by saved builds
GELANO_DEPLOYED_IDS = {
    'dofus3': {200014167: 'Gelano (#1)'},
    'beta': {200014167: 'Gelano (#1)'},
    'dofus2': {1029457: 'Gelano (#1)'},
    'touch': {200000228: 'Gelano (#1)'},
    'retro': {10000087: 'Gelano (#1)'},
}
GELANO_DEPLOYED_IDS['touchbeta'] = GELANO_DEPLOYED_IDS['touch']
GELANO_DEPLOYED_IDS['retrobeta'] = GELANO_DEPLOYED_IDS['retro']


def reserved_item_ids(game_version):
    """Ids no stored item may take: the Gelano rows (each with its Touch row, one above) and its retired ids."""
    own = {number + step for number in GELANO_IDS.values() for step in (0, 1)}
    return own | set(GELANO_DEPLOYED_IDS.get(game_version, {}))
