# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The value of an item effect stands only while the client rows it was measured on are the ones of the version served, whatever its text says."""
import copy
import io
import json
import os
import tempfile
from contextlib import redirect_stdout
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

from chardata.tests import itemscraper_module
from fashionistapulp.item_effects import (items_with_other_rows, load_client_rows, load_effect_table,
                                          other_rows_message, versions_with_effect_table)

store = itemscraper_module('store_item_effect_rows')
OCHRE = '7754'
SELF = 'C'


def _row(action, **fields):
    return dict({'actionId': action, 'effectUid': 1, 'baseEffectId': 1, 'spellId': 1, 'order': 0, 'diceNum': 0,
                 'diceSide': 0, 'value': 0, 'delay': 0, 'targetMask': SELF}, **fields)


def _level(level_id, spell_id, effects):
    return dict(dict.fromkeys(store.LEVEL_KEYS, 0), id=level_id, spellId=spell_id, grade=1, effects=effects,
                criticalEffect=[])


def _table(rows):
    """The rows as a client table: each record in the shared references."""
    return {'objectsById': {'m_keys': {'Array': [row['id'] for row in rows]},
                            'm_values': {'Array': [{'rid': place} for place in range(len(rows))]}},
            'references': {'RefIds': [{'rid': place, 'data': row} for place, row in enumerate(rows)]}}


def _fingerprint(bonus, item_id=10, **numbering):
    items = [{'id': item_id, 'possibleEffects': [_row(store.PASSIVE, diceNum=100, diceSide=1)]},
             {'id': 11, 'possibleEffects': [_row(118, diceNum=30)]}]
    levels = [_level(1, 100, [_row(1160, diceNum=200, diceSide=1)]),
              _level(2, 200, [_row(111, diceNum=bonus, **numbering), _row(1160, diceNum=100, diceSide=1)])]
    return store.stored_rows(_table(items), _table(levels), '3.9')['items']


class TheValuesStandOnTheRowsServedTests(SimpleTestCase):

    def test_every_valued_item_still_has_the_client_rows_it_was_measured_on(self):
        for version in versions_with_effect_table():
            with self.subTest(version=version):
                changed = items_with_other_rows(load_effect_table(version), load_client_rows(version))
                self.assertFalse(changed, other_rows_message(version, changed))

    def test_the_rows_were_read_from_the_client_version_the_site_serves(self):
        for version in versions_with_effect_table():
            with self.subTest(version=version):
                self.assertEqual(settings.SITE_VERSIONS[version], load_client_rows(version)['client_version'],
                                 'run itemscraper.store_item_effect_rows for %s' % version)

    def test_a_valued_item_whose_rows_changed_or_left_is_named(self):
        table, rows = load_effect_table('beta'), copy.deepcopy(load_client_rows('beta'))
        rows['items'][OCHRE] = 'another'
        self.assertEqual(['7754 Ochre Dofus'], items_with_other_rows(table, rows))
        del rows['items'][OCHRE]
        self.assertEqual(['7754 Ochre Dofus'], items_with_other_rows(table, rows))
        self.assertIn('7754 Ochre Dofus', other_rows_message('beta', ['7754 Ochre Dofus']))


class TheFingerprintTests(SimpleTestCase):

    def test_it_follows_the_spells_the_item_runs_down_to_the_last_row(self):
        self.assertNotEqual(_fingerprint(1), _fingerprint(2))

    def test_it_ignores_the_numbering_of_the_files(self):
        self.assertEqual(_fingerprint(1), _fingerprint(1, effectUid=9, order=4, baseEffectId=7))

    def test_an_item_with_plain_stats_has_none(self):
        self.assertEqual({'10'}, set(_fingerprint(1)))

    def test_a_spell_the_client_does_not_hold_stops_the_reading(self):
        with self.assertRaises(store.UnknownRow):
            store.stored_rows(_table([{'id': 10, 'possibleEffects': [_row(store.PASSIVE, diceNum=5, diceSide=1)]}]),
                              _table([]), '3.9')


class TheUpdateStepTests(SimpleTestCase):

    def _run(self, bonus, measured):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        raw = os.path.join(folder.name, '3.9.1')
        os.mkdir(raw)
        items = [{'id': 10, 'possibleEffects': [_row(store.PASSIVE, diceNum=100, diceSide=1)]}]
        for name, rows in (('items.json', items), ('spell_levels.json', [_level(1, 100, [_row(111, diceNum=bonus)])])):
            with open(os.path.join(raw, name), 'w', encoding='utf-8') as handle:
                json.dump(_table(rows), handle)
        output, told = os.path.join(folder.name, 'out.json'), io.StringIO()
        table = {'items': {'10': {'name': {'en': 'Ring'}, 'equivalents': {'ap': 1}, 'rows': measured}}}
        with mock.patch.object(store, 'load_effect_table', return_value=table), redirect_stdout(told):
            self.assertEqual(0, store.main(['--game-version', 'beta', '--raw-dir', raw, '--output', output]))
        with open(output, encoding='utf-8') as handle:
            return json.load(handle), told.getvalue()

    def test_the_run_names_the_items_whose_effect_changed_and_only_then(self):
        stored, told = self._run(1, 'of the old effect')
        self.assertEqual('3.9.1', stored['client_version'])
        self.assertIn('WARNING', told)
        self.assertIn('10 Ring', told)
        _stored, told = self._run(1, stored['items']['10'])
        self.assertNotIn('WARNING', told)
