# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An import takes the pieces the player chose off the new build's forbid list."""
import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import override_settings

from chardata import fashionista_build, lock_forbid, version_copy
from chardata.lock_forbid import get_all_exclusions_ids, get_every_excluded_row, get_inclusions_dict
from chardata.models import Char
from chardata.solution import get_solution
from chardata.tests_a_version_copy_keeps_everything_the_build_holds import _Copies, _one_piece_per_slot
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES, LINK, _ImportPage
from chardata.wear_conditions import reasons_not_worn
from fashionistapulp.structure import get_structure, set_current_game_version


def _weapons(game):
    structure = get_structure(game)
    return [item for item in structure.types[200]['Weapon']
            if item.ankama_id and not item.removed
            and structure.get_item_by_ankama_id(item.ankama_id) is item
            and not reasons_not_worn(game, item, 'Iop', 200, 0, '')][:2]


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class ABuildWearsThePiecesItsPlayerImportedTests(_ImportPage):

    def setUp(self):
        super().setUp()
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        self.client.force_login(User.objects.create_user('lyra', 'lyra@example.test', 'pw'))
        self.weapon, self.other = _weapons('dofus3')

    def check_import(self, text, game='dofus3'):
        weapon, other = self.weapon, self.other
        defaults = [weapon.ankama_id, other.ankama_id]
        with mock.patch.object(lock_forbid, 'default_exclusion_ankama_ids',
                               side_effect=lambda version: defaults if version == game else []):
            preview, _token = self._preview_then_confirm(text)
            self.assertIn(weapon.id, [piece['id'] for piece in preview.context['matched']])
            char = Char.objects.get()
            self.assertEqual(game, char.game_version)
            with version_copy.in_version(game):
                self.assertEqual([weapon.id, other.id], lock_forbid.get_default_exclusions(char))
                self.assertEqual([weapon.id], [item.id for item in get_solution(char).item_list
                                              if item.item_added])
            self.assertEqual({}, get_inclusions_dict(char))
            self.assertNotIn(weapon.id, get_every_excluded_row(char))
            self.assertEqual([other.id], get_all_exclusions_ids(char))
        return preview

    def test_first_blood_staff_is_worn_when_the_picker_allows_it(self):
        structure = get_structure('dofus3')
        staff = structure.get_item_by_ankama_id(8575)
        self.assertIn(staff.id, lock_forbid.get_default_exclusions(None))
        preview, _token = self._preview_then_confirm('Weapon: %s\nGelano' % staff.name,
                                                     char_class='Iop', level='200')
        char = Char.objects.get()
        worn = {piece.id for piece in get_solution(char).item_list if piece.item_added}
        if lock_forbid.the_build_can_wear(char, staff):
            self.assertIn(staff.id, worn)
            self.assertNotIn(staff.id, get_every_excluded_row(char))
        else:
            self.assertNotIn(staff.id, worn)
            self.assertIn(staff.name, preview.context['other_class'] + [
                name for name, _reason in preview.context['not_worn']])

    def test_only_the_weapon_that_fits_is_allowed(self):
        preview = self.check_import('Weapon: %s\nWeapon: %s' % (self.weapon.name, self.other.name))
        self.assertIn(self.other.name, preview.context['left_out'])

    def test_a_link_uses_the_defaults_of_its_own_game(self):
        self.weapon, self.other = _weapons('touch')
        self._read_build_returns(dict(self._build(), game_version='touch', item_ids=[self.weapon.id]))
        self.check_import(LINK, 'touch')

    def test_the_file_opened_on_the_import_page_wears_its_weapon(self):
        self.check_import(json.dumps({
            'format': fashionista_build.FORMAT, 'version': fashionista_build.FORMAT_VERSION,
            'game': 'dofus3', 'class': 'Iop', 'level': 200, 'name': 'Evening tide',
            'items': [self.weapon.ankama_id]}))

    def test_an_unusable_weapon_is_named_with_the_unread_lines(self):
        with mock.patch.object(self.other, 'unusable', True, create=True):
            preview = self.check_import('%s\n%s' % (self.other.name, self.weapon.name))
        self.assertEqual(self.other.name, preview.context['not_worn'][0][0])
        self.assertRegex(preview.content.decode('utf-8'),
                         r'(?s)<div[^>]*\bimport-ignored\b[^>]*>\s*<ul>\s*<li>[^<]*Unequippable item')


class ACopyAllowsItsWornPiecesWithoutLockingThemTests(_Copies):

    def test_the_source_stays_as_it_was_and_only_the_copied_pieces_are_allowed(self):
        worn, pool = _one_piece_per_slot('dofus3', 'beta')
        hat, belt = worn['hat'], worn['belt']
        other = pool['Cloak'][0]
        pieces = version_copy.pieces_between('dofus3', 'beta')
        char, minimal = self.build('dofus3', {'hat': hat, 'belt': belt},
                                   inclusions={}, exclusions=[hat.id, other.id])
        with mock.patch.object(version_copy, '_defaults_only_the_target_has',
                               return_value=[pieces.item_id(belt.id)]):
            made, missing = self.copy(char, minimal, 'beta')
        self.assertEqual([], missing)
        self.assertEqual({pieces.item_id(hat.id), pieces.item_id(belt.id)},
                         {item.id for item in self.solution(made).item_list if item.item_added})
        self.assertEqual({}, get_inclusions_dict(made))
        self.assertEqual([pieces.item_id(other.id)], get_all_exclusions_ids(made))
        char.refresh_from_db()
        self.assertEqual([hat.id, other.id], get_all_exclusions_ids(char))
