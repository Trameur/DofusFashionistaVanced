# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only Ankama's own files decide what the watch reports; the community sites are printed beside them."""
import contextlib
import io
import urllib.error
from unittest import mock

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module

LIVE = {'dofus3': '3.8.4.9', 'beta': '3.8.8.17'}


def _printed(function, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = function(*args)
    return result, out.getvalue()


class TheTagOfDofusdudeIsASecondOpinionTests(SimpleTestCase):

    def setUp(self):
        self.check = itemscraper_module('check_game_versions')

    def _opinion(self, answer):
        with mock.patch.object(self.check, '_json', answer):
            return _printed(self.check.second_opinion, LIVE)

    def test_a_site_that_does_not_answer_is_said_and_stops_nothing(self):
        result, text = self._opinion(mock.Mock(side_effect=urllib.error.URLError('down')))
        self.assertIsNone(result)
        self.assertEqual(2, text.count('not read'))

    def test_an_answer_without_a_tag_is_said_and_stops_nothing(self):
        _result, text = self._opinion(mock.Mock(return_value=[]))
        self.assertEqual(2, text.count('not read'))

    def test_a_late_tag_is_told_from_the_same_build(self):
        _result, text = self._opinion(mock.Mock(return_value=[{'name': '3.8.4.9'}]))
        dofus3, beta = text.splitlines()
        self.assertIn('same build', dofus3)
        self.assertIn('another build', beta)

    def test_a_new_update_waits_for_no_other_site(self):
        ours = {'dofus3': ('3.8', '3.8')}
        with mock.patch.object(self.check, 'our_patches', return_value=ours):
            flagged, text = _printed(self.check.report_updates, {'dofus3': '3.9'})
        self.assertEqual([('dofus3 update', '3.9')], flagged)
        self.assertIn('update_all.py --versions dofus3', text)
        self.assertNotIn('dofusdude', text)

    def test_the_whole_watch_ends_well_when_dofusdude_is_down(self):
        check = self.check
        import fashionista_version as ours

        def answer(url, timeout=120):
            if 'dofusdude' in url:
                raise urllib.error.URLError('down')
            return {'assetsUrl': 'https://x/%s' % ours.WATCHED_TOUCH_ASSETS}

        builds = {'dofus3': ours.FASHIONISTA_VERSION, 'beta': ours.FASHIONISTA_BETA_VERSION,
                  'dofus2': ours.FASHIONISTA_DOFUS2_VERSION, 'retro': ours.WATCHED_RETRO_BUILD}
        with mock.patch.object(check, '_json', answer), \
                mock.patch.object(check.cytrus_cdn, 'get_version', lambda key: '6.0_' + builds[key]), \
                mock.patch.object(check.cytrus_cdn, 'download_manifest', return_value=b''), \
                mock.patch.object(check, 'retro_lang_root', return_value=ours.WATCHED_RETRO_LANG_ROOT), \
                mock.patch.object(check, 'retro_lang_versions', return_value=dict(ours.WATCHED_RETRO_LANG)), \
                mock.patch.object(check, 'retro_asset_entries', return_value={}), \
                mock.patch.object(check, 'retro_asset_digest', return_value=ours.WATCHED_RETRO_ASSET_DIGEST), \
                mock.patch.object(check, 'check_touch_beta', return_value=[]), \
                mock.patch.object(check, 'check_retro_beta', return_value=[]), \
                mock.patch.object(check, 'check_update_lists', return_value=[]):
            code, text = _printed(check.main, [])
        self.assertEqual(0, code)
        self.assertEqual(2, text.count('not read'))


class TheCommunitySitesNeverFailTheSourceCheckTests(SimpleTestCase):

    def setUp(self):
        self.sources = itemscraper_module('check_sources')

    def _run(self, probes, second, *argv):
        with mock.patch.object(self.sources, 'PROBES', probes), \
                mock.patch.object(self.sources, 'SECOND_OPINIONS', second):
            return _printed(self.sources.main, list(argv))

    def test_a_community_site_that_is_down_is_shown_and_not_counted(self):
        down = mock.Mock(side_effect=urllib.error.URLError('down'))
        good = mock.Mock(return_value=(40, 'rows'))
        code, text = self._run((('retro', 'ankama', good, 20),), (('retro', 'fans', down, 10),))
        self.assertEqual(0, code)
        self.assertIn('LOW', text)
        self.assertIn('0 source(s) under floor', text)

    def test_a_file_of_ankama_that_is_missing_still_fails(self):
        down = mock.Mock(side_effect=ValueError('the client no longer has items'))
        code, _text = self._run((('dofus3', 'client', down, 20),), ())
        self.assertEqual(1, code)

    def test_the_community_sites_can_be_left_alone(self):
        asked = mock.Mock(return_value=(40, 'rows'))
        self._run((), (('retro', 'fans', asked, 10),), '--no-second-opinion')
        asked.assert_not_called()

    def test_every_dofus_version_from_a_client_is_probed_at_ankama(self):
        counted = {version for version, _name, _probe, _floor in self.sources.PROBES}
        self.assertEqual({'retro', 'dofus3', 'beta', 'dofus2', 'touch'}, counted)
        named = ' '.join(name for _version, name, _probe, _floor in self.sources.PROBES)
        for site in ('dofusdude', 'dofusdb', 'solomonk', 'dofux', 'dofusretrotools'):
            self.assertNotIn(site, named)

    def test_a_client_that_lost_a_file_the_import_reads_is_named(self):
        import cytrus_cdn
        with mock.patch.object(cytrus_cdn, 'download_manifest', return_value=b''), \
                mock.patch.object(cytrus_cdn, 'iter_files', return_value=[('data', 'a')]):
            self.assertEqual(1, self.sources._client_files('dofus3', ['a'])[0])
            with self.assertRaisesRegex(ValueError, 'no longer has b'):
                self.sources._client_files('dofus3', ['a', 'b'])
