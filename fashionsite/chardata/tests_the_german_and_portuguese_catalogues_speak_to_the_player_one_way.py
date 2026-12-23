# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Portuguese catalogue says você, and a build is masculine in the German one."""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

FAULTS = {
    'pt': r'(?i)\b(teu|tua|teus|tuas|tens|podes|queres|estás|inicia sessão|cola o)\b|\bpara (o|a|os|as) \w+[aei]r\b',
    'de': r'\bFinde eines\b|\bdein eigenes\.|\b([Dd]as|[Dd]ieses|[Jj]edes|neues|eigenes) Build\b',
}


def _messages(language):
    path = Path(settings.BASE_DIR) / 'locale' / language / 'LC_MESSAGES' / 'django.po'
    text = path.read_text(encoding='utf-8')
    for block in re.findall(r'^msgstr(?:\[\d\])? ((?:"[^\n]*"\n?)+)', text, re.M):
        yield ''.join(re.findall(r'^"(.*)"$', block, re.M))


class TheCataloguesSpeakToThePlayerOneWayTests(SimpleTestCase):

    def test_no_other_form(self):
        for language, fault in FAULTS.items():
            messages = list(_messages(language))
            self.assertGreater(len(messages), 1000)
            for message in messages:
                with self.subTest(language=language, message=message[:80]):
                    self.assertNotRegex(message, fault)
