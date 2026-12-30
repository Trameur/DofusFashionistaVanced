# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The share-as-a-card PNGs: who gets one, what it shows, and what it costs."""
import datetime
import io
import os
import pickle
import re
import shutil
import tempfile
import time
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import translation
from django.utils.formats import number_format
from PIL import Image

from chardata import build_card


def _facts(**changes):
    facts = {
        'name': 'Gelée Royale des Plaines de Cania, édition tournoi interserveur',
        'class_name': 'Iop', 'level_line': 'lvl 200', 'version': 'Dofus 3',
        'avatar': 'chardata/designs/wizard/Iop/myWizardIop1.png',
        'elements': [{'key': 'str', 'label': 'Strength'}, {'key': 'int', 'label': 'Intelligence'}],
        'best_turn': 4321, 'best_turn_label': 'Best turn',
        'gear': [None] * 10, 'second': [None] * 6,
        'core': [{'key': key, 'label': key, 'value': 7, 'icon': None}
                 for key in ('ap', 'mp', 'range', 'hp')],
        'characteristics': [{'key': 'str', 'label': 'Strength', 'value': 1234, 'icon': None}],
        'main': {'key': 'str', 'label': 'Strength', 'value': 1234, 'icon': None},
        'damage': {'key': 'earthdam', 'label': 'Earth Damage', 'value': 99, 'icon': None},
        'resists': [{'key': 'earthresper', 'label': 'Earth', 'value': 40, 'icon': None}],
        'author': 'Lune Rousse', 'by': 'by', 'supporter': True, 'supporter_label': 'Supporter',
    }
    facts.update(changes)
    return facts


def _fresh_budget(test):
    budget = mock.patch.dict(build_card._budget, {'minute': None, 'count': 0})
    budget.start()
    test.addCleanup(budget.stop)


