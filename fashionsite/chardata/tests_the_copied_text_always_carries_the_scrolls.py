# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build copied as text comes back with the same points and scrolls in every version, and a text without scrolls says so."""

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import RequestFactory, TestCase

from chardata.models import Char, CharBaseStats
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.util import get_stats_and_scrolled
from chardata.wear_conditions import reasons_not_worn
from fashionistapulp.dofus_constants import STATS_NAMES, max_scroll_for_version
from fashionistapulp.game_versions import version_keys
from fashionistapulp.structure import get_structure, set_current_game_version

NAMES = [name for name, _key in STATS_NAMES]


class CopiedScrollsTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(User.objects.create_user('scroller', 'scroller@test.local', 'pw-42-scroll'))

    def _post(self, version, text, **more):
        prefix = '' if version == 'dofus3' else '/' + version
        return self.client.post(prefix + '/import/text/',
                                dict({'text': text, 'char_class': 'Cra', 'level': '200'}, **more),
                                HTTP_ACCEPT_LANGUAGE='en')

    def _import(self, version, text):
        before = set(Char.objects.values_list('id', flat=True))
        answer = self._post(version, text, confirm='1')
        self.assertEqual(302, answer.status_code)
        return Char.objects.exclude(id__in=before).get()

    def _gear(self, version):
        set_current_game_version(version)
        structure = get_structure(version)
        return '\n'.join(structure.get_item_name_in_language(next(
            item for item in structure.types[200][kind]
            if not item.removed and not reasons_not_worn(version, item, gender=0, char_name='')), 'en')
            for kind in ('Hat', 'Cloak', 'Belt'))

    def _set(self, char, points, scrolls):
        for name in NAMES:
            CharBaseStats.objects.filter(char=char, stat=name).update(
                total_value=points.get(name, 0) + scrolls[name], scrolled_value=scrolls[name])

    def _copied(self, char):
        set_current_game_version(char.game_version)
        return _build_share_text(RequestFactory().get('/'), char, get_solution(char))

    def test_a_private_build_comes_back_the_same_in_every_version(self):
        for version in version_keys():
            top = max_scroll_for_version(version, 200)
            for scrolls in ([top] * 6, [top, 0, 25, 0, top, 1], [0] * 6):
                with self.subTest(version=version, scrolls=scrolls):
                    char = self._import(version, self._gear(version))
                    char.link_shared = False
                    char.save()
                    self._set(char, {'Vitality': 120, 'Strength': 300}, dict(zip(NAMES, scrolls)))
                    text = self._copied(char)
                    self.assertNotIn('/s/', text)
                    back = self._import(version, text)
                    self.assertEqual(get_stats_and_scrolled(char), get_stats_and_scrolled(back), text)

    def test_an_older_text_without_scrolls_keeps_them_full_where_it_has_points(self):
        char = self._import('dofus3', self._gear('dofus3') + '\nPoints: Vitality 101 / Strength 50')
        spent, scrolled = get_stats_and_scrolled(char)
        self.assertEqual((101, 50), (spent['Vitality'], spent['Strength']))
        self.assertEqual([100] * 6, [scrolled[name] for name in NAMES])

    def test_a_scroll_written_as_zero_is_zero(self):
        char = self._import('dofus3', self._gear('dofus3') + '\nScrolls: Vitality 0 / Strength 40')
        _spent, scrolled = get_stats_and_scrolled(char)
        self.assertEqual([0, 100, 40, 100, 100, 100],
                         [scrolled[name] for name in ('Vitality', 'Wisdom', 'Strength', 'Intelligence',
                                                      'Chance', 'Agility')])

    def test_the_preview_says_when_the_scrolls_are_not_in_the_text(self):
        gear = self._gear('dofus3')
        for more, sentence in (
                ('', 'every characteristic is fully scrolled'),
                ('\nPoints: Vitality 101', 'every characteristic is fully scrolled'),
                ('\nScrolls: Vitality 100 / Wisdom 0 / Strength 3 / Intelligence 0',
                 'Scrolls not given for Chance, Agility: fully scrolled')):
            with self.subTest(more=more):
                page = self._post('dofus3', gear + more).content.decode()
                self.assertIn('id="import-scrolls-not-given"', page)
                self.assertIn(sentence, page)
        full = '\nScrolls: ' + ' / '.join('%s 0' % name for name in NAMES)
        self.assertNotIn('import-scrolls-not-given', self._post('dofus3', gear + full).content.decode())
