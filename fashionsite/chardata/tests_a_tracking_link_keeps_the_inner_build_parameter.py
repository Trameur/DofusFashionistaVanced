# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

from unittest import mock

from django.test import SimpleTestCase, override_settings

from chardata import build_link_import, text_build_view
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES
from fashionistapulp.structure import get_structure

WRAPPED = ('https://social.example/go?url=https%3A%2F%2Froxxsolver.com%2F%3F'
           'utm_source%3Ddiscord%26build%3DAQEfJgIABDbvBwNUd28')
INNER = 'https://roxxsolver.com/?utm_source=discord&build=AQEfJgIABDbvBwNUd28'


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class WrappedBuildTests(SimpleTestCase):

    def test_only_the_inner_link_is_read_and_nothing_is_fetched(self):
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted', side_effect=AssertionError):
            for link in (WRAPPED, WRAPPED + '&tracker=1', 'https://social.example/?url=' + INNER):
                with self.subTest(link=link):
                    inner = text_build_view.lien_dans_le_lien(link)
                    self.assertTrue(inner.startswith(INNER))
                    build = build_link_import.read(inner)
                    hat = get_structure('dofus3').get_item_by_ankama_id(14063)
                    self.assertEqual(('Iop', 200, 'Two', [hat.id]),
                                     (build['char_class'], build['level'], build['name'], build['item_ids']))

    def test_a_similar_host_is_never_accepted(self):
        for host in ('roxxsolver.com.example', 'elsewhere.example', 'roxxsolver.com%40elsewhere.example'):
            link = WRAPPED.replace('roxxsolver.com', host)
            self.assertIsNone(text_build_view.lien_dans_le_lien(link))

    @override_settings(BUILD_SITES_ENABLED=())
    def test_a_disabled_site_stays_disabled(self):
        self.assertIsNone(text_build_view.lien_dans_le_lien(WRAPPED))
