#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write gear_covers.json: the nodes each worn skin hides on each class.

The client's SkinSlotsRulesDataRoot lists, per skin, families of nodes with a
mask, for a head, a breed and gender, a breed or everyone. Only the closest
list counts. Bit 0 of a mask clear hides the family in every direction, set it
keeps the directions of the bits above it.

    python itemscraper/store_gear_covers.py path/to/data_assets_skinslotsrulesdataroot.asset.bundle
"""
from __future__ import annotations

import argparse
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'fashionsite', 'chardata', 'data')
DIRECTIONS = '01256'
# The client's OptionalSlots enum, by value.
FAMILIES = ('Bandeau_', 'BandeauB_', 'Barbe_', 'Chapeau_', 'ChapeauB_', 'cheveux_', 'Custo_',
            'Oreille_d_', 'Oreille_g_', 'Oreille_', 'Oreille_b_', 'Masque_', 'MasqueB_',
            'NatteHaute_', 'Patte_d_', 'Patte_g_', 'Natte_', 'NatteB_', 'Patte_0', 'Natte_Basse_',
            'Frange_', 'Tete_OL_')
# SkinSlotRuleType
EVERYONE, BREED, BREED_AND_GENDER, HEAD = range(4)


def read_rules(path):
    """Skin number -> its lists of rules."""
    import UnityPy
    UnityPy.config.FALLBACK_UNITY_VERSION = '2022.3.0f1'
    for obj in UnityPy.load(path).objects:
        if obj.type.name != 'MonoBehaviour':
            continue
        tree = obj.read_typetree()
        if 'objectsById' in tree and 'references' in tree:
            held = {entry['rid']: entry['data'] for entry in tree['references']['RefIds']}
            return {key: held[value['rid']]['slotRulesList'] for key, value in zip(
                tree['objectsById']['m_keys'], tree['objectsById']['m_values'])}
    raise ValueError('%s holds no skin slot rules' % path)


def hidden_families(lists, breed, gender, head):
    """Family -> the directions it is hidden in, for one class."""
    found = {(rule['slotRuleType'], rule['slotRuleInfo'] if rule['slotRuleType'] else 0): rule
             for rule in lists}
    closest = next((found[key] for key in (
        (HEAD, head), (BREED_AND_GENDER, breed * 2 + gender), (BREED, breed), (EVERYONE, 0))
        if key in found), None)
    out = {}
    for slot in closest['slotsRules'] if closest else ():
        kept = slot['mask'] >> 1 if slot['mask'] & 1 else 0
        directions = ''.join(name for bit, name in enumerate(DIRECTIONS) if not kept >> bit & 1)
        if directions:
            out[FAMILIES[slot['id']]] = directions
    return out


def gear_covers(rules, looks):
    covers, skins = [], {}
    for skin, lists in sorted(rules.items()):
        chosen = {}
        for look, entry in looks.items():
            breed, gender = (int(part) for part in look.split('-'))
            hidden = hidden_families(lists, breed, gender, entry['head'])
            if hidden not in covers:
                covers.append(hidden)
            chosen[look] = covers.index(hidden)
        usual = max(sorted(set(chosen.values())), key=list(chosen.values()).count)
        rows = {look: index for look, index in chosen.items() if index != usual}
        if rows or covers[usual]:
            skins[str(skin)] = dict({'': usual}, **rows)
    return {'covers': covers, 'skins': skins}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle')
    args = parser.parse_args()
    with open(os.path.join(DATA, 'breed_looks.json'), encoding='utf-8') as handle:
        looks = json.load(handle)
    covers = gear_covers(read_rules(args.bundle), looks)
    with open(os.path.join(DATA, 'gear_covers.json'), 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(covers, handle, separators=(',', ':'), sort_keys=True)
        handle.write('\n')
    print('%d skins, %d covers' % (len(covers['skins']), len(covers['covers'])))


if __name__ == '__main__':
    main()
