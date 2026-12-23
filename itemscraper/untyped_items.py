"""The items a client ships without a type name: dodugo files them with the equipment, whatever they are."""

import json
import os

NON_EQUIPMENT_PAGES = ('consumables', 'quest_items', 'resources', 'cosmetics')


def live_non_equipment_ids(directory):
    """Ankama ids the live client files outside the equipment, from its all_*_en.json pages; a page that is not there is said."""
    ids = set()
    for page in NON_EQUIPMENT_PAGES:
        path = os.path.join(directory, 'all_%s_en.json' % page)
        if not os.path.exists(path):
            print('WARNING: %s is missing, an untyped item it lists stays with the equipment'
                  % os.path.basename(path))
            continue
        with open(path, encoding='utf-8') as page_file:
            ids.update(item['ankama_id'] for item in json.load(page_file)['items'])
    return ids


def split_misfiled(items, non_equipment_ids):
    """(items to keep, items without a type name that the live client files outside the equipment)."""
    kept, misfiled = [], []
    for item in items:
        untyped = not (item.get('type') or {}).get('name')
        (misfiled if untyped and item.get('ankama_id') in non_equipment_ids else kept).append(item)
    return kept, misfiled
