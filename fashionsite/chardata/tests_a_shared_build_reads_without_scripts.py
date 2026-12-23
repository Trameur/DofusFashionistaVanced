# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A shared build page gives its figures and its pieces to a reader that runs no script."""
import json
import re

from django.test import TestCase

from chardata.solution import get_solution
from chardata.solution_view import _shared_build_jsonld, _shown_figures, shared_build_path
from chardata.tests_the_gallery_shows_the_proof import _build_partage


class _Worn:
    def get_stats_total(self):
        return {'ap': 12, 'mp': 6, 'range': 3, 'vit': 3500}

    def get_stats_base(self):
        return {'vit': 100}


class ASharedBuildReadsWithoutScriptsTests(TestCase):

    def _page(self, char, prefix=''):
        response = self.client.get(prefix + shared_build_path(char))
        self.assertEqual(200, response.status_code)
        html = response.content.decode('utf-8')
        data = [json.loads(block) for block in re.findall(
            r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
        return re.sub(r'<script\b.*?</script>', '', html, flags=re.S), data

    def test_the_header_and_the_table_hold_the_totals(self):
        char = _build_partage('Lisible')
        totals = get_solution(char).get_stats_total()
        html, _data = self._page(char)
        for key in ('ap', 'mp', 'range', 'hp'):
            head = re.search(r'data-fm-stat="%s"[^>]*>([^<]*)</span>' % key, html).group(1)
            row = re.search(r'<td[^>]*name="stat_value_%s"[^>]*>([^<]*)' % key, html).group(1)
            self.assertEqual(head.strip(), row.strip(), key)
            self.assertEqual(totals[key], sum(
                int(part.replace(',', '')) for part in head.split('+')), key)
        for key in ('vit', 'str', 'neutresper'):
            row = re.search(r'<td[^>]*name="stat_value_%s"[^>]*>([^<]*)' % key, html).group(1)
            self.assertEqual(totals[key], int(row.strip().replace(',', '')), key)
        self.assertRegex(html, r'<td[^>]*name="stat_value_base_vit"[^>]*>\s*\d')
        self.assertNotIn('>None<', html)

    def test_the_game_is_named_in_full_on_every_version(self):
        char = _build_partage('Lisible')
        for version, name in (('retro', 'Dofus Retro'), ('dofus3', 'Dofus 3')):
            char.game_version = version
            data = json.loads(_shared_build_jsonld(char, 'Cra', '', '', None))
            self.assertEqual(name, data['about']['name'])
            self.assertEqual('Lisible', data['name'])

    def test_an_exo_is_written_apart_as_the_script_does(self):
        for points, options, expected in (
                ('null', {'ap_exo': True, 'mp_exo': 'gelano'}, ('11+1', '6', '3')),
                ('{"ap": 2, "mp": 0}', {'range_exo': True}, ('10+2', '6', '3')),
                ('null', {}, ('12', '6', '3'))):
            totals, base = _shown_figures(_Worn(), {
                'exo_points_json': points, 'options_json': json.dumps(options)})
            self.assertEqual(expected, (totals['ap'], totals['mp'], totals['range']))
        self.assertEqual({'vit': '100'}, base)

    def test_the_structured_data_lists_the_pieces_with_their_pages(self):
        char = _build_partage('Lisible </script><b>')
        _html, data = self._page(char)
        work = next(entry for entry in data if entry['@type'] == 'CreativeWork')
        self.assertEqual('Lisible </script><b>', work['name'])
        self.assertEqual({'@type': 'VideoGame', 'name': 'Dofus 3'}, work['about'])
        self.assertIn('200', work['description'])
        pieces = work['mainEntity']['itemListElement']
        self.assertEqual(1, len(pieces))
        path = pieces[0]['url'].replace('https://dofusfashionista.gg', '')
        page = self.client.get(path)
        self.assertEqual(200, page.status_code)
        self.assertIn(pieces[0]['name'], page.content.decode('utf-8'))
