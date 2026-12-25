# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Counts, action points, set limits and item names a guide states match the version it is about."""

import pathlib
import re
import sqlite3

from django.test import SimpleTestCase

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
_PVP = ("SELECT COUNT(DISTINCT COALESCE(i.ankama_id, i.id)) FROM items i"
        " JOIN stats_of_item s ON s.item = i.id JOIN stats st ON st.id = s.stat"
        " JOIN item_types t ON t.id = i.type"
        " WHERE COALESCE(i.removed, 0) = 0 AND st.key LIKE '%%pvp%%' AND s.value != 0%s")
_MAXED = ("SELECT i.name FROM items i JOIN item_types t ON t.id = i.type"
          " WHERE COALESCE(i.removed, 0) = 0 AND t.name = 'Pet' AND i.name LIKE '%% (+%%'")


def _sql(version, query):
    from fashionistapulp.fashionista_config import get_items_db_path
    uri = pathlib.Path(get_items_db_path(version)).as_uri() + '?mode=ro'
    connection = sqlite3.connect(uri, uri=True)
    try:
        return connection.execute(query).fetchall()
    finally:
        connection.close()


def _page(slug, version, language):
    from chardata.guides_content import get_guide
    guide = get_guide(slug, language, version)
    return ' '.join(re.sub(r'<[^>]+>', '', guide[field])
                    for field in ('title', 'desc', 'lead', 'body'))


def _names(version, language, where):
    if language == 'en':
        return {name for (name,) in _sql(version, "SELECT i.name FROM items i WHERE %s" % where)}
    return {name for (name,) in _sql(version, (
        "SELECT n.name FROM item_names n JOIN items i ON i.id = n.item"
        " JOIN item_types t ON t.id = i.type WHERE n.language = '%s' AND %s") % (language, where))}


class TheCountsComeFromTheVersionsOwnItemsTests(SimpleTestCase):

    def test_the_pvp_resistance_pieces(self):
        everything = _sql('retro', (_PVP % '').replace('%%', '%'))[0][0]
        shields = _sql('retro', (_PVP % " AND t.name = 'Shield'").replace('%%', '%'))[0][0]
        self.assertGreater(everything, shields)
        for language in LANGUAGES:
            with self.subTest(language=language):
                retro = re.findall(r'\d+', _page('pvp-resistance', 'retro', language))
                self.assertIn(str(everything), retro)
                self.assertIn(str(shields), retro)
                self.assertIn(str(everything),
                              re.findall(r'\d+', _page('pvp-resistance', 'dofus3', language)))

    def test_the_fed_pets(self):
        for version in ('touch', 'retro'):
            maxed = [name for (name,) in _sql(version, _MAXED.replace('%%', '%'))]
            self.assertGreater(len(maxed), 0)
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    numbers = re.findall(r'\d+', _page('pets-mounts-and-shields', version, language))
                    self.assertIn(str(len(maxed)), numbers)
                    if version == 'touch':
                        self.assertIn(str(len({name.split(' (+')[0] for name in maxed})), numbers)


class TheGuidesStateWhatTheSolverUsesTests(SimpleTestCase):

    def test_a_character_has_seven_action_points_from_level_100(self):
        for slug, versions in (('best-turn-damage', ('dofus3', 'retro')),
                               ('ap-mp-range-caps', ('dofus3',))):
            for version in versions:
                for language in LANGUAGES:
                    with self.subTest(slug=slug, version=version, language=language):
                        self.assertRegex(_page(slug, version, language), r'\b7\b[^.]{0,30}\b100\b|\b100\b[^.]{0,8}\b7\b')

    def test_the_search_time_is_the_standard_efforts(self):
        from chardata.search_extension import EXTENSION_SECONDS
        from fashionistapulp.lpproblem import TIME_LIMIT_SECONDS
        words = {'en': ('Standard', 'High', 'Max'), 'fr': ('Standard', 'Élevée', 'Max'),
                 'es': ('Estándar', 'Alta', 'Máx'), 'pt': ('Padrão', 'Alta', 'Máx'),
                 'de': ('Standard', 'Hoch', 'Max')}
        for language in LANGUAGES:
            page = _page('how-it-works', 'dofus3', language)
            for word in (*words[language], str(TIME_LIMIT_SECONDS), str(EXTENSION_SECONDS)):
                with self.subTest(language=language, word=word):
                    self.assertIn(word, page)

    def test_the_mount_families_have_their_names_in_the_build_options(self):
        from django.utils.translation import gettext, override
        for language in LANGUAGES:
            page = _page('pets-mounts-and-shields', 'dofus3', language)
            touch = _page('pets-mounts-and-shields', 'touch', language)
            with override(language):
                families = [gettext(name).lower() for name in ('Dragoturkeys', 'Seemyools', 'Rhineetles')]
            for family in families:
                with self.subTest(language=language, family=family):
                    self.assertIn(family, page.lower())
            with self.subTest(language=language, version='touch'):
                self.assertIn(families[0], touch.lower())
                self.assertNotIn(families[1], touch.lower())
                self.assertNotIn(families[2], touch.lower())


