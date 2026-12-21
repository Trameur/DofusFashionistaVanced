# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A bomb spell cast on an enemy lands the instant spell the bomb table names, and its explosion still waits."""

import json
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module

THROW, THROW_LEVEL = 300, 3001
CELL_ONLY, CELL_ONLY_LEVEL = 310, 3101
INSTANT, INSTANT_LEVEL = 301, 3011
EXPLOSION, EXPLOSION_LEVEL = 302, 3021
BOMB_MONSTER = 900
PLACES_A_BOMB, FIRE_DAMAGE = 1008, 99

TEXTS = {'1': 'Throw', '2': 'Instant', '3': 'Explosion', '10': '#1{{~1~2 to }}#2 fire damage',
         '11': 'Places a bomb', '13': 'Unknown effect'}
EFFECT_DATA = [
    {'id': 0, 'descriptionId': 13, 'category': 7},
    {'id': FIRE_DAMAGE, 'descriptionId': 10, 'category': 2, 'elementId': 2, 'useDice': 1},
    {'id': PLACES_A_BOMB, 'descriptionId': 11, 'category': 0},
]


def _instance(spell_id, effect_id, dice_num, dice_side, mask, uid, element=-1):
    return {'effectId': effect_id, 'effectUid': uid, 'spellId': spell_id, 'order': 1,
            'diceNum': dice_num, 'diceSide': dice_side, 'effectElement': element,
            'targetMask': mask, 'triggers': 'I', 'value': 0, 'delay': 0, 'duration': 0,
            'random': 0, 'zoneDescr': {'shape': 80, 'param1': 1, 'param2': 0}}


def _unity(records):
    references = [{'rid': rid, 'data': record} for rid, record in enumerate(records, 1)]
    return {'objectsById': {'m_keys': {'Array': [record['id'] for record in records]},
                            'm_values': {'Array': [{'rid': ref['rid']} for ref in references]}},
            'references': {'RefIds': references}}


def _level(level_id, spell_id, effects):
    return {'id': level_id, 'spellId': spell_id, 'grade': 1, 'minPlayerLevel': 1, 'apCost': 2,
            'effects': {'Array': effects}, 'criticalEffect': {'Array': []}}


def _spell(spell_id, name_id, level_id):
    return {'id': spell_id, 'nameId': name_id, 'descriptionId': 0, 'typeId': 0, 'order': 1,
            'spellLevels': {'Array': [level_id]}}


def _dump(root):
    directory = Path(root) / '9.9.9.9'
    directory.mkdir(parents=True)
    tables = {
        'spells.json': [_spell(THROW, 1, THROW_LEVEL), _spell(CELL_ONLY, 1, CELL_ONLY_LEVEL),
                        _spell(INSTANT, 2, INSTANT_LEVEL), _spell(EXPLOSION, 3, EXPLOSION_LEVEL)],
        'spell_levels.json': [
            _level(THROW_LEVEL, THROW, [_instance(THROW, PLACES_A_BOMB, BOMB_MONSTER, 1, 'a,A', 1)]),
            _level(CELL_ONLY_LEVEL, CELL_ONLY, [_instance(CELL_ONLY, PLACES_A_BOMB, BOMB_MONSTER, 1, 'a', 2)]),
            _level(INSTANT_LEVEL, INSTANT, [_instance(INSTANT, FIRE_DAMAGE, 17, 19, 'A', 3, element=2)]),
            _level(EXPLOSION_LEVEL, EXPLOSION, [_instance(EXPLOSION, FIRE_DAMAGE, 9, 10, 'A', 4, element=2)]),
        ],
        'spell_types.json': [],
        'spell_variants.json': [],
        'effects.json': EFFECT_DATA,
        'bomb_spells.json': [{'id': BOMB_MONSTER, 'explodSpellId': EXPLOSION, 'instantSpellId': INSTANT,
                              'chainReactionSpellId': 0, 'comboCoeff': 0, 'wallId': 1}],
    }
    for name, records in tables.items():
        (directory / name).write_text(json.dumps(_unity(records)), encoding='utf-8')
    (directory / 'en.json').write_text(json.dumps({'entries': TEXTS}), encoding='utf-8')
    return directory


class TheTransformGivesABombCastOnAnEnemyItsInstantHitTests(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        reader = itemscraper_module('get_spells')
        transformer = reader.SpellTransformer(_dump(temp.name), Path(temp.name) / 'out.json', languages=('en',))
        cls.templates = {entry['ankama_id']: entry.get('damage_templates') or {} for entry in transformer.build()}

    def test_the_cast_lands_the_instant_spells_hit_on_cast(self):
        rows = self.templates[THROW]['normal']
        self.assertEqual([('FIRE', ['17-19'], 'I')], [(row['element'], row['ranges'], row['triggers']) for row in rows])

    def test_the_explosion_still_waits_for_the_bomb(self):
        placed = self.templates[THROW]['placed']
        self.assertEqual([(EXPLOSION, 'bomb', ['9-10'])],
                         [(block['spell_id'], block['waits'], [row['ranges'][0] for row in block['normal']])
                          for block in placed])

    def test_a_bomb_that_cannot_aim_at_an_enemy_lands_nothing_on_cast(self):
        self.assertEqual([], self.templates[CELL_ONLY]['normal'])
        self.assertEqual(['bomb'], [block['waits'] for block in self.templates[CELL_ONLY]['placed']])
