# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each worn piece's card offers the rune and the exo a locked piece keeps and the additions any piece may be barred from; a bar is stored by item id, reaches the solver and stays out of a version copy."""

from types import SimpleNamespace

from django.template.loader import render_to_string
from django.utils.translation import override

from chardata.models import Char
from chardata.piece_additions import card_controls, fitting_exos, fitting_runes, valid_bans
from chardata.tests_a_locked_piece_keeps_the_rune_and_exo_picked_for_it import _Additions
from chardata.version_copy import _without_source_options


def worn(slot, item, rune=None, exo=None):
    return SimpleNamespace(slot=slot, id=item.id, item_added=True,
                           transcendence_rune={'id': rune} if rune else None, assumed_exo=exo)


class BarringAPieceFromAnAdditionTests(_Additions):

    def test_a_bar_is_stored_by_item_id_and_lifted(self):
        char = self.solved()
        self.assertEqual(200, self.post(char, item_id=self.cloak.id, bar='dracorune',
                                        barred='true').status_code)
        self.post(char, item_id=self.cloak.id, bar='transcendence', barred='true')
        self.assertEqual({self.cloak.id: ['dracorune', 'transcendence']},
                         self.blob(char)['addition_bans'])
        self.post(char, item_id=self.cloak.id, bar='dracorune', barred='false')
        self.assertEqual({self.cloak.id: ['transcendence']}, self.blob(char)['addition_bans'])
        self.post(char, item_id=self.cloak.id, bar='transcendence', barred='false')
        self.assertNotIn('addition_bans', self.blob(char))

    def test_an_unknown_kind_or_piece_is_refused(self):
        char = self.solved()
        for fields in (dict(item_id=self.cloak.id, bar='exo', barred='true'),
                       dict(item_id=-3, bar='dracorune', barred='true'),
                       dict(item_id='', bar='dracorune', barred='true')):
            with self.subTest(fields=fields):
                self.assertEqual(400, self.post(char, **fields).status_code)
        self.assertNotIn('addition_bans', self.blob(char))

    def test_a_bar_reaches_the_solver_and_a_version_copy_leaves_it(self):
        char = self.solved()
        self.post(char, item_id=self.cloak.id, bar='dracorune', barred='true')
        self.assertEqual({self.cloak.id: ['dracorune']},
                         self.solver_options(char)['addition_bans'])
        self.assertNotIn('addition_bans', _without_source_options(self.blob(char)))

    def test_an_unreadable_bar_is_left_out(self):
        self.assertEqual({}, valid_bans({'1': ['dracorune'], self.cloak.id: 'dracorune',
                                         -3: ['dracorune'], True: ['dracorune']}, 'beta'))
        self.assertEqual({}, valid_bans({self.cloak.id: ['dracorune']}, 'retro'))


class TheCardControlsTests(_Additions):

    def controls(self, char, *items):
        card_controls(Char.objects.get(id=char.id), items)
        return [item.addition_controls for item in items]

    def test_a_locked_piece_shows_its_kept_rune_and_the_solved_one(self):
        char = self.solved({'hat': (self.hat.id, self.rune)})
        self.lock(char, 'hat', self.hat)
        hat, cloak = self.controls(char, worn('hat', self.hat, self.rune), worn('cloak', self.cloak))
        self.assertTrue(hat['locked'])
        self.assertEqual(self.rune, hat['rune'])
        self.assertEqual(self.rune, hat['solved_rune'])
        self.assertEqual([rune['id'] for rune in fitting_runes('beta', self.hat)],
                         [value for value, _text in hat['runes']])
        self.assertEqual(fitting_exos('beta', self.hat), [value for value, _text in hat['exos']])
        self.assertFalse(cloak['locked'])
        self.assertEqual('', cloak['rune'])
        self.assertEqual(['dracorune', 'transcendence'], [kind for kind, _text, _on in cloak['bans']])

    def test_the_card_renders_its_selects_and_bars(self):
        char = self.solved({'hat': (self.hat.id, self.rune)})
        self.lock(char, 'hat', self.hat)
        self.post(char, item_id=self.hat.id, bar='dracorune', barred='true')
        hat, = self.controls(char, worn('hat', self.hat, self.rune))
        item = SimpleNamespace(slot='hat', id=self.hat.id, addition_controls=hat)
        with override('fr'):
            page = render_to_string('chardata/solution_additions.html',
                                    {'item': item, 'is_guest': False})
        self.assertIn('Prochaine génération', page)
        self.assertIn('id="addition-rune-hat"', page)
        self.assertIn('value="%d" selected' % self.rune, page)
        self.assertIn('id="addition-exo-hat"', page)
        self.assertIn('data-bar="dracorune" checked', page)
        self.assertIn('data-bar="transcendence">', page)
        self.assertNotIn('disabled', page)

    def test_a_guest_or_a_piece_that_takes_nothing_gets_no_controls(self):
        char = self.solved()
        hat, = self.controls(char, worn('hat', self.hat))
        item = SimpleNamespace(slot='hat', id=self.hat.id, addition_controls=hat)
        self.assertEqual('', render_to_string('chardata/solution_additions.html',
                                              {'item': item, 'is_guest': True}).strip())
        empty = SimpleNamespace(slot='hat', id=None, item_added=False)
        card_controls(char, [empty])
        self.assertIsNone(empty.addition_controls)