class TheCardDrawingTests(SimpleTestCase):

    def setUp(self):
        _fresh_budget(self)

    def test_each_size_is_drawn_at_the_dimensions_its_url_announces(self):
        for size, dimensions in build_card.SIZES.items():
            with self.subTest(size=size):
                picture = Image.open(io.BytesIO(build_card.render(_facts(), size)))
                self.assertEqual('PNG', picture.format)
                self.assertEqual(dimensions, picture.size)

    def test_the_large_card_is_the_open_graph_size(self):
        self.assertEqual((1200, 630), build_card.SIZES['large'])

    def test_a_name_wider_than_its_room_ends_in_an_ellipsis_inside_that_room(self):
        name = 'Gelée Royale des Plaines de Cania, édition tournoi interserveur'
        shown = build_card.fit(name, 'semibold', 25, 200)
        self.assertTrue(shown.endswith('\u2026'), shown)
        self.assertLessEqual(build_card.text_width(shown, 'semibold', 25), 200)
        self.assertEqual('Court', build_card.fit('Court', 'semibold', 25, 200))

    def test_a_name_that_transliterates_to_hundreds_of_letters_still_draws_fast(self):
        for count in (50, 5000):
            facts = _facts(name='\u722b' * count, author='\u722b' * count)
            started = time.perf_counter()
            for size in build_card.SIZES:
                build_card.render(facts, size)
            self.assertLess(time.perf_counter() - started, 3, count)
        shown = build_card.fit('\u722b' * 50, 'semibold', 17, 260)
        self.assertTrue(shown.endswith('\u2026'), shown)
        self.assertLessEqual(build_card.text_width(shown, 'semibold', 17), 260)

    def test_a_name_cut_before_measuring_still_ends_in_an_ellipsis(self):
        shown = build_card.fit('.' * 10000, 'regular', 11, 4000)
        self.assertTrue(shown.endswith('\u2026'))

    def test_the_card_names_each_game_version_in_full(self):
        for version, name in (('dofus3', 'Dofus 3'), ('beta', 'Dofus 3 Beta'),
                              ('dofus2', 'Dofus 2'), ('touch', 'Dofus Touch'),
                              ('retro', 'Dofus Retro')):
            self.assertEqual(name, build_card.version_name(version))

    def test_a_glyph_no_shipped_font_has_is_transliterated_or_dropped(self):
        self.assertEqual('\u0141\u00f3d\u017a', build_card.drawable('\u0141\u00f3d\u017a'),
                         'the latin-ext subset draws Polish letters itself')
        self.assertNotIn('\u4e2d', build_card.drawable('\u4e2d'))
        self.assertEqual('Iop ', build_card.drawable('Iop \U0001f525'))

    def test_a_name_that_looks_like_an_address_never_reaches_a_card(self):
        self.assertEqual('', build_card._shown_author('someone@example.com'))
        self.assertEqual('', build_card._shown_author('  '))
        self.assertEqual('Lune Rousse', build_card._shown_author('Lune Rousse'))

    def test_the_elements_come_from_the_build_aspects_in_their_order(self):
        self.assertEqual(['int', 'str'], build_card.build_elements('Int/Str'))
        self.assertEqual(['agi'], build_card.build_elements('Agi Res'))
        self.assertEqual(['str', 'int', 'cha', 'agi'], build_card.build_elements('Omni'))
        self.assertEqual([], build_card.build_elements('Leecher/PP'))
        self.assertEqual([], build_card.build_elements(''))

    def test_numbers_group_their_thousands_as_the_pages_of_each_language(self):
        for language in ('en', 'fr', 'de', 'es', 'pt'):
            with self.subTest(language=language), translation.override(language):
                for value in (999, -1000, 1234, 12345, 1234567):
                    self.assertEqual(number_format(value, 0, force_grouping=True),
                                     build_card.number(value))
        with translation.override('en'):
            self.assertEqual('12,345', build_card.number(12345))
        with translation.override('de'):
            self.assertEqual('12.345', build_card.number(12345))

    def test_the_card_colours_are_the_atelier_dark_tokens(self):
        from django.contrib.staticfiles import finders
        with open(finders.find('chardata/modern-core.css'), encoding='utf-8') as handle:
            css = handle.read()
        dark = css.split('html.fm-modern.fm-dark{', 1)[1].split('}', 1)[0]
        tokens = dict(re.findall(r'--fm-([a-z0-9-]+):(#[0-9a-fA-F]{6})', dark))

        def rgb(value):
            return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        for token, key in (('bg', 'bg'), ('surface', 'surface'), ('surface-2', 'surface_2'),
                           ('text', 'text'), ('head', 'head'), ('muted', 'muted')):
            self.assertEqual(rgb(tokens[token]), build_card.INK[key], token)
        for token, element in (('el-earth-ink', 'str'), ('el-fire-ink', 'int'),
                               ('el-water-ink', 'cha'), ('el-air-ink', 'agi')):
            self.assertEqual(rgb(tokens[token]), build_card.ELEMENT_INK[element], token)

    def test_every_card_font_is_shipped_with_its_licence(self):
        from django.contrib.staticfiles import finders
        for files in build_card._FACES.values():
            for name in files:
                self.assertIsNotNone(finders.find('chardata/font/' + name), name)
        for licence in ('OFL-Barlow.txt', 'OFL-IMFellEnglishSC.txt'):
            self.assertIsNotNone(finders.find('chardata/font/' + licence), licence)

    def test_no_free_render_slot_answers_busy_instead_of_waiting_forever(self):
        import threading
        with mock.patch.object(build_card, '_slots_free', threading.BoundedSemaphore(1)) as slots, \
                mock.patch.object(build_card, 'RENDER_WAIT_SECONDS', 0.01):
            slots.acquire()
            with self.assertRaises(build_card.Busy):
                build_card.render_bounded(_facts, 'mini', 'en')

    def test_the_minute_budget_stops_renders_once_spent(self):
        with mock.patch.object(build_card, 'RENDERS_PER_MINUTE', 2), \
                mock.patch.object(build_card.time, 'time', return_value=6000.0):
            build_card.render_bounded(_facts, 'mini', 'en')
            build_card.render_bounded(_facts, 'mini', 'en')
            with self.assertRaises(build_card.Busy):
                build_card.render_bounded(_facts, 'mini', 'en')


