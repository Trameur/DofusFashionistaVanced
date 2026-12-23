# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Calls the server makes to third parties, against the privacy policy."""

import os
import re

from django.test import SimpleTestCase

from chardata import (dofusbook_export, dofusbook_import, dofuscreator_import,
                      dofusdb_import)

# Name the privacy policy gives each host the server calls
_HOTE_ANNONCE = {
    'www.dofusbook.net': 'DofusBook',
    'dofusbook.net': 'DofusBook',
    'retro.dofusbook.net': 'DofusBook',
    'touch.dofusbook.net': 'DofusBook',
    'd-bk.net': 'DofusBook',
    'www.d-bk.net': 'DofusBook',
    'dofuscreator.com': 'DofusCreator',
    'www.dofuscreator.com': 'DofusCreator',
    'api.dofusdb.fr': 'DofusDB',
    'api.beta.dofusdb.fr': 'DofusDB',
    'www.google.com': 'reCAPTCHA',
}

# Modules allowed to call out
_APPELANTS = {
    'dofusbook_import.py': 'urlopen',
    'dofusbook_export.py': 'urlopen',
    'dofuscreator_import.py': 'urlopen',
    'dofusdb_import.py': 'urlopen',
    'util.py': 'http_requests.post',
}

# Headers that would leak the reader's address or identity
_ENTETES_QUI_TRAHISSENT = (
    'x-forwarded-for', 'x-real-ip', 'forwarded', 'client-ip',
    'true-client-ip', 'cf-connecting-ip', 'x-client-ip',
    'cookie', 'authorization', 'from',
)


def _dossier():
    return os.path.dirname(os.path.abspath(__file__))


def _politique():
    chemin = os.path.join(_dossier(), 'templates', 'chardata', 'privacy.html')
    with open(chemin, encoding='utf-8') as f:
        return f.read()


def _hotes_appeles():
    """Import HOSTS is keyed by host, export HOSTS by game version."""
    hotes = (set(dofusbook_import.HOSTS) | set(dofusbook_import.SHORT_HOSTS)
             | set(dofusbook_export.HOSTS.values())
             | set(dofuscreator_import.HOSTS) | set(dofusdb_import.API_HOSTS.values()))
    chemin = os.path.join(_dossier(), 'util.py')
    with open(chemin, encoding='utf-8') as f:
        for adresse in re.findall(r'https://([a-z0-9.-]+)/recaptcha/',
                                  f.read()):
            hotes.add(adresse)
    return sorted(hotes)


class EveryHostTheServerCallsIsNamedTests(SimpleTestCase):

    def test_the_scan_actually_finds_the_hosts(self):
        hotes = _hotes_appeles()
        self.assertIn('www.dofusbook.net', hotes)
        self.assertIn('retro.dofusbook.net', hotes)
        self.assertIn('dofuscreator.com', hotes)
        self.assertIn('api.dofusdb.fr', hotes)
        self.assertIn('www.google.com', hotes)

    def test_every_host_has_been_decided_about(self):
        inconnus = [h for h in _hotes_appeles() if h not in _HOTE_ANNONCE]
        self.assertFalse(
            inconnus,
            'the server calls these on a reader behalf but nobody decided '
            'how the privacy policy should name them: %s' % inconnus)

    def test_every_host_is_named_in_the_policy(self):
        corps = _politique().lower()
        muets = []
        for hote in _hotes_appeles():
            nom = _HOTE_ANNONCE[hote]
            if nom.lower() not in corps:
                muets.append((hote, nom))
        self.assertFalse(
            muets,
            'the server calls these but the privacy policy never names them, '
            'so it describes a different site: %s' % muets)

    def _appelants(self):
        appelants = {}
        for nom in sorted(os.listdir(_dossier())):
            if not nom.endswith('.py') or nom.startswith('tests'):
                continue
            with open(os.path.join(_dossier(), nom), encoding='utf-8') as f:
                corps = f.read()
            # Import and export keep urlopen in a variable, never `urlopen(`
            for motif in ('urllib.request.urlopen', 'urllib.request.Request(',
                          'http_requests.post(', 'http_requests.get(',
                          'requests.post(', 'requests.get('):
                if motif in corps:
                    appelants.setdefault(nom, set()).add(motif.rstrip('('))
        return appelants

    def test_the_scan_still_finds_the_known_callers(self):
        self.assertEqual(set(_APPELANTS), set(self._appelants()))

    def test_no_fourth_place_calls_out_without_saying_so(self):
        nouveaux = sorted(set(self._appelants()) - set(_APPELANTS))
        self.assertFalse(
            nouveaux,
            'these now call a third party from the server and the privacy '
            'policy has not been told: %s' % nouveaux)


