# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The share text writes each piece's rolls and exos and the build's exo options, and the text import reads them back."""

import os

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import RequestFactory, TestCase
from django.utils import translation

from chardata.lock_forbid import get_stat_overrides, set_stat_overrides
from chardata.models import Char
from chardata.options import get_options, set_options
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.stat_range import get_stat_range
from chardata.text_build_import import read_items
from chardata.wear_conditions import reasons_not_worn
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure, set_current_game_version

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')

_EXOS = {'ap_exo': True, 'mp_exo': False, 'range_exo': True}


def _first(structure, type_name, test):
    """The first piece of that type anyone can wear that passes the test."""
    return next(item for item in structure.types[200][type_name]
                if not item.removed and item.stats and test(item)
                and not reasons_not_worn(structure.game_version, item,
                                         gender=0, char_name=''))


class _RolledBuild(TestCase):

    version = 'dofus3'
    exos = _EXOS

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(self.version)
        self.structure = structure = get_structure(self.version)
        stat = structure.get_stat_by_key
        self.hat = _first(structure, 'Hat', lambda item: any(
            get_stat_range(item, stat_id) for stat_id, _value in item.stats))
        self.cloak = _first(structure, 'Cloak', lambda item: True)
        self.belt = _first(structure, 'Belt', lambda item: stat('wis').id
                           not in dict(item.stats))
        self.owner = User.objects.create_user('roller', 'roller@test.local',
                                              'pw-42-rolled')
        self.client.force_login(self.owner)
        self.char = self._import(self._plain_text(), 'en')
        self.char.link_shared = False
        self.char.save()
        own = dict(self.hat.stats)
        ranged = next(stat_id for stat_id, _value in self.hat.stats
                      if get_stat_range(self.hat, stat_id))
        self.rolls = {
            # An AP exo on top of the hat's own AP, and one stat at its lowest
            self.hat.id: {stat('ap').id: own.get(stat('ap').id, 0) + 1,
                          ranged: get_stat_range(self.hat, ranged)[0]},
            # A percent line and a line the belt does not have
            self.cloak.id: {stat('fireresper').id: 7},
            self.belt.id: {stat('wis').id: 25},
        }
        set_stat_overrides(self.char, self.rolls)
        options = get_options(self.char)
        options.update(self.exos)
        set_options(self.char, options)
        self.char.save()

    def _plain_text(self):
        return '\n'.join(self.structure.get_item_name_in_language(item, 'en')
                         for item in (self.hat, self.cloak, self.belt))

    def _import(self, text, language):
        prefix = '' if self.version == 'dofus3' else '/' + self.version
        url = ('%s/import/text/' % prefix if language == 'en'
               else '/%s%s/import/text/' % (language, prefix))
        answer = self.client.post(url, {'text': text, 'confirm': '1',
                                        'char_class': 'Iop', 'level': '200'})
        self.assertEqual(302, answer.status_code)
        return Char.objects.order_by('-id').first()

    def _share_text(self, language):
        char = Char.objects.get(id=self.char.id)
        with translation.override(language):
            return _build_share_text(RequestFactory().get('/'), char,
                                     get_solution(char))

    def _exo_options(self, char):
        options = get_options(char)
        return {option: options.get(option) for option in self.exos}


class TheShareTextWritesTheRollsTests(_RolledBuild):

    def test_the_hat_line_is_followed_by_its_ap_exo_in_every_language(self):
        ap = self.structure.get_stat_by_key('ap')
        exo = self.rolls[self.hat.id][ap.id]
        for language in LANGUAGES:
            with self.subTest(language=language), translation.override(language):
                lines = self._share_text(language).splitlines()
                name = self.hat.localized_names[language]
                at = next(i for i, line in enumerate(lines) if line.endswith(name))
                self.assertIn('  +%d %s' % (exo, translation.gettext('AP')),
                              lines[at + 1:at + 3])

    def test_the_exo_options_line_names_each_option_in_every_language(self):
        for language in LANGUAGES:
            with self.subTest(language=language), translation.override(language):
                expected = '%s: %s 1 / %s 0 / %s 1' % (
                    translation.gettext('Exos'), translation.gettext('AP'),
                    translation.gettext('MP'), translation.gettext('Range'))
                self.assertIn(expected, self._share_text(language).splitlines())


class TheTextImportReadsTheRollsBackTests(_RolledBuild):

    def test_read_items_gives_back_every_roll_and_exo_option_in_every_language(self):
        for language in LANGUAGES:
            with self.subTest(language=language), translation.override(language):
                read = read_items(self._share_text(language), self.version, language)
                self.assertEqual(self.rolls, read['overrides'])
                self.assertEqual([], read['refused_rolls'])
                self.assertEqual({'ap_exo': 1, 'mp_exo': 0, 'range_exo': 1},
                                 read['exo_options'])

    def test_the_confirmed_import_keeps_the_rolls_and_the_exo_options(self):
        for language in ('fr', 'de'):
            with self.subTest(language=language):
                copy = self._import(self._share_text(language), language)
                self.assertNotEqual(self.char.id, copy.id)
                self.assertEqual(self.rolls, get_stat_overrides(copy))
                self.assertEqual(self.exos, self._exo_options(copy))

    def test_the_preview_says_which_exo_options_it_sets(self):
        answer = self.client.post('/import/text/', {'text': self._share_text('en')})
        self.assertEqual(['AP', 'Range'], answer.context['text_exos'])


class AnOldTextStillImportsAsBeforeTests(_RolledBuild):

    def test_a_text_without_rolls_or_exo_line_reads_none(self):
        read = read_items(self._plain_text(), self.version, 'en')
        self.assertEqual({}, read['overrides'])
        self.assertIsNone(read['exo_options'])

    def test_a_text_without_an_exo_line_keeps_a_new_builds_exo_options(self):
        copy = self._import(self._plain_text(), 'en')
        self.assertEqual({'ap_exo': True, 'mp_exo': True, 'range_exo': None},
                         self._exo_options(copy))
        self.assertEqual({}, get_stat_overrides(copy))

    def test_a_pasted_line_the_piece_lacks_is_still_refused_without_our_header(self):
        text = '\n'.join((self.structure.get_item_name_in_language(self.belt, 'en'),
                          '+25 Wisdom'))
        read = read_items(text, self.version, 'en')
        self.assertEqual({}, read['overrides'])
        self.assertEqual(1, len(read['refused_rolls']))


class ARetroTextCarriesExoCountsTests(_RolledBuild):

    version = 'retro'
    exos = {'ap_exo': 2, 'mp_exo': 0, 'range_exo': 1}

    def setUp(self):
        if not os.path.exists(get_items_db_path('retro')):
            self.skipTest('no retro database')
        super().setUp()

    def test_the_counts_come_back(self):
        copy = self._import(self._share_text('es'), 'es')
        self.assertEqual(self.exos, self._exo_options(copy))
