# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A setting saved from a build read earlier keeps the set and the options stored since."""

import re
from unittest import mock

from chardata import (wakfu_build_options, wakfu_create_view, wakfu_deck,
                      wakfu_inventory_view, wakfu_search, wakfu_solution_view, wakfu_spells_view)
from chardata.char_blobs import read_char_blob
from chardata.models import Char, InventoryFolder
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import IOP, ResultPageCase, make_char, make_solution, pieces
from fashionistapulp import wakfu_sublimations


class AWakfuSettingSavedLateTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.head = pieces()['HEAD']
        self.posts = (
            (wakfu_solution_view, 'setitemlocked',
             {'item_id': self.head, 'slot': 'HEAD', 'locked': 'true'}),
            (wakfu_solution_view, 'setitemforbidden',
             {'item_id': self.head, 'forbidden': 'true'}),
            (wakfu_create_view, 'saveproject', wakfu_form(project='Renamed', level='100')),
            (wakfu_spells_view, 'spells', {'passive': wakfu_sublimations.passives_of(IOP, 100)[:1]}),
            (wakfu_inventory_view, 'piecesource', {'folder': InventoryFolder.objects.create(
                user=self.owner, name='Mine', game_version='wakfu').pk}))

    def post(self, view, name, values, meanwhile):
        """The post, with `meanwhile` done by someone else once its view has read the build."""
        read = view.get_char_or_raise

        def late(request, char_id):
            char = read(request, char_id)
            meanwhile(Char.objects.get(pk=char_id))
            return char

        with mock.patch.object(view, 'get_char_or_raise', late):
            response = self.client.post(self.path(name), values)
        self.assertEqual(302, response.status_code)

    def assert_saved(self, name, values, minimum):
        choices = self.choices()
        self.assertEqual({'wp': minimum}, choices.minimums)
        if name == 'setitemlocked':
            self.assertIn((self.head, 'HEAD'), choices.locked)
        elif name == 'setitemforbidden':
            self.assertIn(self.head, choices.forbidden)
        elif name == 'saveproject':
            self.assertEqual(('Renamed', 100), (self.char.name, self.char.level))
        elif name == 'spells':
            self.assertEqual(tuple(values['passive']), wakfu_deck.read(self.char).passives)
        else:
            held = read_char_blob(self.char.options, {}, 'options', self.char)
            self.assertEqual(values['folder'], held['inventory_folder'])

    def baseline(self, html):
        field = re.search(r'<input[^>]*\bname="?baseline\b[^>]*>', html).group(0)
        return re.search(r'\bvalue="?([^"\s>]+)', field).group(1)

    def form(self, **fields):
        values = wakfu_form(project=self.char.name, charname=self.char.char_name,
                            baseline=self.baseline(self.text(self.path('project'))))
        values.update(fields)
        return values

    def save(self, values, status=302):
        response = self.client.post(self.path('saveproject'), values)
        self.assertEqual(status, response.status_code)
        return response

    def test_a_page_left_open_keeps_the_new_names_level_and_minimums(self):
        wakfu_build_options.change(self.char, minimums={'ap': 9, 'mp': 4})
        values = self.form(min_ap='9', min_mp='4', min_wp='6')
        wakfu_build_options.change(self.char, minimums={'mp': 5, 'wp': 7}, budget='realistic')
        Char.objects.filter(pk=self.char.pk).update(level=120, name='Lantern', char_name='Ember')

        self.save(values)
        choices = self.choices()
        self.assertEqual(('Lantern', 'Ember', 120, 'realistic'),
                         (self.char.name, self.char.char_name, self.char.level, choices.budget))
        self.assertEqual({'mp': 5, 'wp': 6}, choices.minimums)

    def test_moving_pieces_between_lists_keeps_the_other_tabs_additions(self):
        items = pieces()
        neck, chest, belt = items['NECK'], items['CHEST'], items['BELT']
        wakfu_build_options.change(self.char, locked=((self.head, 'HEAD'),), forbidden=(neck,))
        values = self.form(locked=[str(neck)], forbidden=[str(self.head)])
        wakfu_build_options.change(self.char, locked=((self.head, 'HEAD'), (chest, 'CHEST')),
                                   forbidden=(neck, belt))

        self.save(values)
        choices = self.choices()
        self.assertEqual(((chest, 'CHEST'), (neck, None)), choices.locked)
        self.assertEqual(tuple(sorted((belt, self.head))), choices.forbidden)

    def test_unticking_both_lists_removes_only_the_pieces_that_were_shown(self):
        items = pieces()
        neck, chest, belt = items['NECK'], items['CHEST'], items['BELT']
        wakfu_build_options.change(self.char, locked=((self.head, 'HEAD'),), forbidden=(neck,))
        values = self.form()
        wakfu_build_options.change(self.char, locked=((self.head, 'HEAD'), (chest, 'CHEST')),
                                   forbidden=(neck, belt))

        self.save(values)
        choices = self.choices()
        self.assertEqual((((chest, 'CHEST'),), (belt,)), (choices.locked, choices.forbidden))

    def test_an_unchanged_piece_neither_returns_nor_loses_its_new_position(self):
        items = pieces()
        neck, belt = items['NECK'], items['BELT']
        wakfu_build_options.change(self.char, locked=((self.head, None), (neck, 'NECK')),
                                   forbidden=(belt,))
        values = self.form(locked=[str(self.head), str(neck)], forbidden=[str(belt)])
        wakfu_build_options.change(self.char, locked=((self.head, 'HEAD'),), forbidden=())

        self.save(values)
        self.assertEqual(((self.head, 'HEAD'),), self.choices().locked)
        self.assertEqual((), self.choices().forbidden)

    def test_each_rarity_and_each_minimum_can_change_in_either_tab(self):
        wakfu_build_options.change(self.char, minimums={'ap': 9, 'mp': 4})
        values = self.form(min_ap='', min_mp='4', rarity=['0', '2', '3', '4', '5', '6', '7'])
        wakfu_build_options.change(self.char, minimums={'ap': 10, 'mp': 5}, rarities_out=(0, 2))

        self.save(values)
        choices = self.choices()
        self.assertEqual(((1, 2), {'mp': 5}), (choices.rarities_out, choices.minimums))

    def test_a_target_and_a_gauge_keep_the_new_range_elements_and_other_conditions(self):
        values = self.form(target='area', wakfu_gauge='30', element=['fire', 'earth'])
        wakfu_build_options.change(self.char, preset='damage_mixed_single',
                                   elements=('fire', 'water'), state={'company_rank': 3})

        self.save(values)
        choices = self.choices()
        self.assertEqual('damage_mixed_area', choices.preset)
        self.assertEqual(('fire', 'water', 'earth'), choices.elements)
        self.assertEqual({'company_rank': 3, 'wakfu_gauge': 30}, choices.state)

    def test_the_level_and_name_just_sent_win_and_only_the_proposed_minimum_follows(self):
        wakfu_build_options.change(self.char, minimums={'ap': 10, 'mp': 4}, proposed=('ap',))
        values = self.form(level='200', project='Lantern', min_ap='10', min_mp='4',
                           minimums_level='110')
        wakfu_build_options.change(self.char, minimums={'ap': 12, 'mp': 6}, proposed=())
        Char.objects.filter(pk=self.char.pk).update(level=150, name='Ember')

        self.save(values)
        choices = self.choices()
        self.assertEqual(('Lantern', 200), (self.char.name, self.char.level))
        self.assertEqual(({'ap': 13, 'mp': 6}, ('ap',)), (choices.minimums, choices.proposed))

    def test_an_error_and_a_second_save_from_the_same_page_keep_the_original_baseline(self):
        values = self.form(min_wp='-1', project='Lantern')
        wakfu_build_options.change(self.char, minimums={'ap': 9})
        Char.objects.filter(pk=self.char.pk).update(level=120)
        response = self.save(values, 400)
        html = response.content.decode('utf-8')
        self.assertEqual(values['baseline'], self.baseline(html))

        values.update(baseline=self.baseline(html), min_wp='3')
        self.save(values)
        self.assertEqual({'ap': 9, 'wp': 3}, self.choices().minimums)
        self.assertEqual(('Lantern', 120), (self.char.name, self.char.level))
        wakfu_build_options.change(self.char, minimums={'ap': 10, 'wp': 4})
        self.save(values)
        self.assertEqual({'ap': 10, 'wp': 3}, self.choices().minimums)

    def test_a_level_can_drop_below_a_lowest_item_level_removed_in_another_tab(self):
        wakfu_build_options.change(self.char, min_item_level=105)
        values = self.form(min_item_level='105', level='100')
        wakfu_build_options.change(self.char, min_item_level=0)

        self.save(values)
        self.assertEqual(0, self.choices().min_item_level)
        self.assertEqual(100, self.char.level)

    def test_a_level_change_keeps_a_rename_and_moves_another_levels_proposals(self):
        self.char.name = 'Iop 110'
        self.char.save()
        wakfu_build_options.change(self.char, minimums={'ap': 10, 'mp': 5}, proposed=('ap', 'mp'))
        values = self.form(level='80', min_ap='10', min_mp='5', minimums_level='110')
        wakfu_build_options.change(self.char, minimums={'ap': 13, 'mp': 5})
        Char.objects.filter(pk=self.char.pk).update(level=200, name='Lantern')

        self.save(values)
        choices = self.choices()
        self.assertEqual(('Lantern', 80), (self.char.name, self.char.level))
        self.assertEqual(({'ap': 10, 'mp': 5}, ('ap', 'mp')), (choices.minimums, choices.proposed))

    def test_two_valid_rarity_selections_cannot_leave_the_build_without_a_rarity(self):
        values = self.form(rarity=['1'], project='Lantern')
        wakfu_build_options.change(self.char, rarities_out=(0, 1))
        response = self.save(values, 400)
        self.assertIn(wakfu_build_options.RARITY, response.context['refusals'])
        self.assertEqual((0, 1), self.choices().rarities_out)
        self.assertEqual('Braise', self.char.name)

    def test_the_lowest_item_level_is_checked_against_the_level_at_the_write(self):
        values = self.form(min_item_level='105')
        read = wakfu_create_view.get_char_or_raise

        def late(request, char_id):
            char = read(request, char_id)
            Char.objects.filter(pk=char.pk).update(level=100)
            return char

        with mock.patch.object(wakfu_create_view, 'get_char_or_raise', late):
            response = self.save(values, 400)
        self.assertIn(wakfu_build_options.LOWEST_LEVEL, response.context['refusals'])
        self.assertEqual(0, self.choices().min_item_level)
        self.assertEqual(100, self.char.level)

    def test_a_missing_damaged_or_foreign_baseline_uses_the_old_form(self):
        other = make_char(self.owner, minimums={'ap': 9})
        foreign = self.baseline(self.text(self.path('project', other)))
        older = wakfu_create_view._signer(self.char).sign_object(['Braise', '', 110, {'gone': 1}])
        for token in (None, '[]', 'x' * 100000, foreign, older):
            with self.subTest(length=len(token or '')):
                wakfu_build_options.change(self.char, minimums={'ap': 10})
                self.save(wakfu_form(baseline=token, min_ap='9'))
                self.assertEqual({'ap': 9}, self.choices().minimums)
                self.save(wakfu_form(baseline=token, min_ap='-1'), 400)
                self.assertEqual({'ap': 9}, self.choices().minimums)

    def test_a_fresh_page_can_undo_the_save(self):
        self.save(self.form(min_wp='3'))
        self.assertEqual({'wp': 3}, self.choices().minimums)
        self.save(self.form(min_wp=''))
        self.assertEqual({}, self.choices().minimums)

    def test_a_rename_keeps_the_level_character_name_and_prohibition_saved_meanwhile(self):
        def meanwhile(char):
            wakfu_build_options.change(char, forbidden=(self.head,))
            char.level, char.char_name = 120, 'Ember'
            char.save()

        values = wakfu_form(project='Lantern', charname=self.char.char_name)
        self.post(wakfu_create_view, 'saveproject', values, meanwhile)
        self.assertEqual((self.head,), self.choices().forbidden)
        self.assertEqual(('Lantern', 120, 'Ember'),
                         (self.char.name, self.char.level, self.char.char_name))

    def test_a_level_change_keeps_a_name_given_meanwhile(self):
        self.char.name = wakfu_create_view.renamed('', self.char.char_class, self.char.level)
        self.char.save()
        values = wakfu_form(project=self.char.name, charname=self.char.char_name, level='115')
        self.post(wakfu_create_view, 'saveproject', values, lambda char: Char.objects.filter(
            pk=char.pk).update(name='Lantern'))
        self.char.refresh_from_db()
        self.assertEqual(('Lantern', 115), (self.char.name, self.char.level))

    def test_the_form_wins_on_the_fields_it_changed_only(self):
        def meanwhile(char):
            wakfu_build_options.change(char, minimums={'ap': 8, 'wp': 4}, budget='realistic')
            char.level = 120
            char.save()

        values = wakfu_form(project=self.char.name, charname=self.char.char_name,
                            level='115', min_ap='9')
        self.post(wakfu_create_view, 'saveproject', values, meanwhile)
        choices = self.choices()
        self.assertEqual((115, {'ap': 9, 'wp': 4}, 'realistic'),
                         (self.char.level, choices.minimums, choices.budget))

    def test_a_later_save_writes_only_what_the_caller_still_has_to_save(self):
        char = Char.objects.get(pk=self.char.pk)
        char.char_name = 'Glint'
        wakfu_build_options.change(char, forbidden=(self.head,))
        wakfu_build_options.change(self.char, forbidden=(pieces()['NECK'],))
        char.save()
        self.assertEqual((pieces()['NECK'],), self.choices().forbidden)
        self.assertEqual('Glint', self.char.char_name)

    def test_a_set_stored_meanwhile_stays(self):
        def meanwhile(char):
            wakfu_build_options.change(char, minimums={'wp': value})
            self.assertTrue(wakfu_search.keep(char, make_solution(char, value=value)))

        for value, (view, name, values) in enumerate(self.posts, 20):
            with self.subTest(name=name):
                wakfu_build_options.change(self.char, minimums={})
                self.post(view, name, values, meanwhile)
                self.assertEqual(value, self.held().value)
                self.assert_saved(name, values, value)

    def test_the_other_options_stored_meanwhile_stay(self):
        def meanwhile(char):
            wakfu_deck.store(char, wakfu_deck.Deck((), (7,)))
            wakfu_build_options.change(char, forbidden=(self.head,))

        for view, name, values in self.posts[:1] + self.posts[2:3] + self.posts[4:]:
            with self.subTest(name=name):
                self.post(view, name, values, meanwhile)
                self.char.refresh_from_db()
                self.assertEqual((7,), wakfu_deck.read(self.char).passives)

    def test_a_piece_locked_and_another_forbidden_at_once_are_both_kept(self):
        neck = pieces()['NECK']
        self.post(*self.posts[0], lambda char: wakfu_build_options.change(
            char, forbidden=(neck,)))
        self.assertEqual((((self.head, 'HEAD'),), (neck,)),
                         (self.choices().locked, self.choices().forbidden))

    def test_a_build_deleted_or_shared_meanwhile_stays_so(self):
        def meanwhile(char):
            wakfu_build_options.change(char, minimums={'wp': value})
            Char.objects.filter(pk=char.pk).update(deleted=True, link_shared=True)

        for value, (view, name, values) in enumerate(self.posts, 30):
            with self.subTest(name=name):
                Char.objects.filter(pk=self.char.pk).update(deleted=False, link_shared=False)
                wakfu_build_options.change(self.char, minimums={})
                self.post(view, name, values, meanwhile)
                self.assert_saved(name, values, value)
                self.assertEqual((True, True), Char.objects.values_list(
                    'deleted', 'link_shared').get(pk=self.char.pk))

    def test_the_settings_are_saved_and_the_build_is_dated(self):
        before = Char.objects.get(pk=self.char.pk).modified_time
        for view, name, values in self.posts:
            with self.subTest(name=name):
                self.post(view, name, values, lambda char: None)
                now = Char.objects.get(pk=self.char.pk).modified_time
                self.assertLess(before, now)
                before = now
        self.char.refresh_from_db()
        self.assertEqual(('Renamed', 100), (self.char.name, self.char.level))
        held = read_char_blob(self.char.options, {}, 'options', self.char)
        self.assertEqual({'wakfu', 'wakfu_deck', 'inventory_mode', 'inventory_folder'}, set(held))