class TheOutgoingCallCarriesNoReaderTests(SimpleTestCase):

    def _capture(self, fonction, *args):
        vues = {}

        # Both modules swallow any Exception
        class Arret(BaseException):
            pass

        def ouvreur(requete, timeout=None):
            vues['url'] = requete.full_url
            vues['methode'] = requete.get_method()
            vues['entetes'] = {c.lower(): v
                               for c, v in requete.header_items()}
            vues['corps'] = requete.data
            raise Arret
        try:
            fonction(*args, opener=ouvreur)
        except Arret:
            pass
        return vues

    def _les_deux(self):
        return {
            'import': self._capture(dofusbook_import.fetch_build,
                                    'retro.dofusbook.net', '2558915'),
            'short link': self._capture(dofusbook_import.resolve_short_link,
                                        'https://d-bk.net/fr/d/abc12'),
            'export': self._capture(dofusbook_export.known_ankama_ids,
                                    'retro',
                                    [[11542]] + [[] for _ in range(9)]),
        }

    def test_nothing_that_names_the_reader_goes_out(self):
        for nom, vu in self._les_deux().items():
            for entete in _ENTETES_QUI_TRAHISSENT:
                self.assertNotIn(
                    entete, vu['entetes'],
                    'the %s call would hand DofusBook a %s header, which the '
                    'privacy policy says it does not' % (nom, entete))

    def test_the_calls_read_and_never_write(self):
        for nom, vu in self._les_deux().items():
            self.assertEqual('GET', vu['methode'], nom)
            self.assertIsNone(vu['corps'], nom)

    def test_only_the_three_measured_headers_go_out(self):
        for nom, vu in self._les_deux().items():
            self.assertEqual({'accept', 'referer', 'user-agent'},
                             set(vu['entetes']), nom)

    def test_the_project_page_is_read_with_two_headers_and_no_referer(self):
        """DofusCreator answers a bare GET with a browser User-Agent."""
        vu = self._capture(dofuscreator_import.fetch_project,
                           'dofuscreator.com', '6e9f4')
        self.assertEqual('https://dofuscreator.com/projet/6e9f4', vu['url'])
        self.assertEqual('GET', vu['methode'])
        self.assertIsNone(vu['corps'])
        self.assertEqual({'accept', 'user-agent'}, set(vu['entetes']))
        for entete in _ENTETES_QUI_TRAHISSENT:
            self.assertNotIn(entete, vu['entetes'])

    def test_the_export_asks_about_items_and_sends_nothing_else(self):
        vu = self._capture(dofusbook_export.known_ankama_ids, 'retro',
                           [[11542]] + [[] for _ in range(9)])
        self.assertIn('/api/items/', vu['url'])
        self.assertIn('ca-11542', vu['url'])
        self.assertNotIn('?', vu['url'])


class TheHandedLinkDoesNotSayWhereItCameFromTests(SimpleTestCase):

    def test_the_export_link_carries_noreferrer(self):
        chemin = os.path.join(_dossier(), 'templates', 'chardata',
                              'dofusbook_export.html')
        with open(chemin, encoding='utf-8') as f:
            corps = f.read()
        lien = re.search(r'<a[^>]*href="\{\{ link \}\}"[^>]*>', corps)
        self.assertIsNotNone(lien, 'the outgoing link is gone')
        self.assertIn('noreferrer', lien.group(0))
        self.assertIn('noopener', lien.group(0))


class ThePolicyDoesNotCountPagesTests(SimpleTestCase):

    def test_the_stale_wording_is_gone(self):
        corps = _politique()
        self.assertNotIn('library on the inventory page', corps)
        self.assertIn('the pages that read a screenshot', corps)

    def test_the_reader_really_runs_on_more_than_one_page(self):
        gabarits = os.path.join(_dossier(), 'templates', 'chardata')
        porteurs = []
        for nom in sorted(os.listdir(gabarits)):
            if not nom.endswith('.html'):
                continue
            with open(os.path.join(gabarits, nom), encoding='utf-8') as f:
                if 'tesseract' in f.read():
                    porteurs.append(nom)
        self.assertGreaterEqual(len(porteurs), 2, porteurs)


class TheNewSentencesAreTranslatedTests(SimpleTestCase):

    CHAINES = (
        '<b>DofusBook.</b> When you paste a DofusBook link, our server '
        'fetches that build from dofusbook.net; when you open one of your '
        'builds on their site, our server first asks them which of its items '
        'they know. Both calls leave from our address and not from yours, so '
        'on those steps they do not receive your address. The link we then '
        'hand you carries the gear, the level and the characteristics of that '
        'build, and nothing that names you, and your browser only reaches '
        'their site if you click it.',
        '<b>DofusCreator.</b> When you paste a link to a public DofusCreator '
        'project, our server fetches that page from dofuscreator.com. The '
        'call leaves from our address and not from yours, carries nothing '
        'that names you, and only reads.',
        '<b>DofusDB.</b> When you paste a link to a public DofusDB '
        'build, our server fetches that build from dofusdb.fr. The call '
        'leaves from our address and not from yours, carries nothing that '
        'names you, and only reads.',
        '<b>Code libraries.</b> Some of the code that makes the pages work, '
        'such as jQuery on every page and a text-reading library on the pages '
        'that read a screenshot, is fetched from Google Hosted Libraries and '
        'jsDelivr instead of from our own server, so those providers receive '
        'your IP address. Each of these files is pinned to a fingerprint, and '
        'your browser refuses to run a copy that does not match.',
    )

    def test_both_read_in_the_four_other_languages(self):
        from django.utils.translation import gettext, override
        muettes = []
        for langue in ('fr', 'es', 'pt', 'de'):
            with override(langue):
                for chaine in self.CHAINES:
                    if gettext(chaine) == chaine:
                        muettes.append((langue, chaine[:40]))
        self.assertEqual([], muettes)