class TheMiniCardCarriesTheWholeBuildTests(SimpleTestCase):

    def setUp(self):
        _fresh_budget(self)

    def _pasted(self, facts):
        calls = []
        real = build_card._paste

        def spy(card, path, x, y, size):
            calls.append((path, size))
            return real(card, path, x, y, size)
        with mock.patch.object(build_card, '_paste', side_effect=spy):
            build_card.draw_mini(facts)
        return calls

    def test_every_piece_and_the_six_key_stats_are_on_the_mini(self):
        gear = ['gear-%d' % i for i in range(10)]
        second = ['dofus-%d' % i for i in range(6)]
        stats = [dict(stat, icon='stat-%s' % stat['key']) for stat in _facts()['core']]
        facts = _facts(gear=gear, second=second, core=stats,
                       main=dict(_facts()['main'], icon='stat-str'),
                       damage=dict(_facts()['damage'], icon='stat-earthdam'))
        drawn = [path for path, _ in self._pasted(facts)]
        for path in gear + second:
            self.assertIn(path, drawn)
        for key in ('ap', 'mp', 'range', 'hp', 'str', 'earthdam'):
            self.assertIn('stat-%s' % key, drawn)

    def test_the_items_split_into_two_rows_as_even_as_they_go(self):
        for count, rows in ((16, [8, 8]), (18, [9, 9]), (15, [8, 7]), (11, [6, 5]), (1, [1])):
            self.assertEqual(rows, build_card.mini_rows(count))
            self.assertEqual(count, sum(rows))

    def _boxes(self, facts):
        boxes = []
        real = build_card._slot_box

        def spy(card, draw, x, y, size, path):
            boxes.append((x, y, size))
            return real(card, draw, x, y, size, path)
        with mock.patch.object(build_card, '_slot_box', side_effect=spy):
            build_card.draw_mini(facts)
        return boxes

    def test_each_full_row_spans_the_whole_item_area(self):
        facts = _facts(gear=['gear-%d' % i for i in range(10)], second=['dofus-%d' % i for i in range(6)])
        boxes = self._boxes(facts)
        rows = sorted(set(y for _, y, _ in boxes))
        self.assertEqual(2, len(rows))
        edges = set()
        for row in rows:
            cells = [(x, size) for x, y, size in boxes if y == row]
            self.assertEqual(8, len(cells))
            edges.add((min(x for x, _ in cells), max(x + size for x, size in cells)))
        self.assertEqual(1, len(edges))
        left, right = edges.pop()
        self.assertLessEqual(build_card.SIZES['mini'][0] - 6 - right, 1)
        self.assertLess(left, build_card.SIZES['mini'][0] / 3)

    def test_the_last_line_of_the_mini_stays_above_its_frame_whatever_the_build_wears(self):
        for worn in range(9):
            with self.subTest(worn=worn), \
                    mock.patch.object(build_card, 'draw_text', side_effect=build_card.draw_text) as drawn:
                build_card.draw_mini(_facts(gear=[None] * 10, second=['dofus-%d' % i for i in range(worn)]))
                self.assertLessEqual(max(call.args[2] for call in drawn.call_args_list),
                                     build_card.SIZES['mini'][1] - 6)

    def test_the_mini_item_pictures_stay_legible_at_1x_even_with_eighteen_pieces(self):
        facts = _facts(gear=['gear-%d' % i for i in range(10)],
                       second=['dofus-%d' % i for i in range(6)] + ['emblem-0', 'emblem-1'])
        sizes = [size for path, size in self._pasted(facts)
                 if path and path.startswith(('gear', 'dofus', 'emblem'))]
        self.assertEqual(18, len(sizes))
        self.assertGreaterEqual(min(sizes), 24)

    def test_the_mini_numbers_and_words_stay_legible_at_1x(self):
        sizes = []
        real = build_card.draw_text

        def spy(draw, x, baseline, text, face, size, *args, **kwargs):
            sizes.append((face, size))
            return real(draw, x, baseline, text, face, size, *args, **kwargs)
        with mock.patch.object(build_card, 'draw_text', side_effect=spy):
            build_card.draw_mini(_facts())
        self.assertGreaterEqual(min(size for face, size in sizes if face == 'num'), 14)
        self.assertGreaterEqual(min(size for _, size in sizes), 11)

    def test_the_mini_is_wider_than_tall_and_smaller_than_the_medium(self):
        width, height = build_card.SIZES['mini']
        self.assertGreater(width, 2 * height)
        self.assertLess(width * height, build_card.SIZES['medium'][0] * build_card.SIZES['medium'][1])


