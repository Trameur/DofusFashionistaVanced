# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The German and Portuguese guides and page texts keep one form of address and the words of the menus."""

import re

from django.test import SimpleTestCase

GERMAN = {
    'the smithmagic word of the game': r'(?i)schmiedemag',
    'movement points are BP': r'\bMP\b',
    'a level is a Stufe': r'\bLevels?\b',
    'the solver keeps its name': r'Löser',
    'a guide is a Guide': r'Leitf[aä]den',
    'a set is a Set': r'Panopli',
    'a characteristic is an Eigenschaft': r'[Cc]harakteristik',
    'a pet is a Vertrauter': r'[Bb]egleiter',
    'power is Schlagkraft': r'\b(Kraft|Power)\b',
    'resistance is Resistenz': r'Widerst[aä]nd',
    'the Fashionista is masculine': r'\b([Dd]ie|[Ii]n der|eine) Fashionista\b',
    'a build is masculine': r'\b([Dd]as|[Jj]edes|[Dd]ieses|[Kk]ein|[Nn]eues|anderes|eigenes) ([\w-]+-)?Build\b',
    'the reader is du': r'\bSie (sie|den|ihn|die|das|Ihr)\b|\bIhr(e|en|em|er|es)? Build',
    'straight and curly quotes do not mix': r'„[^“”"<„]*["”]',
}
PORTUGUESE = {
    'the reader is você': r'(?i)\b(teu|tua|teus|tuas|tens|podes|queres|estás|precisavas|levas|vês)\b',
    'Brazilian spelling': r'(?i)bónus|planeamento|exactamente|\btecto\b|distracção|percentagem|optimizador',
    'the solver keeps its name': r'solucionador',
    'a set is a conjunto': r'(?i)panóplia',
    'the Fashionista is masculine': r'(?i)\b(a|na|da|à) Fashionista\b',
    'a build is masculine': r'(?i)\b(a|uma|essa|sua|minha|toda|da|na) build\b',
    'quotes': r'«|»',
}


def _plain(text):
    return re.sub(r'<[^>]+>', '', text)


def _guides(language):
    from chardata.guides_content import GUIDES
    for slug, guide in GUIDES.items():
        groups = dict(guide.get('i18n_by_group') or {})
        if guide.get('i18n'):
            groups['all'] = guide['i18n']
        for group, by_language in groups.items():
            for field, text in by_language.get(language, {}).items():
                yield '%s %s %s' % (slug, group, field), _plain(text)


def _pages(language):
    from chardata import encyclopedia_view, forgemagie_view, inventory_view
    for name, table in (('encyclopedia', encyclopedia_view.LOCALIZED_UI),
                        ('monsters', encyclopedia_view.MONSTER_UI),
                        ('smithmagic', forgemagie_view.LOCALIZED_UI),
                        ('transcendence', forgemagie_view.TRANSCENDENCE_UI),
                        ('dracorunes', forgemagie_view.DRACORUNE_UI),
                        ('inventory', inventory_view.LOCALIZED_UI)):
        for key, text in table[language].items():
            yield '%s %s' % (name, key), _plain(str(text))


class TheWordsOfTheSiteTests(SimpleTestCase):

    def _check(self, language, faults):
        texts = list(_guides(language)) + list(_pages(language))
        self.assertGreater(len(texts), 300)
        for where, text in texts:
            for reason, pattern in faults.items():
                found = re.search(pattern, text)
                with self.subTest(where=where, reason=reason):
                    self.assertIsNone(found, text[max(0, found.start() - 40):found.end() + 40] if found else '')

    def test_german(self):
        self._check('de', GERMAN)

    def test_portuguese(self):
        self._check('pt', PORTUGUESE)

    def test_a_smithmagic_line_is_a_zeile_and_a_miss_a_fehlschlag(self):
        for where, text in _pages('de'):
            with self.subTest(where=where):
                self.assertNotRegex(text, r'Linien?\b|linien\b|Misserfolg')
