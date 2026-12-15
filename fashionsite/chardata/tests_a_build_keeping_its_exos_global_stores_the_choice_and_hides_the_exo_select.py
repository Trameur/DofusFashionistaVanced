# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Where exos are placed, a build may keep them global: the choice round-trips through the options view and the setup panel, reaches the solver without the exo locks, and the card then offers no exo select while runes and bars stay."""

import json
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase

from chardata import fashion_action
from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.models import Char
from chardata.options import set_options
from chardata.piece_additions import card_controls, locked_additions
from chardata.setup_options import edit_options_context, edit_values, options_summary
from chardata.tests_a_build_page_card_sets_the_next_generation_additions_of_its_piece import worn
from chardata.tests_a_locked_piece_keeps_the_rune_and_exo_picked_for_it import _Additions
from fashionistapulp.structure import set_current_game_version


class TheExoPlacementOptionRoundTripsTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('exoglobal', 'exoglobal@test.local', 'pw-1234')
        self.client.force_login(self.owner)

    def build(self, version):
        request = RequestFactory().post('/')
        request.user = self.owner
        return create_build(request, 'Iop', 200, {'str'}, version)

    def prefix(self, version):
        return '' if version == 'dofus3' else '/' + version

    def post(self, char, version, **extra):
        return self.client.post('%s/optionspost/%d/' % (self.prefix(version), char.id),
                                dict({'ap_exo': 'yes', 'mp_exo': 'no'}, **extra))

    def stored(self, char):
        return read_char_blob(Char.objects.get(id=char.id).options, {}, 'options')

    def solver_options(self, char):
        with mock.patch.object(fashion_action, 'get_char_or_raise',
                               return_value=Char.objects.get(id=char.id)):
            return fashion_action.get_options(None, char.id)

    def test_global_is_stored_returned_and_read_back_by_the_solver(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                char = self.build(version)
                answer = json.loads(self.post(char, version, exo_placement='global').content)
                self.assertEqual('global', answer['exo_placement'])
                self.assertEqual('global', self.stored(char)['exo_placement'])
                self.assertEqual('global', self.solver_options(char)['exo_placement'])
                self.post(char, version, exo_placement='piece')
                self.assertEqual('piece', self.stored(char)['exo_placement'])
                self.assertNotIn('exo_placement', self.solver_options(char))

    def test_piece_on_a_build_that_never_chose_stores_nothing(self):
        char = self.build('dofus3')
        self.post(char, 'dofus3')
        without = Char.objects.get(id=char.id).options
        self.post(char, 'dofus3', exo_placement='piece')
        self.assertEqual(without, Char.objects.get(id=char.id).options)
        self.assertNotIn('exo_placement', self.solver_options(char))

    def test_an_unknown_value_stores_nothing(self):
        char = self.build('beta')
        self.post(char, 'beta', exo_placement='somewhere')
        self.assertNotIn('exo_placement', self.stored(char))

    def test_a_version_without_placement_ignores_the_choice(self):
        char = self.build('touch')
        self.post(char, 'touch', exo_placement='global')
        self.assertNotIn('exo_placement', self.stored(char))
        self.assertNotIn('exo_placement', self.solver_options(char))

    def test_the_build_details_panel_shows_and_stores_the_choice(self):
        char = self.build('beta')
        set_current_game_version('beta')
        self.assertEqual('piece', edit_values(Char.objects.get(id=char.id))['exo_placement'])
        response = self.client.post('/beta/optionspost/%d/' % char.id,
                                    {'ap_exo': 'yes', 'mp_exo': 'no', 'exo_placement': 'global'})
        self.assertEqual(200, response.status_code)
        char = Char.objects.get(id=char.id)
        set_current_game_version('beta')
        self.assertEqual('global', edit_values(char)['exo_placement'])
        self.assertIn('Global (+1 without a piece)', options_summary(char))
        request = RequestFactory().get('/')
        request.user = self.owner
        context = edit_options_context(request, char)
        self.assertIn(['exos', ['ap_exo', 'mp_exo', 'range_exo', 'exo_placement']],
                      context['table']['groups'])
        page = render_to_string('chardata/setup_more_options.html', {'more': context})
        self.assertIn('name="exo_placement" value="global" checked', page)
        self.assertIn('exo-placed-note', page)

    def test_the_setup_panel_offers_the_choice_only_where_exos_are_placed(self):
        for version, offered in (('dofus3', True), ('touch', False), ('retro', False)):
            with self.subTest(version=version):
                char = self.build(version)
                set_current_game_version(version)
                request = RequestFactory().get('/')
                request.user = self.owner
                page = render_to_string('chardata/setup_more_options.html',
                                        {'more': edit_options_context(request, char)})
                self.assertEqual(offered, 'name="exo_placement"' in page)


class TheCardInGlobalModeTests(_Additions):

    def controls(self, char, *items):
        card_controls(Char.objects.get(id=char.id), items)
        return [item.addition_controls for item in items]

    def keep_global(self, char):
        char = Char.objects.get(id=char.id)
        set_options(char, {'exo_placement': 'global'})
        char.save()

    def test_the_card_hides_the_exo_select_and_keeps_runes_and_bars(self):
        char = self.solved({'hat': (self.hat.id, self.rune)})
        self.lock(char, 'hat', self.hat)
        self.keep_global(char)
        hat, = self.controls(char, worn('hat', self.hat, self.rune))
        self.assertEqual([], hat['exos'])
        self.assertTrue(hat['runes'])
        self.assertEqual(['dracorune', 'transcendence'], [kind for kind, _text, _on in hat['bans']])
        item = SimpleNamespace(slot='hat', id=self.hat.id, addition_controls=hat)
        page = render_to_string('chardata/solution_additions.html', {'item': item, 'is_guest': False})
        self.assertNotIn('id="addition-exo-hat"', page)
        self.assertIn('id="addition-rune-hat"', page)

    def test_the_note_names_only_what_the_card_can_keep(self):
        both, rune, exo = ('keep a rune or an exo on it', 'keep a rune on it', 'keep an exo on it')
        for runes, exos, said in (([(1, 'Rune')], [('ap', 'AP')], both),
                                  ([(1, 'Rune')], [], rune),
                                  ([], [('ap', 'AP')], exo),
                                  ([], [], None)):
            with self.subTest(said=said):
                controls = {'locked': False, 'runes': runes, 'exos': exos, 'bans': []}
                item = SimpleNamespace(slot='hat', id=self.hat.id, addition_controls=controls)
                page = render_to_string('chardata/solution_additions.html',
                                        {'item': item, 'is_guest': False})
                self.assertEqual([said] if said else [],
                                 [text for text in (both, rune, exo) if text in page])

    def test_the_card_offers_the_exo_select_on_a_piece(self):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        hat, = self.controls(char, worn('hat', self.hat))
        self.assertTrue(hat['exos'])

    def test_a_locked_exo_is_kept_but_neither_listed_nor_sent_to_the_solver(self):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        self.post(char, slot='hat', item_id=self.hat.id, exo=self.exo)
        self.keep_global(char)
        self.assertEqual({'hat': self.exo}, self.blob(char)['exo_locks'])
        self.assertEqual({}, locked_additions(Char.objects.get(id=char.id)))
        self.assertNotIn('exo_locks', self.solver_options(char))
