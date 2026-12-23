# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The text import reads a name followed by its level, several names on one line, and every link our site hands out."""

from django.test import Client, SimpleTestCase, override_settings
from django.utils.translation import gettext, override

from chardata import fashionista_build, fashionista_link_import, user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import Char, ImportSourceHit
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import (
    ALL_SITES, BROWSER, _ImportPage, _hidden)
from chardata.text_build_import import read_items
from chardata.url_language import SITE_URL
from chardata.util import shared_build_path

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


def _pieces(count=3):
    from fashionistapulp.structure import get_structure, set_current_game_version
    set_current_game_version('dofus3')
    structure = get_structure('dofus3')
    return structure, [next(item for item in structure.types[200][type_name]
                            if not item.removed and item.ankama_id)
                       for type_name in ('Hat', 'Cloak', 'Belt')[:count]]


class ANameWithItsLevelStillMatchesTests(SimpleTestCase):

    def test_the_level_after_the_name_is_read_in_every_language(self):
        structure, items = _pieces(1)
        missed = []
        for language in LANGUAGES:
            name = structure.get_item_name_in_language(items[0], language)
            with override(language):
                word = gettext('lvl')
            for line in ('%s (%s 200)' % (name, word), '%s - %s 200' % (name, word),
                         '%s (lvl 200)' % name, '%s (niv. 200)' % name,
                         '%s (nivel 200)' % name, '%s Stufe 200' % name):
                read = read_items(line, 'dofus3', language)
                if read['item_ids'] != [items[0].id] or read['matched'][0]['approximate']:
                    missed.append((language, line))
        self.assertEqual([], missed)

    def test_a_set_count_after_the_name_is_dropped(self):
        structure, items = _pieces(1)
        name = structure.get_item_name_in_language(items[0], 'en')
        self.assertEqual([items[0].id],
                         read_items('%s (2/8)' % name, 'dofus3', 'en')['item_ids'])