class TheCleanupDeletesOnlyUnreadCardsTests(SimpleTestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.cards = os.path.join(self.root, 'cards')
        override = override_settings(BUILD_CARD_DIR=self.cards)
        override.enable()
        self.addCleanup(override.disable)
        self.now = time.time()
        _fresh_budget(self)

    def _file(self, relative, age_days, size=3):
        path = os.path.normpath(os.path.join(self.root, relative))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as handle:
            handle.write(b'p' * size)
        when = self.now - age_days * 86400
        os.utime(path, (when, when))
        return path

    def test_an_unread_card_goes_and_a_recent_one_stays(self):
        old = self._file('cards/12/0123456789ab-large-fr.png', 91)
        recent = self._file('cards/13/0123456789ab-mini-en.png', 10)
        stale = build_card.stale_cards(90, now=self.now)
        self.assertEqual([old], stale)
        self.assertEqual(1, build_card.remove_cards(stale))
        self.assertFalse(os.path.exists(old))
        self.assertFalse(os.path.exists(os.path.dirname(old)), 'an empty build folder stays behind')
        self.assertTrue(os.path.exists(recent))

    def test_nothing_but_a_card_file_in_a_build_folder_is_ever_touched(self):
        kept = [self._file('cards/12/notes.txt', 400),
                self._file('cards/12/0123456789ab-large-fr.jpg', 400),
                self._file('cards/other/0123456789ab-large-fr.png', 400),
                self._file('cards/0123456789ab-large-fr.png', 400),
                self._file('elsewhere/12/0123456789ab-large-fr.png', 400)]
        self.assertEqual([], build_card.stale_cards(90, now=self.now))
        self.assertEqual(0, build_card.remove_cards(kept))
        self.assertEqual(0, build_card.enforce_cap(0))
        for path in kept:
            self.assertTrue(os.path.exists(path), path)
        self.assertIsNone(build_card._BUILD_FOLDER.fullmatch('\u0661\u0662'))
        self.assertIsNone(build_card._CARD_FILE.fullmatch('0123456789ab-large-fr.png\n'))
        self.assertIsNone(build_card._CARD_FILE.fullmatch('0123456789ab-large-fr.png.1.2.tmp'))
        self.assertIsNotNone(build_card._CARD_TEMP.fullmatch('0123456789ab-large-fr.png.1.2.tmp'))

    def test_over_the_cap_the_longest_unread_cards_go_first(self):
        oldest = self._file('cards/12/0123456789ab-large-fr.png', 30, 400)
        older = self._file('cards/13/0123456789ab-large-fr.png', 20, 400)
        recent = self._file('cards/14/0123456789ab-large-fr.png', 1, 400)
        self.assertEqual(0, build_card.enforce_cap(1200))
        self.assertEqual(2, build_card.enforce_cap(700))
        self.assertFalse(os.path.exists(oldest))
        self.assertFalse(os.path.exists(older))
        self.assertTrue(os.path.exists(recent))

    def test_a_store_checks_the_cap(self):
        old = self._file('cards/12/0123456789ab-large-fr.png', 30, 400)
        path = os.path.join(self.cards, '13', 'abcdefabcdef-mini-en.png')
        with override_settings(BUILD_CARD_MAX_BYTES=500):
            self.assertTrue(build_card.store(path, b'p' * 200, 'abcdefabcdef'))
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(path))

    def test_a_store_leaves_another_writers_temp_file_alone(self):
        older = self._file('cards/12/0123456789ab-large-fr.png', 1)
        writing = self._file('cards/12/0123456789ab-large-fr.png.77.88.tmp', 0)
        path = os.path.join(self.cards, '12', 'abcdefabcdef-large-fr.png')
        self.assertTrue(build_card.store(path, b'png', 'abcdefabcdef'))
        self.assertFalse(os.path.exists(older))
        self.assertTrue(os.path.exists(writing))

    def test_a_refused_write_leaves_no_temp_file(self):
        path = os.path.join(self.cards, '12', 'abcdefabcdef-large-fr.png')
        with mock.patch.object(build_card.os, 'replace', side_effect=OSError('disk full')):
            self.assertFalse(build_card.store(path, b'png', 'abcdefabcdef'))
        self.assertEqual([], os.listdir(os.path.dirname(path)))

    def test_the_command_reports_without_apply_and_deletes_with_it(self):
        from io import StringIO
        from django.core.management import call_command
        old = self._file('cards/12/0123456789ab-medium-de.png', 400)
        out = StringIO()
        call_command('clean_build_cards', stdout=out)
        self.assertTrue(os.path.exists(old))
        self.assertIn('cards unread for 90 days : 1', out.getvalue())
        self.assertNotIn('deleted', out.getvalue())
        call_command('clean_build_cards', '--apply', stdout=StringIO())
        self.assertFalse(os.path.exists(old))

    def test_a_missing_card_folder_finds_nothing(self):
        self.assertEqual([], build_card.stale_cards(90, now=self.now))


