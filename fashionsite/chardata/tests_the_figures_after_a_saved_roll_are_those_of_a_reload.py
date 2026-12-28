# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The figures the build page asks for after a saved roll are the ones a reload shows, for the owner alone."""

import json
import re
from html import unescape

from django.contrib.auth.models import User
from django.utils.html import strip_tags

from chardata.lock_forbid import get_stat_overrides, set_stat_overrides
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip, _prefix
from chardata.tests_a_cancelled_malus_comes_back_from_the_copied_text import malus_piece
from fashionistapulp.exo_options import exo_per_item
from fashionistapulp.structure import get_structure

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
FIGURES = ('stats_gear', 'stats_total', 'stat_caps', 'stat_sources', 'exo_points', 'piece_exos')


def words(html):
    return re.sub(r'\s+', '', unescape(strip_tags(html)))


class TheFiguresAfterASavedRollTests(_NormRoundTrip):

    def forged(self, version):
        self.version, self.structure = version, get_structure(version)
        off = 0 if exo_per_item(version) else False
        piece, stat = malus_piece(self.structure, 'range')
        char, _items = self.make([piece.ankama_id], 'Iop', {'ap_exo': off, 'mp_exo': off, 'range_exo': off})
        vitality = self.structure.get_stat_by_key('vit').id
        set_stat_overrides(char, {piece.id: {stat.id: 0, vitality: 77}})
        return char, piece, '%s/solution/%d/' % (_prefix(version), char.id)

    def test_every_figure_text_and_card_is_the_one_of_the_page(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char, piece, url = self.forged(version)
                stored = get_stat_overrides(char)
                answer = self.client.post(url, {'sheet': 1})
                sheet = json.loads(answer.content)
                page = self.client.get(url)
                self.assertEqual('no-store', answer['Cache-Control'])
                self.assertEqual({key: json.loads(page.context['%s_json' % key]) for key in FIGURES},
                                 {key: sheet[key] for key in FIGURES})
                self.assertEqual(json.loads(page.context['stat_overrides_json']), sheet['overrides'])
                self.assertEqual(page.context['share_text'], sheet['share_text'])
                self.assertEqual([piece.id], list(sheet['item_ids'].values()))
                self.assertEqual(list(sheet['item_ids']), list(sheet['cards']))
                for card in sheet['cards'].values():
                    self.assertIn('77', card)
                    self.assertIn(words(card), words(page.content.decode('utf-8')))
                char.refresh_from_db()
                self.assertEqual(stored, get_stat_overrides(char))

    def test_a_stranger_gets_what_the_page_answers_them(self):
        _char, _piece, url = self.forged('dofus3')
        self.client.force_login(User.objects.create_user('stranger', 's@test.local', 'pw-42-solid'))
        page, sheet = self.client.get(url), self.client.post(url, {'sheet': 1})
        self.assertNotEqual(200, page.status_code)
        self.assertEqual(page.status_code, sheet.status_code)
