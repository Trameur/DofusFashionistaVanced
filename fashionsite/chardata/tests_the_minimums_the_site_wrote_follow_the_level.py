# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On the build details page a minimum still at the preset's value moves with the level, the class and the boxes; a typed, raised or removed one stays."""
from django.test import SimpleTestCase

from chardata.models import Char
from chardata.presets import preset_minimums
from chardata.smart_build import get_char_aspects
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS, _version_path
from chardata.tests_the_build_details_page_edits_the_weights_and_minimums import (_EditWeights,
                                                                                  json_script)
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.weights_minimums import page_state
from fashionistapulp.structure import set_current_game_version

WRITTEN = ('ap', 'mp', 'range', 'summon')


class _Follows(_EditWeights):

    def minimums(self, char):
        return {key: value for key, value in page_state(self.reload(char))['minimums'].items()
                if value != ''}

    def preset(self, version, level):
        """What the site writes for a new build of this level."""
        return self.minimums(self.create(version, level=level, door='optimize'))

    def type_minimums(self, char, **values):
        self.save(char, [('setup_weights', 'minimums')]
                  + [('min_%s' % key, str(value)) for key, value in values.items()])

    def followed_by_the_page(self, char):
        path = _version_path(char.game_version, '/project/%d/' % char.pk)
        set_current_game_version(char.game_version)
        return json_script(self.client.get(path).content.decode('utf-8'), 'wm-state')['followed']