class ACommaListReadsEachNameTests(SimpleTestCase):

    def test_three_names_on_one_line_are_three_items(self):
        structure, items = _pieces(3)
        for language in LANGUAGES:
            names = [structure.get_item_name_in_language(item, language) for item in items]
            for separator in (', ', '; ', ' | '):
                with self.subTest(language=language, separator=separator):
                    read = read_items(separator.join(names), 'dofus3', language)
                    self.assertEqual([item.id for item in items], read['item_ids'])
                    self.assertEqual([], read['ignored'])

    def test_a_list_with_one_unknown_name_reads_the_others_and_reports_it(self):
        structure, items = _pieces(2)
        names = [structure.get_item_name_in_language(item, 'en') for item in items]
        read = read_items(', '.join(names + ['Qqqq Zzzz Wwww']), 'dofus3', 'en')
        self.assertEqual([item.id for item in items], read['item_ids'])
        self.assertEqual(['Qqqq Zzzz Wwww'], read['ignored'])


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TheImportReadsEveryLinkTheSiteHandsOutTests(_ImportPage):

    def _made_build(self):
        structure, items = _pieces(3)
        text = '\n'.join(structure.get_item_name_in_language(item, 'en') for item in items)
        self._preview_then_confirm(text)
        char = Char.objects.get()
        char.char_name = 'Shared Iop'
        char.save(update_fields=['char_name'])
        ImportSourceHit.objects.all().delete()
        return char, [item.id for item in items]

    def _visitor(self):
        visitor = Client()
        visitor.get('/import/text/', HTTP_USER_AGENT=BROWSER)
        return visitor

    def _preview(self, client, text):
        return client.post('/import/text/', {'text': text}, HTTP_USER_AGENT=BROWSER)

    def test_every_shape_of_a_shared_link_shows_the_build(self):
        from chardata.encoded_char_id import encode_char_id
        char, ids = self._made_build()
        Char.objects.filter(pk=char.pk).update(link_shared=True)
        code = encode_char_id(char.id)
        links = (SITE_URL + shared_build_path(char),
                 'https://www.dofusfashionista.gg/fr/s/Shared%20Iop/' + code + '/',
                 'dofusfashionista.gg/spells_linked/Shared%20Iop/' + code + '/',
                 SITE_URL + '/api/v1/shared-builds/' + code + '/fashionista-build/',
                 SITE_URL + '/solution/%d/' % char.id)
        for link in links:
            with self.subTest(link=link):
                self.assertTrue(fashionista_link_import.is_build_link(link))
                page = self._preview(self._visitor(), link)
                self.assertEqual(1, len(_hidden(page, 'count_token')), link)
        self.assertEqual([('link', 'dofusfashionista.gg', len(links))],
                         [(row.source, row.host, row.attempts)
                          for row in ImportSourceHit.objects.all()])

    def test_every_page_of_a_shared_build_reads_under_every_prefix(self):
        from chardata.encoded_char_id import encode_char_id
        char, ids = self._made_build()
        Char.objects.filter(pk=char.pk).update(link_shared=True)
        code = encode_char_id(char.id)
        paths = ['/%s/%d/' % (page, char.id) for page in (
            'spells', 'best_combo', 'best_defense', 'project', 'setup', 'stats', 'min_stats',
            'options', 'inclusions', 'exclusions', 'wizard', 'fashion',
            'tailoring', 'infeasible', 'loadproject')]
        paths += ['/longsearch/%d/result/' % char.id,
                  '/solution/%d/x/' % char.id,
                  '/export/fashionista/%d/' % char.id,
                  '/export/dofusbook/%d/' % char.id,
                  '/best_combo_linked/%s/' % code,
                  '/best_defense_linked/%s/' % code,
                  '/duplicatesomeonesproject/%s/' % code,
                  '/api/v1/shared-builds/%s/' % code]
        links = [SITE_URL + prefix + path for path in paths
                 for prefix in ('', '/fr', '/retro', '/touch/de', '/dofus2', '/wakfu')]
        unread = [link for link in links
                  if fashionista_link_import.parse_link(link)
                  not in (('solution', char.id), ('shared', code))]
        self.assertEqual([], unread)
        visitor = self._visitor()
        for link in (links[0], links[-1]):
            with self.subTest(link=link):
                page = self._preview(visitor, link)
                self.assertEqual(1, len(_hidden(page, 'count_token')), link)

    def test_a_private_build_page_is_refused_to_a_visitor_and_read_by_its_owner(self):
        char, _ids = self._made_build()
        link = SITE_URL + '/fr/stats/%d/' % char.id
        self.assertContains(self._preview(self._visitor(), link), 'That build is private.')
        self.assertEqual(1, len(_hidden(self._preview(self.client, link), 'count_token')))

    def test_our_pages_that_carry_no_build_stay_out_of_the_read(self):
        for path in ('/', '/fr/sharedbuilds/', '/user/someone/', '/solutiongeneration/5/2/',
                     '/encyclopedia/set/12-x/'):
            with self.subTest(path=path):
                self.assertFalse(fashionista_link_import.is_build_link(SITE_URL + path))

    def test_an_import_link_with_its_data_is_read(self):
        payload = fashionista_build.example_payload('dofus3')
        link = fashionista_build.link_for(payload, 'dofus3')
        self.assertEqual(('data',), fashionista_link_import.parse_link(link)[:1])
        page = self._preview(self._visitor(), link)
        self.assertEqual(1, len(_hidden(page, 'count_token')))

    def test_someone_elses_private_solution_link_is_refused(self):
        char, _ids = self._made_build()
        page = self._preview(self._visitor(), SITE_URL + '/solution/%d/' % char.id)
        self.assertContains(page, 'That build is private.')
        self.assertEqual([('link_failed', 'dofusfashionista.gg')],
                         [(row.source, row.host) for row in ImportSourceHit.objects.all()])

    def test_the_owner_reads_their_own_private_solution_link(self):
        char, _ids = self._made_build()
        page = self._preview(self.client, SITE_URL + '/solution/%d/' % char.id)
        self.assertEqual(1, len(_hidden(page, 'count_token')))

    def test_the_copy_of_ones_own_private_build_is_private_and_a_shared_one_follows_the_account(
            self):
        user = a_password_account()
        neighbour = a_password_account('neighbour', 'neighbour@test.local')
        char, _ids = self._made_build()
        self.client.force_login(user)
        # Another page of the build each time: the same paste gives back the build it made
        for page, owner, shared, publishes, expected in (
                ('solution', user, False, True, False), ('spells', user, False, False, False),
                ('stats', neighbour, True, True, True),
                ('options', neighbour, True, False, False)):
            with self.subTest(own=owner == user, account_publishes=publishes):
                Char.objects.filter(pk=char.pk).update(owner=owner, link_shared=shared)
                user_preferences.set_flag(user, user_preferences.PUBLISH_NEW_BUILDS, publishes)
                before = set(Char.objects.values_list('pk', flat=True))
                self._preview_then_confirm(SITE_URL + '/%s/%d/' % (page, char.pk))
                made = Char.objects.exclude(pk__in=before).get()
                self.assertEqual((user, expected), (made.owner, made.link_shared))

    def test_an_unshared_share_link_says_no_public_build(self):
        from chardata.encoded_char_id import encode_char_id
        char, _ids = self._made_build()
        page = self._preview(self._visitor(),
                             SITE_URL + '/s/x/' + encode_char_id(char.id) + '/')
        self.assertContains(page, 'No public build at that link')

    def test_a_pasted_share_text_counts_as_imported_with_no_unknown_site(self):
        char, ids = self._made_build()
        share = self.client.get('/solution/%d/' % char.id)
        text = share.context['share_text']
        self.assertTrue(text.rstrip().endswith('https://dofusfashionista.gg'))
        visitor = self._visitor()
        preview = self._preview(visitor, text)
        self.assertNotContains(preview, 'We cannot read links from that site yet')
        token = _hidden(preview, 'count_token')[0]
        done = visitor.post('/import/text/', {'text': text, 'confirm': '1',
                                              'char_class': 'Iop', 'level': '200',
                                              'count_token': token},
                            HTTP_USER_AGENT=BROWSER)
        self.assertEqual(302, done.status_code)
        self.assertEqual([('text', '', 1, 1)],
                         [(row.source, row.host, row.attempts, row.imported)
                          for row in ImportSourceHit.objects.all()])

    def test_a_share_text_whose_link_is_no_longer_shared_still_reads_its_names(self):
        from chardata.encoded_char_id import encode_char_id
        char, ids = self._made_build()
        names = self.client.get('/solution/%d/' % char.id).context['share_text']
        text = names.rstrip().rsplit('\n', 1)[0] + '\n' + (
            SITE_URL + '/s/x/' + encode_char_id(char.id) + '/')
        page = self._preview(self._visitor(), text)
        self.assertEqual(1, len(_hidden(page, 'count_token')))
        self.assertNotContains(page, 'No public build at that link')