class TheModernPetSlotTests(SimpleTestCase):

    def test_mounts_are_most_of_the_slot_and_the_guide_names_each_version_it_is_true_of(self):
        from chardata.guides_content import get_guide
        from chardata.options import get_available_options
        from fashionistapulp.structure import get_structure
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                kinds = [kind for (kind,) in _sql(version, (
                    "SELECT i.ankama_type FROM items i JOIN item_types t ON t.id = i.type"
                    " WHERE COALESCE(i.removed, 0) = 0 AND t.name = 'Pet'"))]
                self.assertGreater(kinds.count('mounts'), len(kinds) / 2)
                options = get_available_options(get_structure(version))
                self.assertTrue(options['dragoturkey'] and options['seemyool'] and options['rhineetle'])
        for language in LANGUAGES:
            with self.subTest(language=language):
                paragraphs = [text for text in re.findall(r'<p>(.*?)</p>', get_guide(
                    'pets-mounts-and-shields', language, 'dofus2')['body']) if 'Dofus 3' in text]
                self.assertEqual(3, len(paragraphs))
                for text in paragraphs:
                    [sentence] = [part for part in text.split('. ') if 'Dofus 3' in part]
                    self.assertIn('Dofus 2', sentence)
                    self.assertEqual(1, text.count('Dofus 2'))


class TheRetroPetSlotTests(SimpleTestCase):

    def test_the_guide_names_the_mounts_the_catalogue_puts_in_the_pet_slot(self):
        families = {name: _sql('retro', (
            "SELECT COUNT(DISTINCT i.id) FROM items i JOIN item_types t ON t.id = i.type"
            " JOIN stats_of_item s ON s.item = i.id WHERE COALESCE(i.removed, 0) = 0"
            " AND t.name = 'Pet' AND i.level = 60 AND i.name LIKE '%%%s%%'") % name)[0][0]
            for name in ('Dragoturkey', 'Seemyool', 'Rhineetle')}
        self.assertGreater(families['Dragoturkey'], 0)
        self.assertEqual((families['Seemyool'], families['Rhineetle']), (0, 0))
        words = {'en': 'dragoturkey', 'fr': 'dragodinde', 'es': 'dragopavo', 'pt': 'dragoperu',
                 'de': 'dracotruter'}
        for language, word in words.items():
            with self.subTest(language=language):
                page = _page('pets-mounts-and-shields', 'retro', language).lower()
                self.assertIn(word, page)
                self.assertIn('60', page)


class TheNamesAreTheGamesTests(SimpleTestCase):

    def test_the_intelligence_runes_carry_their_full_names_and_bonuses(self):
        from fashionistapulp.structure import get_structure
        from chardata.forgemagie_transcendance import get_transcendence_by_stat
        for version in ('dofus3', 'dofus2'):
            structure = get_structure(version)
            for language in LANGUAGES:
                page = re.sub(r'[- ]', '', _page('transcendence-runes', version, language)).lower()
                for rune in get_transcendence_by_stat(version, language, structure)['int']['runes']:
                    name = re.sub(r'(?i)[- ]|rune|runa', '', rune['name']).lower()
                    with self.subTest(language=language, version=version, rune=rune['name']):
                        self.assertIn(name, page)
                        self.assertIn('+%d' % rune['bonus'], page)

    def test_the_retro_dofus_list(self):
        said = {'es': ('Zanahowia', 'Kalipto'), 'pt': ('Cenouwa', 'Carmesim'), 'de': ('Cawwot', 'Kalyptus')}
        for language, names in said.items():
            known = ' '.join(_names('retro', language, "t.name = 'Dofus'"))
            page = _page('dofus-and-trophies', 'retro', language)
            for name in names:
                with self.subTest(language=language, name=name):
                    self.assertIn(name, known)
                    self.assertIn(name, page)

    def test_the_example_item_of_the_search_fields_exists_in_that_language(self):
        from chardata import encyclopedia_view, forgemagie_view, inventory_view
        for texts, key in ((forgemagie_view.LOCALIZED_UI, 'search_placeholder'),
                           (inventory_view.LOCALIZED_UI, 'add_item_placeholder'),
                           (encyclopedia_view.LOCALIZED_UI, 'search_placeholder')):
            for language in LANGUAGES:
                name = re.search(r': ?([^:)]+)\)$', texts[language][key]).group(1).strip()
                with self.subTest(language=language, name=name, key=key):
                    self.assertIn(name, _names('dofus3', language, '1 = 1'))

    def test_the_real_forge_hint_names_the_columns_of_the_table(self):
        from chardata.forgemagie_view import LOCALIZED_UI
        for language in LANGUAGES:
            texts = LOCALIZED_UI[language]
            for key in ('sim_now', 'sim_target'):
                with self.subTest(language=language, key=key):
                    self.assertIn(texts[key], texts['sim_mode_real_hint'])