class TheCardUrlTests(TestCase):

    def setUp(self):
        from django.contrib.auth.models import User
        from chardata.models import Supporter, UserAlias
        self.cards = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.cards, True)
        override = override_settings(BUILD_CARD_DIR=self.cards)
        override.enable()
        self.addCleanup(override.disable)
        self.owner = User.objects.create_user('cardowner', 'cardowner@test.local', 'pw-42-solid')
        UserAlias.objects.create(user=self.owner, alias='Lune Rousse')
        Supporter.objects.create(user=self.owner, since=datetime.date(2026, 12, 1))
        _fresh_budget(self)
        cache.clear()
        self.addCleanup(cache.clear)

    def _char(self, shared=True, game_version='dofus3', **fields):
        from chardata.models import Char
        from fashionistapulp.modelresult import ModelResultMinimal
        from fashionistapulp.structure import get_structure
        hat = next(item for item in get_structure(game_version)
                   .get_unique_items_by_type_and_level('Hat', 200) if not item.removed)
        values = dict(name='Card', char_name='Gelee Royale', char_class='Iop', char_build='Str/Int',
                      level=200, minimum_stats=b'', minimum_crits=b'',
                      stats_weight=pickle.dumps({'vit': 1}), options=b'', inclusions=b'',
                      exclusions=b'', owner=self.owner, link_shared=shared,
                      game_version=game_version)
        values.update(fields)
        return Char.objects.create(minimal_solution=pickle.dumps(ModelResultMinimal(
            {'hat': hat.id}, {'options': {'ap_exo': False, 'mp_exo': False},
                              'origin': 'generated', 'char_level': 200,
                              'base_stats_by_attr': {'Vitality': 0, 'Wisdom': 0, 'Strength': 0,
                                                     'Intelligence': 0, 'Chance': 0,
                                                     'Agility': 0},
                              'locked_equips': {}}, {})), **values)

    def _url(self, char, size='large', language='en'):
        from chardata.solution_view import shared_build_path
        return '%scard-%s-%s.png' % (shared_build_path(char), size, language)

    def _files(self):
        found = []
        for folder, _, names in os.walk(self.cards):
            found.extend(os.path.join(folder, name) for name in names if name.endswith('.png'))
        return found

    def _meta(self, html, name):
        """The content of the one meta tag naming this property, whatever the attribute order."""
        tags = [tag for tag in re.findall('<meta[^>]*>', html) if '"%s"' % name in tag]
        self.assertEqual(1, len(tags), tags)
        return re.search('content="([^"]*)"', tags[0]).group(1)

    def _png(self, response):
        body = b''.join(response.streaming_content) if response.streaming else response.content
        return Image.open(io.BytesIO(body))

    def test_a_link_shared_build_gets_a_png_of_each_size(self):
        char = self._char()
        for size, dimensions in build_card.SIZES.items():
            with self.subTest(size=size):
                response = self.client.get(self._url(char, size))
                self.assertEqual(200, response.status_code)
                self.assertEqual('image/png', response['Content-Type'])
                self.assertEqual(dimensions, self._png(response).size)

    def test_a_build_that_is_not_shared_gets_a_404_and_nothing_is_drawn(self):
        char = self._char(shared=False)
        with mock.patch.object(build_card, 'render') as render:
            response = self.client.get(self._url(char))
        self.assertEqual(404, response.status_code)
        render.assert_not_called()
        self.assertEqual([], self._files())

    def test_a_deleted_build_gets_a_404(self):
        char = self._char(deleted=True)
        self.assertEqual(404, self.client.get(self._url(char)).status_code)

    def test_an_unknown_size_or_language_gets_a_404(self):
        char = self._char()
        self.assertEqual(404, self.client.get(self._url(char, 'huge')).status_code)
        self.assertEqual(404, self.client.get(self._url(char, 'large', 'xx')).status_code)

    def test_a_card_asked_under_another_game_version_gets_a_404(self):
        char = self._char()
        url = '/dofus2' + self._url(char)
        self.assertEqual(404, self.client.get(url).status_code)

    def test_a_second_request_reads_the_disk_and_does_not_draw_again(self):
        char = self._char()
        with mock.patch.object(build_card, 'render', wraps=build_card.render) as render:
            self.client.get(self._url(char, 'mini'))
            self.client.get(self._url(char, 'mini'))
        self.assertEqual(1, render.call_count)
        self.assertEqual(1, len(self._files()))

    def test_a_saved_build_gets_a_new_card_and_its_old_one_is_removed(self):
        char = self._char()
        self.client.get(self._url(char, 'mini'))
        before = self._files()
        char.char_name = 'Gelee Royale bis'
        char.save()
        self.client.get(self._url(char, 'mini'))
        after = self._files()
        self.assertEqual(1, len(after))
        self.assertNotEqual(before, after)

    def test_current_and_stale_cards_both_require_revalidation(self):
        from chardata import build_card_view
        char = self._char()
        author, supporter = build_card_view.card_facts_for(char)
        token = build_card.card_token(char, author, supporter)
        current = self.client.get(self._url(char, 'mini') + '?v=' + token)
        self.assertEqual('public, no-cache', current['Cache-Control'])
        for url in (self._url(char, 'mini') + '?v=0000', self._url(char, 'mini')):
            self.assertEqual('public, no-cache',
                             self.client.get(url)['Cache-Control'])

    def test_the_token_follows_the_builds_data_version_the_code_and_its_rolls(self):
        from django.conf import settings
        char = self._char(game_version='retro')
        token = build_card.card_token(char)
        versions = dict(settings.SITE_VERSIONS, retro='9.9.9')
        with override_settings(SITE_VERSIONS=versions):
            self.assertNotEqual(token, build_card.card_token(char))
        dofus3 = dict(settings.SITE_VERSIONS, dofus3='9.9.9')
        with override_settings(SITE_VERSIONS=dofus3):
            self.assertEqual(token, build_card.card_token(char))
        with mock.patch.object(build_card, 'code_stamp', return_value='another deploy'):
            self.assertNotEqual(token, build_card.card_token(char))
        with mock.patch('chardata.inventory_solver.get_effective_stat_overrides',
                        return_value={12: {'vit': 400}}):
            self.assertNotEqual(token, build_card.card_token(char))
        self.assertEqual(token, build_card.card_token(char))
        char.weapon_forge = '{"damage": 1}'
        self.assertNotEqual(token, build_card.card_token(char))

    def test_the_code_stamp_reads_the_deployed_sources(self):
        build_card.code_stamp.cache_clear()
        self.addCleanup(build_card.code_stamp.cache_clear)
        self.assertRegex(build_card.code_stamp(), '^[0-9a-f]{40}$')

    def test_a_busy_renderer_answers_503_and_stores_nothing(self):
        char = self._char()
        with mock.patch.object(build_card, 'render_bounded', side_effect=build_card.Busy()):
            response = self.client.get(self._url(char))
        self.assertEqual(503, response.status_code)
        self.assertIn('Retry-After', response)
        self.assertEqual([], self._files())

    def test_a_spent_budget_answers_503_before_reading_the_build_and_mails_nobody(self):
        char = self._char()
        with mock.patch.object(build_card, 'RENDERS_PER_MINUTE', 0), \
                mock.patch('chardata.solution.get_solution') as get_solution, \
                self.assertNoLogs('django.request', level='ERROR'):
            response = self.client.get(self._url(char))
        self.assertEqual(503, response.status_code)
        self.assertEqual('30', response['Retry-After'])
        get_solution.assert_not_called()

    def test_a_refused_write_still_serves_the_card(self):
        char = self._char()
        with mock.patch.object(build_card.os, 'replace', side_effect=OSError('disk full')):
            response = self.client.get(self._url(char, 'mini'))
        self.assertEqual(200, response.status_code)
        self.assertEqual(build_card.SIZES['mini'], self._png(response).size)
        self.assertEqual([], self._files())

    def test_a_card_gone_between_lookup_and_read_is_drawn_again(self):
        char = self._char()
        self.client.get(self._url(char, 'mini'))
        with mock.patch('chardata.build_card_view.open', create=True,
                        side_effect=FileNotFoundError):
            response = self.client.get(self._url(char, 'mini'))
        self.assertEqual(200, response.status_code)
        self.assertEqual(build_card.SIZES['mini'], self._png(response).size)

    def test_a_build_that_cannot_be_drawn_is_not_tried_again_for_a_while(self):
        char = self._char()
        with mock.patch.object(build_card, 'card_facts', side_effect=RuntimeError) as facts:
            self.assertEqual(404, self.client.get(self._url(char, 'mini')).status_code)
            self.assertEqual(404, self.client.get(self._url(char, 'mini')).status_code)
        self.assertEqual(1, facts.call_count)
        self.assertEqual(1, build_card._budget['count'])

    def test_serving_a_card_keeps_it_from_the_cleanup(self):
        char = self._char()
        self.client.get(self._url(char, 'mini'))
        [path] = self._files()
        long_ago = time.time() - 200 * 86400
        os.utime(path, (long_ago, long_ago))
        self.assertEqual([path], build_card.stale_cards(90))
        self.assertEqual(200, self.client.get(self._url(char, 'mini')).status_code)
        self.assertEqual([], build_card.stale_cards(90))

    def test_unsharing_a_build_deletes_its_cards(self):
        char = self._char()
        self.client.get(self._url(char, 'mini'))
        self.assertEqual(1, len(self._files()))
        self.client.force_login(self.owner)
        self.assertEqual(200, self.client.post('/hidesharinglink/%d/' % char.id).status_code)
        self.assertEqual([], self._files())
        self.assertFalse(os.path.exists(os.path.join(self.cards, str(char.id))))

    def test_deleting_a_build_deletes_its_cards(self):
        import json
        char = self._char()
        kept = self._char()
        self.client.get(self._url(char, 'mini'))
        self.client.get(self._url(kept, 'mini'))
        self.client.force_login(self.owner)
        response = self.client.post('/deleteprojects/', {'projects': json.dumps([char.id])})
        self.assertEqual(200, response.status_code)
        self.assertFalse(os.path.exists(os.path.join(self.cards, str(char.id))))
        self.assertEqual(1, len(self._files()))

    def test_deleting_the_account_deletes_the_cards_of_its_builds(self):
        from chardata.account_deletion import destroy_account
        char = self._char()
        self.client.get(self._url(char, 'mini'))
        self.client.get(self._url(char, 'large'))
        self.assertEqual(2, len(self._files()))
        self.assertIsNotNone(destroy_account(self.owner.pk))
        self.assertEqual([], self._files())

    def test_the_card_shows_the_alias_and_never_the_account_name(self):
        from chardata import build_card_view
        char = self._char()
        captured = {}
        real = build_card.card_facts

        def spy(*args, **kwargs):
            captured.update(real(*args, **kwargs))
            return captured
        with mock.patch.object(build_card, 'card_facts', side_effect=spy):
            self.client.get(self._url(char))
        self.assertEqual('Lune Rousse', captured['author'])
        self.assertTrue(captured['supporter'])
        self.assertNotIn('cardowner', repr(captured))
        self.assertEqual(('Lune Rousse', True), build_card_view.card_facts_for(char))

    def test_an_author_with_no_alias_is_left_off_the_card(self):
        from django.contrib.auth.models import User
        from chardata import build_card_view
        mail = User.objects.create_user('someone@example.com', 'someone@example.com', 'pw-42-solid')
        char = self._char(owner=mail)
        self.assertEqual(('', False), build_card_view.card_facts_for(char))

    def test_the_shared_page_offers_the_large_card_as_its_open_graph_picture(self):
        from chardata.solution_view import shared_build_path
        char = self._char()
        html = self.client.get(shared_build_path(char), HTTP_ACCEPT_LANGUAGE='en').content.decode()
        image = self._meta(html, 'og:image')
        self.assertIn('/card-large-en.png?v=', image)
        self.assertEqual('summary_large_image', self._meta(html, 'twitter:card'))
        self.assertIn('id="build_card_panel"', html)
        for size in build_card.SIZES:
            self.assertIn('data-size="%s"' % size, html)
        path = image.split('://', 1)[1].split('/', 1)[1]
        self.assertEqual(200, self.client.get('/' + path).status_code)

    def test_the_page_itself_asks_for_no_card_until_the_panel_opens(self):
        from chardata.solution_view import shared_build_path
        char = self._char()
        html = self.client.get(shared_build_path(char)).content.decode()
        panel = html.split('id="build_card_panel"', 1)[1].split('</section>', 1)[0]
        self.assertNotRegex(panel, r'<img[^>]*\ssrc=')
        self.assertEqual([], self._files())

    def test_a_private_page_keeps_its_avatar_and_only_tells_its_owner_to_share_first(self):
        self.client.force_login(self.owner)
        char = self._char(shared=False)
        html = self.client.get('/solution/%d/' % char.id, HTTP_ACCEPT_LANGUAGE='en').content.decode()
        self.assertNotIn('card-large', html)
        self.assertNotIn('data-size=', html)
        self.assertIn('id="build_card_toggle"', html)
        self.assertIn('only a shared build has a card', html)
        self.assertNotIn('id="build_card_img"', html)
        self.assertLess(html.index('if (!img) return;'), html.index("img.addEventListener('error'"))
        self.assertEqual('summary', self._meta(html, 'twitter:card'))
        self.assertEqual([], self._files())

    def test_a_guest_never_sees_the_card_button_of_a_build_that_is_not_shared(self):
        from django.contrib.auth.models import User
        from chardata.solution_view import shared_build_path
        char = self._char(shared=False)
        stranger = User.objects.create_user('stranger', 'stranger@test.local', 'pw-42-solid')
        for login in (None, stranger, self.owner):
            if login is not None:
                self.client.force_login(login)
            response = self.client.get(shared_build_path(char), HTTP_ACCEPT_LANGUAGE='en')
            html = response.content.decode(errors='replace')
            self.assertNotIn('build_card_toggle', html, login)
            self.assertNotIn('only a shared build has a card', html, login)
        self.client.force_login(stranger)
        html = self.client.get('/solution/%d/' % char.id).content.decode(errors='replace')
        self.assertNotIn('build_card_toggle', html)
