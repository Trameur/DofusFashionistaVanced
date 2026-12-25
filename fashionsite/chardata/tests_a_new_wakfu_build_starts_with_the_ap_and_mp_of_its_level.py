# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A new Wakfu build starts with the AP and MP of its level; a stored build keeps its own."""

import json
import re
from html import unescape

from chardata import wakfu_build_options as options
from chardata import wakfu_search, wakfu_solution
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from chardata.wakfu_solution_view import FAILURES
from fashionistapulp import wakfu_closest
from fashionistapulp.structure import get_structure

HELP = 'what published builds of your level usually have'
PROVEN_OUT = 'and written by the creation page from your level: '
SUSPECTED = 'Written by the creation page from your level: '


class ANewWakfuBuildStartsWithTheApAndMpOfItsLevelTests(ResultPageCase):
    def written(self, path):
        """{stat: value} of the minimum fields of a setup page."""
        html = self.client.get(path).content.decode('utf-8')
        found = {}
        for tag in re.findall(r'<input[^>]*name="min_[a-z]+"[^>]*>', html):
            key = re.search(r'name="min_([a-z]+)"', tag).group(1)
            value = re.search(r'value="([^"]*)"', tag)
            if key in options.MINIMUM_STATS:
                found[key] = value.group(1) if value else ''
        return html, found

    def created(self, **fields):
        self.assertEqual(302, self.client.post(
            '/wakfu/createproject/', wakfu_form(**fields)).status_code)
        self.char = type(self.char).objects.latest('pk')
        return options.read(self.char)

    def test_the_creation_page_writes_the_values_of_the_level_it_shows(self):
        html, found = self.written('/wakfu/setup/')
        top = options.top_level(get_structure('wakfu'))
        wanted = {key: '' for key in options.MINIMUM_STATS}
        wanted.update({key: str(value) for key, value in options.starting_minimums(top).items()})
        self.assertEqual(wanted, found)
        self.assertIn(HELP, html)
        table = re.search(r'data-by-level=(["\'])(.*?)\1', html).group(2)
        self.assertEqual({str(level): page for level, page in options.STARTING_MINIMUMS.items()},
                         json.loads(unescape(table)))

    def test_the_settings_of_a_stored_build_show_only_its_own_minimums(self):
        html, found = self.written('/wakfu/project/%d/' % self.char.pk)
        self.assertEqual({key: '' for key in options.MINIMUM_STATS}, found)
        self.assertNotIn(HELP, html)
        self.assertNotIn('data-by-level', html)

    def test_only_a_value_left_as_written_is_the_pages_own(self):
        level = 200
        page = options.starting_minimums(level)
        self.assertEqual({'ap', 'mp'}, set(page))
        kept = self.created(level=str(level), min_ap=str(page['ap'] - 1), min_mp=str(page['mp']))
        self.assertEqual(({'ap': page['ap'] - 1, 'mp': page['mp']}, ('mp',)),
                         (kept.minimums, kept.proposed))
        emptied = self.created(level=str(level))
        self.assertEqual(({}, ()), (emptied.minimums, emptied.proposed))

    def test_a_value_changed_in_the_settings_becomes_the_players(self):
        page = options.starting_minimums(200)
        fields = {'level': '200', 'min_ap': str(page['ap']), 'min_mp': str(page['mp'])}
        self.assertEqual(('ap', 'mp'), self.created(**fields).proposed)
        fields['min_mp'] = str(page['mp'] - 1)
        self.client.post('/wakfu/saveproject/%d/' % self.char.pk, wakfu_form(**fields))
        self.char.refresh_from_db()
        saved = options.read(self.char)
        self.assertEqual(page['mp'] - 1, saved.minimums['mp'])
        self.assertEqual(('ap',), saved.proposed)

    def saved_at(self, level, **fields):
        """(minimums, proposed) once the settings of the build are saved at that level."""
        response = self.client.post('/wakfu/saveproject/%d/' % self.char.pk,
                                    wakfu_form(level=str(level), **fields), follow=True)
        self.assertEqual(200, response.status_code)
        self.page = response.content.decode('utf-8')
        self.char.refresh_from_db()
        held = options.read(self.char)
        return held.minimums, held.proposed

    def test_a_value_the_page_wrote_follows_a_new_level_and_the_page_says_so(self):
        page = {level: options.starting_minimums(level) for level in (230, 80)}
        self.created(level='230', min_ap=str(page[230]['ap']), min_mp=str(page[230]['mp']))
        posted = {'min_ap': str(page[230]['ap']), 'min_mp': str(page[230]['mp'])}
        self.assertEqual((page[80], ('ap', 'mp')), self.saved_at(80, **posted))
        self.assertIn('follow your new level: ', self.page)
        self.assertEqual(({}, ()), self.saved_at(20, min_ap=str(page[80]['ap']),
                                                 min_mp=str(page[80]['mp'])))
        self.assertIn('the site had written are gone', self.page)
        self.assertEqual((page[230], ('ap', 'mp')), self.saved_at(230))

    def test_the_name_the_site_made_up_follows_the_level_and_one_of_the_player_stays(self):
        self.created(level='230', project='')
        self.assertEqual('Iop 230', self.char.name)
        self.saved_at(50, project='Iop 230')
        self.assertEqual('Iop 50', self.char.name)
        self.assertIn('value="Iop 50"', self.page)
        self.char.name = 'Iop 230 copy'
        self.char.save()
        self.assertIn('value="Iop 50 copy"', self.client.get(
            '/wakfu/project/%d/' % self.char.pk).content.decode('utf-8'))
        self.saved_at(80, project='Iop de feu 230')
        self.assertEqual('Iop de feu 230', self.char.name)

    def test_a_typed_minimum_stays_when_the_level_changes(self):
        page = options.starting_minimums(230)
        self.created(level='230', min_ap=str(page['ap'] - 1), min_mp=str(page['mp']), min_wp='6')
        minimums, proposed = self.saved_at(80, min_ap=str(page['ap'] - 1),
                                           min_mp=str(page['mp']), min_wp='6')
        self.assertEqual({'ap': page['ap'] - 1, 'wp': 6,
                          'mp': options.starting_minimums(80)['mp']}, minimums)
        self.assertEqual(('mp',), proposed)
        self.assertEqual(({'ap': page['ap'] - 1, 'wp': 6}, ()), self.saved_at(
            20, min_ap=str(page['ap'] - 1), min_mp=str(minimums['mp']), min_wp='6'))
        self.assertIn('are gone: it writes none for this level or role. The ones you typed stay: '
                      'AP %d, WP 6.' % (page['ap'] - 1), self.page)
        self.created(level='230', min_ap=str(page['ap']), min_mp='3')
        self.saved_at(80, min_ap=str(page['ap']), min_mp='3')
        self.assertRegex(self.page, r'your new level: AP \d+\. The ones you typed stay: MP 3\.')
        self.created(level='230')
        self.assertEqual(({}, ()), self.saved_at(80))
        self.assertNotIn('the site had written', self.page)

    def test_a_value_typed_on_a_form_that_followed_the_level_stays(self):
        page = options.starting_minimums(230)
        fields = {'min_ap': str(page['ap']), 'min_mp': str(page['mp'])}
        self.created(level='230', **fields)
        low = options.starting_minimums(80)
        minimums, proposed = self.saved_at(80, minimums_level='80', min_ap=str(page['ap']),
                                           min_mp=str(low['mp']))
        self.assertEqual(({'ap': page['ap'], 'mp': low['mp']}, ('mp',)), (minimums, proposed))

    def test_the_minimums_of_a_build_whose_level_stays_never_move(self):
        self.char = make_char(self.owner, level=230, minimums={'ap': 11, 'mp': 4},
                              proposed=('ap', 'mp'))
        self.assertEqual(({'ap': 11, 'mp': 4}, ('ap', 'mp')),
                         self.saved_at(230, min_ap='11', min_mp='4'))
        self.assertNotIn('the site had written', self.page)

    def test_the_settings_of_a_build_with_values_of_the_page_can_follow_the_level(self):
        self.char = make_char(self.owner, level=230, minimums={'ap': 13, 'mp': 4},
                              proposed=('ap',))
        html, _found = self.written('/wakfu/project/%d/' % self.char.pk)
        self.assertIn('data-followed="ap"', html)
        self.assertIn('data-stored-level="230"', html)

    def test_a_mule_and_a_level_without_published_builds_start_with_nothing(self):
        self.assertEqual({}, options.starting_minimums(min(options.STARTING_MINIMUMS) - 1))
        self.assertEqual({}, options.starting_minimums(245, 'mule'))

    def test_the_values_never_drop_as_the_level_rises(self):
        rows = [row for _level, row in sorted(options.STARTING_MINIMUMS.items())]
        for lower, higher in zip(rows, rows[1:]):
            for key in lower:
                self.assertLessEqual(lower[key], higher[key])

    def test_a_set_without_relic_nor_epic_reaches_each_value_at_its_lowest_level(self):
        structure = get_structure('wakfu')
        for level, page in options.STARTING_MINIMUMS.items():
            with self.subTest(level=level):
                choices = options.WakfuChoices(
                    class_id=8, preset='damage_melee_single', elements=('fire',),
                    budget=options.ACCESSIBLE, minimums=page)
                self.assertEqual((page, None), wakfu_closest.nearest_minimums(
                    structure, seconds=150, **options.solve_arguments(structure, level, choices)))

    def test_the_value_of_the_page_gives_way_before_the_one_a_player_typed(self):
        char = make_char(self.owner, level=50, minimums={'ap': 10, 'mp': 20, 'wp': 7},
                         proposed=('ap', 'mp'))
        reachable, _reason = wakfu_search._reachable(
            wakfu_search.Search(char), wakfu_search.time.monotonic() + 90)
        self.assertEqual(7, reachable['wp'])
        self.assertLess(reachable['mp'], 20)

    def failed_page(self, held, **choices):
        self.char = make_char(self.owner, **choices)
        asked = wakfu_search.Search(self.char)
        key = asked.key
        if held is not None:
            held = make_solution(self.char, origin=wakfu_solution.CLOSEST, shortfalls=held)
            wakfu_solution.MEMORY.keep_better(
                wakfu_search.closest_key(key, asked.choices), held, wakfu_solution.CLOSEST)
        session = self.client.session
        session[FAILURES] = {
            str(self.char.pk): {'cause': wakfu_search.INFEASIBLE, 'key': key}}
        session.save()
        return self.client.get('/wakfu/infeasible/%d/' % self.char.pk).content.decode('utf-8')

    def test_the_failure_page_names_the_value_of_the_page_that_is_out_of_reach(self):
        asked = {'minimums': {'ap': 12, 'mp': 6, 'hp': 9000}, 'proposed': ('ap', 'mp')}
        text = self.failed_page((('mp', 6, 5),), **asked)
        line = text[text.index(PROVEN_OUT) + len(PROVEN_OUT):]
        self.assertRegex(line[:line.index('. Lower')], r'^[^,]* 6$')

    def test_the_failure_page_names_every_value_of_the_page_before_the_cause_is_known(self):
        text = self.failed_page(None, minimums={'ap': 12, 'mp': 6}, proposed=('ap', 'mp'))
        line = text[text.index(SUSPECTED) + len(SUSPECTED):]
        self.assertRegex(line[:line.index('. Lower')], r'^[^,]* 12, [^,]* 6$')

    def test_the_failure_page_groups_the_thousands_of_the_closest_set(self):
        text = self.failed_page((('hp', 90000, 1453),), minimums={'hp': 90000})
        self.assertInHTML('<td>90,000</td>', text)
        self.assertInHTML('<td>1,453</td>', text)

    def test_the_failure_page_never_calls_a_typed_minimum_the_pages(self):
        for held in (None, (('mp', 6, 5),)):
            with self.subTest(held=held):
                self.assertNotIn('ritten by the creation page',
                                 self.failed_page(held, minimums={'mp': 6}))
