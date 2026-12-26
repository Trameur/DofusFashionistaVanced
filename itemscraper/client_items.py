"""The MAPPED_* files that release_items reads, made from the raw tables of a Dofus 3, Beta or Dofus 2 version."""
from __future__ import annotations

import json
import re

import item_criteria
import item_effect_texts

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
SPELL_TEXT_ACTION = 1175
TITLE_ACTION = 724
SPECIAL_NAME = '-special spell-'
SPELL_CATEGORY = 3
UNLISTED_CATEGORY = 4
COSMETIC_CATEGORY = 5
# The ids the item pages know the mounts by
MOUNT_ITEM_TYPES = {331: 247, 332: 242, 333: 245}
WEAPON_FIELDS = ('criticalHitProbability', 'criticalHitBonus', 'maxCastPerTurn', 'apCost', 'minRange', 'range')
CONDITION_CHARACTERISTICS = {'CP': 1, 'CS': 10, 'CV': 11, 'CW': 12, 'CC': 13, 'CA': 14, 'CI': 15, 'CM': 23}
MINUS = '-\u2013'
RANGE = re.compile(r'\{\{?~1~2([^{}]*)\}\}?#2')
NUMBERS = re.compile(r'[+%s]?#1\{\{?~1~2[^{}]*\}\}?#2|[+%s]#1' % (MINUS, MINUS))
TAKEN = re.compile(r'[%s]#1' % MINUS)
MARKUP = re.compile(r'\{\{?[^{}]*\}\}?')
SLOT = re.compile(r' ?#\d?')
SHOWN = re.compile(r'[^\W\d_]|/')


