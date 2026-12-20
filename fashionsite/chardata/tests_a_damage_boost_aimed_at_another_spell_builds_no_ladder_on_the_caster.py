# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A base damage boost a level aims at another spell builds no Stack ladder on the caster's card, unless the level casts that spell."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version

LUNGE = 23753
HOT_IRON = 23756
INCENDIARY_LANCE_TOOLTIP = 25573
INCENDIARY_LANCE_BOOST = 24893
TRIBAL_PAINTBRUSH = 25866
TRIBAL_PAINTBRUSH_CAST = 25924
PROBE = 1000


def _reader():
    from chardata.tests import itemscraper_module
    get_spells = itemscraper_module('get_spells')
    return object.__new__(get_spells.SpellTransformer)


def _boost(aimed_at, value=4):
    return {'effect_id': 293, 'dice': {'min': aimed_at, 'max': 0}, 'value': value,
            'target_mask': 'C', 'zone': None}


def _cast(effect_id, spell_id, grade=1, mask='C'):
    return {'effect_id': effect_id, 'dice': {'min': spell_id, 'max': grade}, 'value': 999,
            'target_mask': mask, 'zone': None}


def _stackable(*effects):
    return _reader()._extract_stackable_damage(
        [{'spell_id': PROBE, 'effects': list(effects), 'critical_effects': []}])


def _spell(version, spell_id):
    return next(spell for spells in get_damage_spells_for_version(version).values()
                for spell in spells if spell.spell_id == spell_id)


def _labels(spell):
    return [label for label, _rows in spell.aggregates or []]


class TheScraperReadsOnlyABoostOfTheDamageTheCardShowsTests(SimpleTestCase):

    def test_a_boost_of_a_spell_the_level_never_casts_builds_no_ladder(self):
        self.assertIsNone(_stackable(_cast(1160, INCENDIARY_LANCE_BOOST, mask='A'),
                                     _boost(INCENDIARY_LANCE_TOOLTIP)))

    def test_a_boost_of_the_spell_itself_builds_its_ladder(self):
        self.assertEqual({'per_stack': [4], 'max_stacks': [None]},
                         _stackable(_cast(1160, INCENDIARY_LANCE_BOOST, mask='A'), _boost(PROBE)))

    def test_a_boost_of_the_spell_the_level_casts_builds_its_ladder(self):
        self.assertEqual({'per_stack': [8], 'max_stacks': [None]},
                         _stackable(_cast(792, TRIBAL_PAINTBRUSH_CAST, mask='c'),
                                    _boost(TRIBAL_PAINTBRUSH_CAST, value=8)))

    def test_the_own_boost_is_read_past_a_boost_of_another_spell(self):
        self.assertEqual({'per_stack': [6], 'max_stacks': [None]},
                         _stackable(_cast(1160, INCENDIARY_LANCE_BOOST, mask='A'),
                                    _boost(INCENDIARY_LANCE_TOOLTIP), _boost(PROBE, value=6)))


class Dofus2LungeAndHotIronShowNoLadderOfTheIncendiaryLanceBoostTests(SimpleTestCase):

    def test_lunge_shows_its_two_state_rows_and_no_stack(self):
        lunge = _spell('dofus2', LUNGE)
        self.assertEqual([[(12, 14)] * 2],
                         [[(row.min_dam, row.max_dam) for row in rows]
                          for rows in lunge.get_effects_digest().non_crit_dams])
        self.assertFalse([label for label in _labels(lunge) if label.startswith('Stack')])

    def test_hot_iron_shows_its_two_state_rows_and_no_stack(self):
        hot_iron = _spell('dofus2', HOT_IRON)
        digest = hot_iron.get_effects_digest()
        self.assertEqual([[(27, 30)] * 2], [[(row.min_dam, row.max_dam) for row in rows]
                                           for rows in digest.non_crit_dams])
        self.assertFalse([label for label in _labels(hot_iron) if label.startswith('Stack')])


class TribalPaintbrushKeepsTheLadderOfTheSpellItCastsTests(SimpleTestCase):

    def test_every_version_climbs_its_stacks(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                labels = _labels(_spell(version, TRIBAL_PAINTBRUSH))
                self.assertIn('Stack 1', ' '.join(labels))
