# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A dracorune goes on the item types a smithmagic skill of the dump works on, shields included."""

import contextlib
import io
import json
import os
import tempfile

from django.test import SimpleTestCase

from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, build_input,
                                         element_key, element_move, piece, runes)
from chardata.tests import itemscraper_module
from chardata.tests_the_dracorune_importer_reads_the_runes_by_their_effects import (
    RUNE_ITEMS, _dump)

SHIELD, BOW, HAT, PET = 82, 2, 16, 18
WEAPON_SUPER_TYPE = 2
NAMES = {SHIELD: 'Shield', BOW: 'Bow', HAT: 'Hat', PET: 'Pet'}
SUPER_TYPES = {SHIELD: 7, BOW: WEAPON_SUPER_TYPE, HAT: 10, PET: 12}


def _table(path, records):
    refs = [{'rid': 500 + index, 'data': record}
            for index, record in enumerate(records.values())]
    data = {'references': {'RefIds': refs},
            'objectsById': {'m_keys': {'Array': list(records)},
                            'm_values': {'Array': [{'rid': ref['rid']} for ref in refs]}}}
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(data, handle)


def _skills_dump(folder, skills):
    """skills: {skill id: (isForgemagus, [item type ids])}."""
    _table(os.path.join(folder, 'skills.json'), {
        skill_id: {'id': skill_id, 'isForgemagus': forgemagus,
                   'modifiableItemTypeIds': {'Array': types}}
        for skill_id, (forgemagus, types) in skills.items()})
    _table(os.path.join(folder, 'item_types.json'), {
        type_id: {'id': type_id, 'nameId': 9000 + type_id,
                  'superTypeId': SUPER_TYPES[type_id]}
        for type_id in NAMES})
    with open(os.path.join(folder, 'en.json'), 'w', encoding='utf-8') as handle:
        json.dump({'entries': {str(9000 + type_id): name
                               for type_id, name in NAMES.items()}}, handle)


class TheImporterReadsTheTypesFromTheSmithmagicSkillsTests(SimpleTestCase):

    def setUp(self):
        self.store = itemscraper_module('store_dracorunes')
        self.raw = tempfile.TemporaryDirectory()
        self.addCleanup(self.raw.cleanup)
        _dump(self.raw.name, RUNE_ITEMS)

    def _types(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            table = self.store.build(self.raw.name, '9.9.9.9')
        return table['item_types'], output.getvalue()

    def test_a_shield_skill_puts_shields_in_the_table(self):
        _skills_dump(self.raw.name, {351: (1, [SHIELD]), 113: (1, [BOW]),
                                     166: (1, [HAT])})
        types, output = self._types()
        self.assertEqual(['Weapon', 'Shield', 'Hat'], types)
        self.assertNotIn('warning', output)

    def test_a_skill_that_is_not_smithmagic_adds_nothing(self):
        _skills_dump(self.raw.name, {166: (1, [HAT]), 7: (0, [SHIELD, PET])})
        self.assertEqual(['Hat'], self._types()[0])

    def test_a_dump_without_skills_keeps_the_fallback_with_a_warning(self):
        types, output = self._types()
        self.assertEqual(list(self.store.ITEM_TYPES), types)
        self.assertIn('warning', output)


class TheSolverDraconizesAShieldTests(BetaModelTestCase):

    def test_a_shield_with_an_element_line_takes_a_rune(self):
        self.assertIn('Shield', runes()['item_types'])
        source, target = element_move()
        shield = piece('Shield', {source: 50})
        model = SmallModel([shield])
        result = self.solve(model, build_input({target: 1}, 1))
        self.assertEqual({(shield.id, element_key(source, target))},
                         set(result.dracorunes.values()))
