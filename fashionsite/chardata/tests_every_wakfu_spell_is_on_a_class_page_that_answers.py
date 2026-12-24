import collections
import contextlib
import os
import re

from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.official_site import _slugify_name
from chardata.tests_wakfu_pages_carry_no_ad_code import _every_slot_configured
from chardata.wakfu_flag_for_tests import wakfu_flag

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
IOP = 8
INPUT = re.compile(r'<input[^>]*>')
CARD = re.compile(r'id="spell-(\d+)"')


def _path(language, class_id):
    name = dict(spells.index(language).classes)[class_id]
    prefix = '' if language == 'en' else '/' + language
    return '%s/wakfu/spells/class/%d-%s/' % (prefix, class_id, _slugify_name(name, ''))


class EveryWakfuSpellIsOnAClassPageThatAnswersTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        with contextlib.closing(data.connect()) as conn:
            self.records = collections.defaultdict(set)
            for spell, breed in conn.execute('SELECT id, breed FROM client_spells'):
                self.records[breed].add(spell)
            self.breeds = {row[0] for row in conn.execute('SELECT id FROM breeds')}

    def get(self, path):
        with wakfu_flag(True):
            return self.client.get(path)

    def test_the_class_pages_show_every_spell_record_of_the_classes_once(self):
        shared = self.records[spells.EVERY_CLASS]
        classes = {breed for breed in self.records if breed in self.breeds}
        self.assertEqual({one[0] for one in spells.index('en').classes}, classes)
        with wakfu_flag(True):
            for breed in sorted(classes):
                html = self.client.get(_path('en', breed)).content.decode('utf-8')
                shown = [int(one) for one in CARD.findall(html)]
                self.assertEqual(sorted(self.records[breed] | shared), sorted(shown), breed)

    def test_the_class_list_and_a_class_page_answer_in_five_languages(self):
        with wakfu_flag(True):
            for language in LANGUAGES:
                prefix = '' if language == 'en' else '/' + language
                for path in (prefix + '/wakfu/spells/', _path(language, IOP)):
                    response = self.client.get(path)
                    self.assertEqual(200, response.status_code, path)
                    self.assertIn('<html lang="%s"' % language, response.content.decode('utf-8'))

    def test_the_german_page_marks_the_game_texts_as_english(self):
        html = self.get(_path('de', IOP)).content.decode('utf-8')
        self.assertIn('Klassenzauber', html)
        self.assertRegex(html, r'<span\s+lang="en">Celestial Sword</span>')

    def test_a_wrong_slug_moves_to_the_right_one_and_an_unknown_class_is_not_found(self):
        response = self.get('/wakfu/spells/class/8-nothing/?level=40')
        self.assertEqual(301, response.status_code)
        self.assertEqual(_path('en', IOP) + '?level=40', response['Location'])
        self.assertEqual(404, self.get('/wakfu/spells/class/99-iop/').status_code)
        self.assertEqual(404, self.get('/wakfu/spells/class/-2-x/').status_code)

    def test_a_spell_above_the_chosen_level_shows_its_unlock_level_and_no_figure(self):
        html = self.get(_path('en', IOP) + '?level=1').content.decode('utf-8')
        index = spells.index('en')
        locked = next(one for one in index.by_breed[IOP]
                      if index.spells[one].unlock > 1 and not index.spells[one].passive)
        card = html[html.index('id="spell-%d"' % locked):]
        card = card[:card.index('</article>')]
        self.assertIn('Unlocks at level %d' % index.spells[locked].unlock, card)
        self.assertNotIn('<table', card)

    def test_a_level_out_of_range_is_brought_back_in_it(self):
        for asked, read in (('0', 1), ('999', spells.TOP_LEVEL), ('x', spells.TOP_LEVEL)):
            html = self.get(_path('en', IOP) + '?level=' + asked).content.decode('utf-8')
            level = next(one for one in INPUT.findall(html) if 'name="level"' in one)
            self.assertIn('value="%d"' % read, level)

    def test_the_spell_pages_carry_no_ad_code(self):
        with _every_slot_configured(), wakfu_flag(True):
            for path in ('/wakfu/spells/', _path('en', IOP)):
                html = self.client.get(path).content.decode('utf-8')
                self.assertNotIn('googlesyndication', html)
                self.assertNotIn('adsbygoogle', html)

    def test_the_spell_pages_are_not_found_with_the_flag_off(self):
        paths = ('/wakfu/spells/', _path('en', IOP), '/wakfu/spells/1/')
        with wakfu_flag(False):
            for path in paths:
                self.assertEqual(404, self.client.get(path).status_code, path)

    def test_every_spell_shows_an_icon_the_site_holds_or_the_placeholder(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
        if not os.path.isdir(os.path.join(root, 'chardata', 'spells', 'wakfu')):
            self.skipTest('no Wakfu spell pictures here; run get_wakfu_images.py')
        missing = [spell.id for spell in spells.index('en').spells.values()
                   if not os.path.exists(os.path.join(root, spells.spell_icon(spell)[0]))]
        self.assertEqual([], missing)
