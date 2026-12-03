# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Touch spell the game gives no critical row and no critical rate carries no critical rows."""
import os
import tempfile

from django.test import SimpleTestCase

from chardata.spell_reference import get_spell_reference

VERSIONS = ('touch', 'touchbeta')
PROBE = 4243
NOGDRA = 13769
DROSERA = 13771
DOMOKO = 13569


def _reader():
    from chardata.tests import itemscraper_module
    return itemscraper_module('get_spells_touch')


def _row(effect_id, low, high):
    return {'effectId': effect_id, 'diceNum': low, 'diceSide': high, 'value': 0,
            'targetMask': 'a,A', 'triggers': 'I', 'delay': 0, 'duration': 0, 'random': 0,
            'rawZone': 'P', 'isPreview': False}


def _decode(rate, critical):
    level = {'minPlayerLevel': 1, 'apCost': 4, 'maxCastPerTurn': 2, 'maxStack': 0,
             'criticalHitProbability': rate, 'effects': [_row(98, 10, 14)],
             'criticalEffect': critical}
    spell = {'id': PROBE, 'nameId': 'Probe', 'descriptionId': 'Occasionne des dommages Air.',
             'spellLevels': [PROBE * 10]}
    return _reader().decode_spell(spell, {str(PROBE * 10): level}, {str(PROBE): spell})


def _reference_entry(version, spell_id):
    return next(entry for entries in get_spell_reference(version).values()
                for entry in entries if entry.get('id') == spell_id)


class TheTouchReaderDropsTheCriticalRowsOfASpellThatNeverCritsTests(SimpleTestCase):

    def test_no_critical_row_and_no_rate_leaves_no_critical_rows(self):
        entry = _decode(0, [])
        self.assertEqual([['10-14']], entry['non_crit_ranges'])
        self.assertIsNone(entry['crit_ranges'])
        self.assertIsNone(entry['delayed_crit'])

    def test_a_rate_without_a_critical_row_still_crits_on_the_plain_rows(self):
        self.assertEqual([['10-14']], _decode(15, [])['crit_ranges'])

    def test_a_critical_row_without_a_rate_is_kept(self):
        self.assertEqual([['12-16']], _decode(0, [_row(98, 12, 16)])['crit_ranges'])

    def test_the_module_writes_none_and_the_spell_has_no_critical_block(self):
        reader = _reader()
        entry = _decode(0, [])
        handle, path = tempfile.mkstemp(suffix='.py')
        os.close(handle)
        self.addCleanup(os.remove, path)
        reader.emit_module({'Probe': [entry]}, {}, path)
        with open(path, encoding='utf-8') as module:
            text = module.read()
        self.assertIn('\n            None,\n', text)
        namespace = {}
        exec(text.replace('from .dofus_constants import', 'from fashionistapulp.dofus_constants import'),
             namespace)
        spell = namespace['TOUCH_DAMAGE_SPELLS']['Probe'][0]
        self.assertIsNone(spell.effects.crit_ranges)
        digest = spell.get_effects_digest()
        self.assertEqual(0, sum(len(rank or []) for rank in digest.crit_dams or []))
        self.assertEqual(1, sum(len(rank or []) for rank in digest.non_crit_dams))


class NogdraAndDroseraHaveNoCriticalRateTests(SimpleTestCase):

    def test_the_game_gives_nogdra_and_drosera_no_critical_rate(self):
        for version in VERSIONS:
            for spell_id in (NOGDRA, DROSERA):
                with self.subTest(version=version, spell_id=spell_id):
                    self.assertFalse(any(_reference_entry(version, spell_id).get('crit') or []))

    def test_domoko_beside_them_still_crits(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual([20] * 6, _reference_entry(version, DOMOKO).get('crit'))