def _read(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def _table(raw_dir, name, field='id'):
    return item_effect_texts._records(_read(raw_dir / name), name, field)


def effect_name(template):
    """What an effect is called once its numbers are out: '-#1{{~1~2 to -}}#2% Critical' is '% Critical'."""
    name = item_effect_texts.agree(NUMBERS.sub('', template), False)
    name = SLOT.sub('', MARKUP.sub('', name))
    return ' '.join(name.split()).removeprefix('+').strip()


def is_listed(template):
    return template == '#1' or bool(SHOWN.search(effect_name(template)))


def effect_numbers(effect, taken):
    """(minimum, maximum, unused): unused is -1 without a maximum, -2 without any number."""
    low, high = effect.get('diceNum', 0), effect.get('diceSide', 0)
    if not low and high and effect.get('value'):
        low, high = high, 0
    if not low and (not high or not taken):
        return 0, 0, -2
    if not high:
        return -low if taken else low, 0, -1
    if taken:
        return (-high, -low, 0) if low else (0, -high, 0)
    return low, high, 0


def sentence(template, numbers, plural):
    """An effect's line, its numbers in and its words agreed with them."""
    low, high = numbers.get(1), numbers.get(2)
    text = RANGE.sub(lambda match: match.group(1) + '#2' if high else '', template)
    text = item_effect_texts.agree(text, plural)
    for slot, number in numbers.items():
        text = text.replace('#%d' % slot, str(number))
    return text


class Release:

    def __init__(self, raw_dir):
        self.texts = {}
        for lang in LANGUAGES:
            texts = _read(raw_dir / ('%s.json' % lang))
            self.texts[lang] = texts.get('entries') or texts['texts']
        self.effects, _ = _table(raw_dir, 'effects.json')
        self.item_types, _ = _table(raw_dir, 'item_types.json')
        self.characteristics = _table(raw_dir, 'characteristics.json')[0] if (raw_dir / 'characteristics.json').exists() else {}
        self.spells, _ = _table(raw_dir, 'spells.json')
        self.items, self.item_refs = _table(raw_dir, 'items.json')
        self.sets, self.set_refs = _table(raw_dir, 'item_sets.json')
        # The Dofus 2 rows have no id of their own
        self.recipes, _ = _table(raw_dir, 'recipes.json', 'resultId')

    def names(self, text_id):
        return {lang: self.texts[lang].get(str(text_id), '').replace('\xa0', ' ') for lang in LANGUAGES}

    def spell(self, spell_id, field):
        return self.names(self.spells.get(spell_id, {}).get(field))

    def effect(self, effect):
        """One effect line, or None for the ones the client leaves out of the item sheet."""
        action = item_effect_texts._effect_id(effect)
        kind = self.effects.get(action, {})
        templates = self.names(kind.get('descriptionId'))
        if not is_listed(templates['en']):
            return None
        row = {'element_id': action, 'active': bool(kind.get('useInFight'))}
        if templates['en'] == '#1':
            blank = dict.fromkeys(LANGUAGES, '')
            row.update(min=0, max=0, min_max_irrelevant=0, is_meta=True, type=dict.fromkeys(LANGUAGES, SPECIAL_NAME),
                       templated=self.spell(effect['diceNum'], 'descriptionId') if action == SPELL_TEXT_ACTION else blank)
            return row
        taken = bool(TAKEN.search(templates['en']))
        low, high, unused = effect_numbers(effect, taken)
        is_spell_line = templates['en'].startswith('#1:') or (kind.get('category') == SPELL_CATEGORY and '#1' in templates['en'])
        spell_names = self.spell(low, 'nameId') if is_spell_line else None
        value = effect.get('value', 0)
        plural = any(abs(number) > 1 for number in ((value,) if spell_names else (low, high)))
        slots = (abs(low), abs(high)) if RANGE.search(templates['en']) or unused else (effect['diceNum'], effect['diceSide'])
        is_title = action == TITLE_ACTION
        row.update(min=0 if is_title else low, max=high, min_max_irrelevant=unused, is_meta=is_title,
                   type={lang: effect_name(text) for lang, text in templates.items()},
                   templated={lang: sentence(text, {1: spell_names[lang] if spell_names else slots[0],
                                                    2: slots[1], 3: value}, plural)
                              for lang, text in templates.items()})
        return row

    def effect_rows(self, references, refs):
        rows = (self.effect(effect) for effect in item_effect_texts._array(references, refs) if effect)
        return [row for row in rows if row]

    def conditions(self, tree):
        """The characteristics the criteria ask for; get_equipments2 reads the rest from the criteria."""
        if tree is None or tree is True:
            return None
        if tree[0] in ('and', 'or'):
            return {'is_operand': False, 'relation': tree[0], 'children': [self.conditions(node) for node in tree[1]]}
        code, operator, value = tree
        characteristic = CONDITION_CHARACTERISTICS[code]
        return {'is_operand': True, 'value': {
            'operator': operator, 'value': int(value), 'element_id': characteristic,
            'templated': self.names(self.characteristics.get(characteristic, {}).get('nameId'))}}

    def item(self, item):
        item_type = self.item_types.get(item['typeId'], {})
        criteria = item_criteria.read(item.get('criterions', item.get('criteria')), item['id'])
        in_set = item['itemSetId'] > 0
        return {
            'ankama_id': item['id'],
            'name': self.names(item['nameId']),
            'description': self.names(item['descriptionId']),
            'type': {'id': item['typeId'], 'itemTypeId': MOUNT_ITEM_TYPES.get(item['typeId'], item['typeId']),
                     'name': self.names(item_type.get('nameId')), 'superTypeId': item_type.get('superTypeId', 0),
                     'categoryId': item_type.get('categoryId', 0)},
            'level': item['level'],
            'iconId': item['iconId'],
            'pods': item['realWeight'],
            'conditions': self.conditions(item_criteria.stat_tree(criteria)),
            'effects': self.effect_rows(item['possibleEffects'], self.item_refs),
            'hasParentSet': in_set,
            'parentSet': {'id': item['itemSetId'] if in_set else 0,
                          'name': self.names(self.sets[item['itemSetId']]['nameId']) if in_set else None},
            **{field: item.get(field, 0) for field in WEAPON_FIELDS},
        }

    def mounts(self, raw_dir):
        """The mounts of Dofus 2 with their bonuses at level 100, the high end of a range that starts at level 0."""
        mounts, refs = _table(raw_dir, 'mounts.json')
        families, _ = _table(raw_dir, 'mount_family.json')
        return [{'ankama_id': mount['id'], 'name': self.names(mount['nameId']),
                 'family': {'id': mount['familyId'], 'name': self.names(families[mount['familyId']]['nameId'])},
                 'effects': self.effect_rows([{**effect, 'diceNum': effect['diceSide'], 'diceSide': 0}
                                              for effect in item_effect_texts._array(mount['effects'], refs)], refs)}
                for mount in mounts.values()]

    def item_set(self, item_set, items):
        listed = item_effect_texts._array(item_set['items'], self.set_refs)
        pieces = [items[piece] for piece in listed if piece in items]
        cosmetics = [piece['type']['categoryId'] == COSMETIC_CATEGORY for piece in pieces]
        return {
            'ankama_id': item_set['id'],
            'name': self.names(item_set['nameId']),
            'items': listed,
            'level': max((piece['level'] for piece in pieces), default=0),
            'contains_cosmetics': any(cosmetics),
            'contains_cosmetics_only': bool(cosmetics) and all(cosmetics),
            'effects': {str(count): self.effect_rows(bonus['values'] if isinstance(bonus, dict) else bonus, self.set_refs)
                        for count, bonus in enumerate(item_effect_texts._array(item_set['effects'], self.set_refs), 1)},
        }


def _recipe(recipe, path):
    ids = item_effect_texts._array(recipe['ingredientIds'], {})
    quantities = item_effect_texts._array(recipe['quantities'], {})
    if len(ids) != len(quantities):
        raise ValueError(f"{path}: recipe {recipe['resultId']} has {len(ids)} ingredientIds "
                         f"and {len(quantities)} quantities")
    return {'result_id': recipe['resultId'],
            'entries': [{'item_id': item_id, 'quantity': quantity}
                        for item_id, quantity in zip(ids, quantities)]}


def map_release(raw_dir):
    """{file name: rows} of MAPPED_ITEMS, MAPPED_SETS and MAPPED_RECIPES.json, plus MAPPED_MOUNTS.json on Dofus 2."""
    release = Release(raw_dir)
    unlisted = {type_id for type_id, item_type in release.item_types.items()
                if item_type['categoryId'] == UNLISTED_CATEGORY}
    items = {item_id: release.item(item) for item_id, item in release.items.items()
             if item['typeId'] not in unlisted}
    # Elsewhere a mount is an item of its own type
    mounts = {'MAPPED_MOUNTS.json': release.mounts(raw_dir)} if (raw_dir / 'mount_family.json').exists() else {}
    return {
        **mounts,
        'MAPPED_ITEMS.json': list(items.values()),
        'MAPPED_SETS.json': [release.item_set(item_set, items) for item_set in release.sets.values()],
        'MAPPED_RECIPES.json': [_recipe(recipe, raw_dir / 'recipes.json') for recipe in release.recipes.values()],
    }
