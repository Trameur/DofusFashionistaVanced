# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A DofusBook build link brings its class, gender and exos, on every game their hosts map to.

Measured on 2026-12-10: their public build answer has no character_class any more;
stuff.allowed_classes holds Ankama breed ids (their spell encyclopedia /sorts/12 is
Pandawa, /sorts/20 Forgelance), stuff.character_gender is 0 or 1, and an exo is a line
of fmItems whose final value passes the top of the piece's own line.
"""

from unittest import mock

from django.test import SimpleTestCase, TestCase

from chardata import dofusbook_import
from chardata.character_look import CLASS_TO_BREED
from chardata.dofusbook_rune_fixtures import Answer, opener, slot_code
from chardata.models import Char
from chardata.options import get_options
from fashionistapulp.exo_options import exo_per_item
from fashionistapulp.structure import get_structure, set_current_game_version

LINKS = {
    'dofus3': 'https://www.dofusbook.net/fr/stuff/123456-invented',
    'retro': 'https://retro.dofusbook.net/fr/stuff/123456-invented',
    'touch': 'https://touch.dofusbook.net/fr/stuff/123456-invented',
}


def plain_piece(version, type_name, lacking):
    """The first piece of that type, for every class, whose own lines have no `lacking` stat."""
    structure = get_structure(version)
    stat = structure.get_stat_by_key(lacking)
    for item in sorted(structure.get_concatenated_items_lists(), key=lambda one: one.id):
        if (structure.get_type_name_by_id(item.type) != type_name or item.removed
                or not item.ankama_id or getattr(item, 'classes', ())
                or (exo_per_item(version) and not item.forgeable)
                or structure.items_dict_ankama.get(item.ankama_id) is not item
                or any(stat_id == stat.id for stat_id, _value in item.stats)):
            continue
        return item
    raise AssertionError('no plain %s on %s' % (type_name, version))


def payload(version, classes=(8,), gender=1, global_lines=None):
    """An invented build: an AP exo on a ring, an MP exo build-wide, a hat left as it is."""
    ring = plain_piece(version, 'Ring', 'ap')
    hat = plain_piece(version, 'Hat', 'range')
    return {
        'stuff': {'name': 'Invented', 'character_level': 200,
                  'character_gender': gender, 'allowed_classes': list(classes),
                  'stuffItem': {slot_code('Ring'): 1, slot_code('Hat'): 2}},
        'items': [{'id': 1, 'official': ring.ankama_id, 'name': ring.name},
                  {'id': 2, 'official': hat.ankama_id, 'name': hat.name}],
        'fmItems': {slot_code('Ring'): {'pa': 1}, slot_code('Hat'): {}},
        'fmGlobal': global_lines if global_lines is not None else {'pm': 1},
    }, ring


class TheClassAndTheExosReachTheResultTests(SimpleTestCase):

    def read(self, version, **kwargs):
        charge, ring = payload(version, **kwargs)
        return dofusbook_import.read_build(LINKS[version], opener=opener(charge)), ring

    def check(self, version):
        build, ring = self.read(version)
        self.assertEqual(version, build['game_version'])
        self.assertEqual('Iop', build['char_class'])
        self.assertFalse(build['class_is_unknown'])
        self.assertEqual(1, build['gender'])
        on = 1 if exo_per_item(version) else True
        off = 0 if exo_per_item(version) else False
        self.assertEqual({'ap_exo': 0 if exo_per_item(version) else on,
                          'mp_exo': on, 'range_exo': off},
                         build['exo_options'])
        self.assertEqual({ring.id: [{'key': 'ap', 'value': 1}]}, build['rolls'])
        self.assertEqual({}, build['fm_global'])

    def test_dofus3(self):
        self.check('dofus3')

    def test_retro(self):
        self.check('retro')

    def test_touch(self):
        self.check('touch')

    def test_retro_requests_only_the_additional_exo(self):
        build, _ring = self.read('retro', global_lines={'pa': 1})
        self.assertEqual(1, build['exo_options']['ap_exo'])

    def test_a_build_wide_line_with_no_exo_option_is_still_reported(self):
        build, _ring = self.read('dofus3', global_lines={'ic': 1, 'pm': 1})
        self.assertEqual({'ic': 1}, build['fm_global'])
        self.assertTrue(build['exo_options']['mp_exo'])

    def test_no_class_or_several_classes_leave_the_pick_to_the_player(self):
        for classes in ((), (8, 9), ('8',), (True,), (19,)):
            with self.subTest(classes=classes):
                build, _ring = self.read('dofus3', classes=classes)
                self.assertTrue(build['class_is_unknown'])
                self.assertNotIn('char_class', build)

    def test_a_class_the_game_lacks_is_left_to_the_player(self):
        build, _ring = self.read('retro', classes=(CLASS_TO_BREED['Forgelance'],))
        self.assertTrue(build['class_is_unknown'])


class TheImportPageBuildsWithTheClassAndTheExosTests(TestCase):

    def test_the_created_build_has_the_class_and_the_exos(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        charge, _ring = payload('dofus3', global_lines={})
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted',
                        return_value=Answer(charge)):
            self.client.post('/import/text/', {'text': LINKS['dofus3'],
                                               'confirm': '1', 'level': '200'})
        char = Char.objects.order_by('-id').first()
        self.assertIsNotNone(char)
        self.assertEqual('Iop', char.char_class)
        self.assertEqual(1, char.gender)
        options = get_options(char)
        self.assertIs(True, options['ap_exo'])
        self.assertIs(False, options['mp_exo'])