class TheMinimumsFollowTheLevelTests(_Follows):

    def test_an_untouched_build_takes_the_minimums_of_its_new_level(self):
        for version in VERSIONS:
            for before, after in ((200, 100), (100, 200), (200, 30)):
                with self.subTest(version=version, before=before, after=after):
                    char = self.create(version, level=before, door='optimize')
                    wanted = self.preset(version, after)
                    self.assertNotEqual(wanted, self.minimums(char))
                    answer = self.save(char, [], level=after)
                    self.assertEqual(wanted, self.minimums(char))
                    self.assertEqual(wanted['ap'], answer['weights']['minimums']['ap'])

    def test_a_typed_minimum_stays_and_the_others_move(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                typed = 12 if self.minimums(char)['ap'] != 12 else 10
                self.type_minimums(char, ap=typed, vit=2500)
                self.assertNotIn('ap', self.followed_by_the_page(char))
                self.save(char, [], level=100)
                self.assertEqual(dict(self.preset(version, 100), ap=typed, vit=2500),
                                 self.minimums(char))

    def test_a_removed_minimum_stays_removed(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                self.type_minimums(char, mp='')
                self.save(char, [], level=100)
                wanted = self.preset(version, 100)
                del wanted['mp']
                self.assertEqual(wanted, self.minimums(char))

    def test_a_build_made_by_hand_stays_without_minimums(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.assertEqual([], self.followed_by_the_page(char))
                self.save(char, [('reapply', 'reapply')], level=30)
                self.save(char, [], level=200)
                self.assertEqual({}, self.minimums(char))

    def test_a_recompute_keeps_the_typed_minimums_and_moves_the_others(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                self.type_minimums(char, vit=2500)
                self.save(char, [('reapply', 'reapply')], level=100)
                self.assertEqual(dict(self.preset(version, 100), vit=2500), self.minimums(char))

    def test_a_new_class_or_new_boxes_move_them_too(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                boxes = set(get_char_aspects(self.reload(char)))
                self.save(char, [], boxes={'pp'})
                self.assertEqual(0, self.minimums(char)['ap'])
                self.save(char, [], boxes=boxes)
                self.assertEqual(self.preset(version, 200), self.minimums(char))

    def test_a_posted_minimum_wins_over_the_preset(self):
        char = self.create('dofus3', door='optimize')
        written = self.minimums(char)['ap']
        self.save(char, [('setup_weights', 'minimums'), ('min_ap', str(written))], level=100)
        self.assertEqual(written, self.minimums(char)['ap'])

    def test_nothing_moves_when_the_player_only_opens_or_saves_the_page(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                before = self.reload(char).minimum_stats
                self.followed_by_the_page(char)
                self.save(char, [])
                self.assertEqual(before, self.reload(char).minimum_stats)

    def test_the_page_names_the_minimums_that_follow(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                self.assertEqual(sorted(WRITTEN), self.followed_by_the_page(char))


class ACopyOrAnImportFollowsTheSameRuleTests(_Follows):

    def last(self):
        return Char.objects.filter(owner=self.owner).order_by('-id').first()

    def test_a_copy_moves_what_the_original_would(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, door='optimize')
                self.type_minimums(char, mp=1)
                self.post(version, '/duplicatemyproject/%d/' % char.pk, [])
                copy = self.last()
                self.assertNotEqual(char.pk, copy.pk)
                self.save(copy, [], level=100)
                self.assertEqual(dict(self.preset(version, 100), mp=1), self.minimums(copy))
                self.assertEqual(1, self.minimums(char)['mp'])
                self.assertEqual(200, self.reload(char).level)

    def test_an_imported_build_moves_the_minimums_the_import_wrote(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char_class = sorted(classes_of(version))[0]
                imported = []
                for level in ('200', '100'):
                    self.post(version, '/import/text/', [('text', 'Gelano'), ('confirm', '1'),
                                                         ('char_class', char_class), ('level', level)])
                    imported.append(self.last())
                high, low = imported
                self.assertNotEqual(high.pk, low.pk)
                self.assertNotEqual(self.minimums(low), self.minimums(high))
                self.save(high, [], level=100)
                self.assertEqual(self.minimums(low), self.minimums(high))


class TheCapNeverHidesWhatTheSiteWroteTests(_Follows):

    def test_no_written_minimum_is_above_the_cap_a_save_applies(self):
        for version in VERSIONS:
            for char_class in sorted(classes_of(version)):
                char = Char(char_class=char_class, level=200, game_version=version)
                with self.subTest(version=version, char_class=char_class):
                    set_current_game_version(version)
                    written = preset_minimums(char)
                    self.assertLessEqual(written['Range'], 6)
                    if version != 'retro':
                        self.assertLessEqual(written['AP'], 12)
                        self.assertLessEqual(written['MP'], 6)


class TheScriptMovesWhatFollowsTests(SimpleTestCase):

    ROWS = """
        var shown = {ap: {weight: '100', min: '12'}, mp: {weight: '50', min: '6'},
                     range: {weight: '9', min: ''}, vit: {weight: '1', min: '2500'},
                     res: {weight: '3', min: undefined}};
        var preset = {ap: 8, mp: 5, range: 2, vit: ''};
    """

    def test_only_the_minimums_that_follow_take_the_new_value(self):
        self.assertEqual({'ap': '12', 'mp': 5, 'range': 2, 'vit': '2500'}, run_script(
            self, self.ROWS + "return setupFollowingMinimums(shown, preset, ['mp', 'range']);"))

    def test_with_nothing_that_follows_every_minimum_stays(self):
        self.assertEqual({'ap': '12', 'mp': '6', 'range': '', 'vit': '2500'}, run_script(
            self, self.ROWS + 'return setupFollowingMinimums(shown, preset, []);'))

    def test_a_new_level_posts_every_shown_minimum_and_no_weight(self):
        posted = run_script(self, self.ROWS + """
            return setupBlockPost({baseline: shown, current: shown, maximumsBefore: [], maximumsNow: [],
                                   minimums: true, recompute: false, reset: false});""")
        self.assertEqual({'reapply': False, 'groups': ['minimums'],
                          'fields': [['min_ap', '12'], ['min_mp', '6'], ['min_range', ''],
                                     ['min_vit', '2500']]}, posted)

    def test_the_message_gives_the_values_and_says_nothing_when_none_moved(self):
        self.assertEqual(['The minimums the site had written now follow your last choice: AP 8, MP 5.', ''],
                         run_script(self, "return [setupMovedMinimums(['AP 8', 'MP 5']),"
                                          ' setupMovedMinimums([])];'))
