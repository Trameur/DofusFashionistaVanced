# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A best-turn total that stands alone shows the damage the turn lands later next to it."""

import re
from unittest import mock

from django.core.cache import caches
from django.test import TestCase
from django.utils.translation import gettext, override

LANGUES = ('en', 'fr', 'es', 'pt', 'de')

# The minifier sorts attributes and squeezes spaces: find each spot by its class
TUILE = re.compile(r'<span[^>]*class="fm-sol-num-later"[^>]*>(.*?)</span>', re.S)
LIGNE_CLASSIC = re.compile(r'<span[^>]*class="solution-turn-later"[^>]*>(.*?)</span>', re.S)
CARTE = re.compile(r'<div[^>]*class="fm-sol-turn-total fm-num"[^>]*>(.*?)</div>', re.S)
COMPARE = re.compile(r'<tr[^>]*compare-best-turn-row[^>]*>(.*?)</tr>', re.S)
CELLULE = re.compile(r'<td[^>]*>(.*?)</td>', re.S)


def _texte(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()


def _stats():
    from fashionistapulp.dofus_constants import STAT_NAME_TO_KEY
    stats = {key: 0 for key in STAT_NAME_TO_KEY.values()}
    stats.update({'ap': 10, 'str': 100, 'pow': 150, 'hp': 3000})
    return stats


class _OnTheDiagnosedSet(object):
    """A solution that keeps its real items and reports the set of the Iop diagnosis: 10 AP, Strength 100, Power 150."""

    def __init__(self, solution):
        self._solution = solution

    def __getattr__(self, name):
        return getattr(self._solution, name)

    def get_stats_total(self):
        return _stats()


def _on_the_diagnosed_set(real, only_char_id=None, drop_later=False):
    def wrapped(char, solution, *args, **kwargs):
        if only_char_id is None or char.id == only_char_id:
            solution = _OnTheDiagnosedSet(solution)
        combo = real(char, solution, *args, **kwargs)
        if combo is not None and drop_later:
            combo = dict(combo, later_total=0)
        return combo
    return wrapped


class _WithAnIop(TestCase):

    def setUp(self):
        from django.contrib.auth.models import User
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw')
        self.client.force_login(self.owner)
        self.client.defaults['HTTP_USER_AGENT'] = 'Mozilla/5.0'

    def _iop(self, char_class='Iop'):
        from chardata.models import Char
        from fashionistapulp.structure import set_current_game_version
        set_current_game_version('dofus3')
        self.client.post('/import/text/', {'text': 'Twiggy Sword', 'confirm': '1',
                                           'char_class': char_class, 'level': '200'})
        return Char.objects.order_by('-id').first()


class TheResultPageTests(_WithAnIop):

    def _page(self, char, language='en', drop_later=False):
        import chardata.spells_view as spells_view
        patched = _on_the_diagnosed_set(spells_view._best_combo, drop_later=drop_later)
        with mock.patch('chardata.spells_view._best_combo', patched):
            return self.client.get('/solution/%d/' % char.id, HTTP_ACCEPT_LANGUAGE=language,
                                   follow=True)

    def test_a_turn_with_a_delayed_hit_shows_its_later_part_next_to_the_total(self):
        response = self._page(self._iop())
        page = response.content.decode('utf-8')
        self.assertEqual(668, response.context['best_turn'])
        self.assertEqual(286, response.context['best_turn_later'])
        for pattern in (TUILE, LIGNE_CLASSIC):
            found = pattern.findall(page)
            self.assertEqual(['+286 on a later turn'], [_texte(text) for text in found])
        self.assertEqual(['668 +286 on a later turn'], [_texte(text) for text in CARTE.findall(page)])

    def test_the_later_part_is_one_translated_sentence_in_every_language(self):
        char = self._iop()
        seen = {}
        for language in LANGUES:
            with self.subTest(language=language):
                with override(language):
                    expected = gettext('+%(damage)s on a later turn') % {'damage': 286}
                page = self._page(char, language).content.decode('utf-8')
                seen[language] = expected
                self.assertEqual([expected], [_texte(text) for text in LIGNE_CLASSIC.findall(page)])
                self.assertEqual([expected], [_texte(text) for text in TUILE.findall(page)])
        self.assertEqual('+286 lors d\'un tour suivant', seen['fr'])
        self.assertEqual(4, len({seen[language] for language in LANGUES if language != 'en'}))

    def test_a_turn_without_a_delayed_hit_renders_the_total_alone(self):
        response = self._page(self._iop(), drop_later=True)
        page = response.content.decode('utf-8')
        self.assertEqual(668, response.context['best_turn'])
        self.assertEqual(0, response.context['best_turn_later'])
        self.assertEqual([], TUILE.findall(page))
        self.assertEqual([], LIGNE_CLASSIC.findall(page))
        self.assertEqual(['668'], [_texte(text) for text in CARTE.findall(page)])
        self.assertNotIn('later turn', page)

    def test_a_real_turn_the_search_finds_no_delayed_hit_in_renders_the_total_alone(self):
        char = self._iop('Sacrier')
        response = self.client.get('/solution/%d/' % char.id, follow=True)
        page = response.content.decode('utf-8')
        self.assertEqual(0, response.context['best_turn_later'])
        self.assertEqual([], [cast for cast in response.context['best_turn_casts'] if cast['late']])
        self.assertEqual([], TUILE.findall(page))
        self.assertEqual([], LIGNE_CLASSIC.findall(page))
        self.assertNotIn('fm-sol-turn-later', page)
        self.assertNotIn('later turn', page)


class TheComparePageTests(_WithAnIop):

    def _page(self, first, second, language='en'):
        import chardata.spells_view as spells_view
        caches['fights'].clear()
        self.addCleanup(caches['fights'].clear)
        patched = _on_the_diagnosed_set(spells_view._best_combo, only_char_id=first.id)
        with mock.patch('chardata.spells_view._best_combo', patched):
            return self.client.get('/compare_sets/%d/%d/' % (first.id, second.id),
                                   HTTP_ACCEPT_LANGUAGE=language, follow=True)

    def _cells(self, page):
        row = COMPARE.search(page)
        self.assertIsNotNone(row, 'the best-turn row is missing')
        return [_texte(cell) for cell in CELLULE.findall(row.group(1))]

    def test_a_set_with_a_delayed_hit_shows_its_later_part_next_to_its_total(self):
        first = self._iop()
        second = self._iop()
        response = self._page(first, second)
        cells = self._cells(response.content.decode('utf-8'))
        # icon, name, set 1, set 2, diff
        self.assertEqual('668 +286 on a later turn', cells[2])
        self.assertEqual(286, response.context['best_turn_later_by_char'][first.id])

    def test_the_set_without_one_reads_as_before_and_the_diff_is_said_with_the_later_part_too(self):
        first = self._iop()
        second = self._iop('Sacrier')
        response = self._page(first, second)
        cells = self._cells(response.content.decode('utf-8'))
        shown = response.context['best_turn_by_char']
        self.assertEqual(0, response.context['best_turn_later_by_char'][second.id])
        self.assertEqual(str(shown[second.id]), cells[3])
        self.assertEqual('%d %+d in all' % (shown[second.id] - 668, shown[second.id] - 668 - 286), cells[4])
        self.assertEqual(shown[second.id] - 668, response.context['best_turn_diff'])

    def test_the_compare_row_is_one_translated_sentence_in_french(self):
        first = self._iop()
        second = self._iop()
        cells = self._cells(self._page(first, second, 'fr').content.decode('utf-8'))
        self.assertEqual('668 +286 lors d\'un tour suivant', cells[2])
