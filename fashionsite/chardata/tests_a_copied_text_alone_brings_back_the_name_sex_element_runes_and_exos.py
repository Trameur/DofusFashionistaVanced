# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The text copied from a private build brings back its name, sex, weapon element, runes, placed exo and TemporiX rules."""

import re

from chardata.complete_build_fixtures import CompleteBuildTestCase
from chardata.models import Char
from chardata.piece_additions import fitting_exos, fitting_runes
from chardata.solution import get_solution
from chardata.tests_an_exported_build_comes_back_the_same import BROWSER, _prefix
from chardata.text_build_import import read_items
from fashionistapulp.model import readable_transcendence_runes
from fashionistapulp.structure import get_structure

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class TheCopiedTextAloneTests(CompleteBuildTestCase):

    def _text(self, char, language):
        Char.objects.filter(id=char.id).update(link_shared=False)
        self.client.cookies['django_language'] = language
        page = self.client.get('%s/solution/%d/' % (_prefix(char.game_version), char.id),
                               HTTP_USER_AGENT=BROWSER, HTTP_ACCEPT_LANGUAGE=language)
        self.client.cookies['django_language'] = 'en'
        return page.context['share_text']

    def test_every_version_comes_back_the_same(self):
        for game in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            with self.subTest(game):
                char, held = self.complete(game)
                preview, copied = self.paste(game, self._text(char, 'en'))
                self.assertEqual([], preview.context['ignored'])
                self.assertEqual(held, self.held_by(copied))
                self.same_beside_the_pieces(char, copied)
                self.assertEqual(get_solution(char).get_stats_total(),
                                 get_solution(copied).get_stats_total())
                self.assertContains(preview, 'id="import-text-beside"')

    def test_every_language_is_read(self):
        for game in ('dofus3', 'touch', 'retro'):
            char, held = self.complete(game)
            for language in LANGUAGES:
                with self.subTest(game=game, language=language):
                    read = read_items(self._text(char, language), game, language)
                    self.assertEqual([], read['ignored'])
                    self.assertEqual((char.name, 1), (read['name'], read['gender']))
                    self.assertEqual({key: pair for key, pair in held.items()},
                                     {key: read[key][0] for key in held})
                    self.assertTrue(read['weapon_forge'])
                    self.assertIs(game == 'touch', read['temporix'])

    def test_a_rune_the_piece_cannot_hold_is_listed_as_unread(self):
        char, _held = self.complete('dofus3')
        text = self._text(char, 'en')
        structure = get_structure('dofus3')
        hat = next(line for line in text.splitlines() if line.startswith('Hat:'))
        item = structure.get_item_by_name(hat.partition(': ')[2])
        fitting = {rune['id'] for rune in fitting_runes('dofus3', item)}
        rune = next(rune for rune in readable_transcendence_runes('dofus3')
                    if rune['id'] not in fitting)
        line = '%s: +%d %s' % (rune['names']['en'], rune['bonus'],
                               structure.get_stat_by_key(rune['stat_key']).name)
        read = read_items('My Iop - Iop lvl 200\n%s\n%s' % (hat, line), 'dofus3', 'en')
        self.assertEqual(([], [line]), (read['transcendences'], read['ignored']))

    def test_the_exo_line_of_a_piece_adds_one_point_and_only_where_the_piece_has_none(self):
        structure = get_structure('dofus3')
        ap = structure.get_stat_by_key('ap').id
        hats = [item for item in structure.types[200]['Hat'] if not item.removed]
        bare = next(item for item in hats if ap not in dict(item.stats)).name
        with_ap = next(item for item in hats if ap in dict(item.stats)).name
        for game, hat, lines, placed, unread in (
                ('dofus3', bare, ['Exo: AP 1'], ['ap'], []),
                ('dofus3', bare, ['Exo: AP 5'], [], ['Exo: AP 5']),
                ('dofus3', bare, ['+1 AP', 'Exo: AP 1'], [], ['Exo: AP 1']),
                ('dofus3', with_ap, ['Exo: AP 1'], [], ['Exo: AP 1'])):
            with self.subTest(hat=hat, lines=lines):
                read = read_items('My Iop - Iop lvl 200\nHat: %s\n%s' % (hat, '\n'.join(lines)), game, 'en')
                self.assertEqual((placed, unread),
                                 ([key for _item_id, key in read['placed_exos']], read['ignored']))

    def test_a_roll_no_piece_reaches_stays_refused_beside_an_exo_line(self):
        hat = next(item for item in get_structure('dofus3').types[200]['Hat']
                   if not item.removed and {'ap', 'mp'} <= set(fitting_exos('dofus3', item))).name
        read = read_items('My Iop - Iop lvl 200\nHat: %s\n+9 AP\nExo: MP 1' % hat, 'dofus3', 'en')
        self.assertEqual({}, read['overrides'])
        self.assertEqual(['ap'], [roll['key'] for roll in read['refused_rolls']])
        self.assertEqual(['mp'], [key for _item_id, key in read['placed_exos']])

    def test_a_male_build_and_a_build_named_after_its_class_say_nothing_more(self):
        char, _held = self.complete('dofus3')
        Char.objects.filter(id=char.id).update(gender=0)
        text = self._text(char, 'en')
        self.assertNotIn('Sex:', text)
        read = read_items(re.sub('^[^-]+', 'Iop ', text), 'dofus3', 'en')
        self.assertIsNone(read['name'])
        self.assertIsNone(read['gender'])
