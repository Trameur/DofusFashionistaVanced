# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each worn piece's card offers the rune and the exo a locked piece keeps and the additions any piece may be barred from; a bar is stored by item id, reaches the solver and stays out of a version copy."""

import os
import re
from types import SimpleNamespace

from django.contrib.auth.models import User

from django.template.loader import render_to_string
from django.utils.translation import override

from chardata.models import Char
from chardata.piece_additions import (card_controls, fitting_exos, fitting_runes,
                                      model_options, offered_runes, valid_bans)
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
        self.assertEqual({}, valid_bans({self.cloak.id: [['dracorune'], {'kind': 1}]}, 'beta'))
        self.assertEqual({}, valid_bans({self.cloak.id: ['dracorune']}, 'retro'))

    def test_an_unreadable_lock_is_left_out(self):
        locked = {'hat': self.hat.id}
        for options in ({'exo_locks': {'hat': ['ap']}}, {'exo_locks': {'hat': {'ap': 1}}},
                        {'transcendence_locks': {'hat': [self.rune]}}):
            with self.subTest(options=options):
                self.assertEqual({}, model_options(options, locked, 'beta'))


class ABarAndALockOfTheSameKindTests(_Additions):

    def locked(self):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        return char

    def test_barring_transcendence_drops_the_rune_locked_on_that_piece(self):
        char = self.locked()
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        self.post(char, item_id=self.hat.id, bar='transcendence', barred='true')
        self.assertNotIn('transcendence_locks', self.blob(char))
        self.assertEqual({self.hat.id: ['transcendence']}, self.blob(char)['addition_bans'])

    def test_locking_a_rune_lifts_the_transcendence_bar_of_that_piece(self):
        char = self.locked()
        self.post(char, item_id=self.hat.id, bar='transcendence', barred='true')
        self.post(char, item_id=self.hat.id, bar='dracorune', barred='true')
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        self.assertEqual({'hat': self.rune}, self.blob(char)['transcendence_locks'])
        self.assertEqual({self.hat.id: ['dracorune']}, self.blob(char)['addition_bans'])

    def test_barring_another_piece_keeps_the_lock(self):
        char = self.locked()
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        self.post(char, item_id=self.cloak.id, bar='transcendence', barred='true')
        self.assertEqual({'hat': self.rune}, self.blob(char)['transcendence_locks'])

    def test_barring_dracorunes_drops_the_dracorune_locked_on_that_piece(self):
        from chardata import dracorune_locks
        char = Char.objects.get(id=self.locked().id)
        dracorune_locks._save(char, {'hat': 'some-variant'})
        self.post(char, item_id=self.hat.id, bar='dracorune', barred='true')
        self.assertNotIn('dracorune_locks', self.blob(char))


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
        self.assertEqual([rune['id'] for rune in offered_runes(fitting_runes('beta', self.hat),
                                                               (self.rune,))],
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

    def test_the_card_offers_the_highest_fitting_rune_of_each_stat_and_the_kept_one(self):
        fitting = fitting_runes('beta', self.hat)
        by_stat = {}
        for rune in fitting:
            by_stat.setdefault(rune['stat_key'], []).append(rune)
        stat, group = next((stat, group) for stat, group in sorted(by_stat.items())
                           if len(group) > 1)
        lowest = min(group, key=lambda rune: rune['bonus'])['id']
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        hat, = self.controls(char, worn('hat', self.hat))
        offered = [rune for rune in fitting if rune['id'] in dict(hat['runes'])]
        self.assertEqual(sorted(by_stat), sorted(rune['stat_key'] for rune in offered))
        for rune in offered:
            self.assertEqual(max(other['bonus'] for other in by_stat[rune['stat_key']]),
                             rune['bonus'])
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=lowest)
        hat, = self.controls(char, worn('hat', self.hat))
        self.assertIn(lowest, dict(hat['runes']))
        self.assertEqual(len(by_stat) + 1, len(hat['runes']))

    def test_a_guest_or_a_piece_that_takes_nothing_gets_no_controls(self):
        char = self.solved()
        hat, = self.controls(char, worn('hat', self.hat))
        item = SimpleNamespace(slot='hat', id=self.hat.id, addition_controls=hat)
        self.assertEqual('', render_to_string('chardata/solution_additions.html',
                                              {'item': item, 'is_guest': True}).strip())
        empty = SimpleNamespace(slot='hat', id=None, item_added=False)
        card_controls(char, [empty])
        self.assertIsNone(empty.addition_controls)


class TheEndpointTests(_Additions):

    def test_another_account_or_a_get_changes_nothing(self):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        before = Char.objects.get(id=char.id).options
        self.assertEqual(405, self.client.get('/beta/setpieceadditions/%d/' % char.id,
                                              {'item_id': self.cloak.id, 'bar': 'dracorune',
                                               'barred': 'true'}).status_code)
        stranger = User.objects.create_user('stranger', 's@x.test', 'pw-42-solid')
        self.client.force_login(stranger)
        for fields in (dict(item_id=self.cloak.id, bar='dracorune', barred='true'),
                       dict(slot='hat', item_id=self.hat.id, transcendence=self.rune),
                       dict(slot='hat', item_id=self.hat.id, exo=self.exo)):
            with self.subTest(fields=fields):
                self.assertEqual(403, self.post(char, **fields).status_code)
        self.assertEqual(before, Char.objects.get(id=char.id).options)


class TheCardSelectsTests(_Additions):

    def test_the_weapon_element_handler_leaves_the_addition_selects_alone(self):
        path = os.path.join(os.path.dirname(__file__), 'templates', 'chardata', 'solution.html')
        with open(path, encoding='utf-8') as handle:
            page = handle.read()
        bound = re.findall(r'\$\("([^"]*)"\)\.click\(function\(e\) \{\s*e\.stopPropagation\(\);\s*'
                           r'\}\)\.change\(function\(\) \{\s*var selects = \$\("([^"]*)"\)', page)
        self.assertEqual(1, len(bound))
        for selector in bound[0]:
            self.assertIn('.solution-weapon-forge-select', selector)
            self.assertIn(':not(.solution-additions-select)', selector)

    def test_every_select_of_a_card_has_its_label_on_the_line_above(self):
        path = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'solution.css')
        with open(path, encoding='utf-8') as handle:
            css = handle.read()
        rule = re.search(r'\.solution-weapon-forge-label\[for\]\s*\{([^}]*)\}', css)
        self.assertIsNotNone(rule)
        self.assertIn('flex: 1 0 100%', rule.group(1))
        for name in ('solution_item.html', 'solution_additions.html'):
            path = os.path.join(os.path.dirname(__file__), 'templates', 'chardata', name)
            with open(path, encoding='utf-8') as handle:
                labels = re.findall(r'<label class="solution-weapon-forge-label"[^>]*>', handle.read())
            with self.subTest(name=name):
                self.assertTrue(labels)
                self.assertTrue(all(' for="' in label for label in labels))
