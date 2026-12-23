# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The inventory says which rolls it does not accept, without saying what smithmagic can do."""
import json
import re

from django.test import SimpleTestCase
from django.utils.translation import override

from chardata.inventory_view import _refused_rolls
from fashionistapulp.structure import get_structure

MESSAGES = {'en': 'Not accepted here: Strength, above 71.',
            'fr': 'Non accepté ici : Force, au-dessus de 71.',
            'es': 'No se acepta aquí: Fuerza, por encima de 71.',
            'pt': 'Não aceito aqui: Força, acima de 71.',
            'de': 'Hier nicht angenommen: Stärke, über 71.'}


class TheRefusedRollMakesNoClaimAboutTheGameTests(SimpleTestCase):

    def test_the_message_in_the_five_languages(self):
        for language, expected in MESSAGES.items():
            with self.subTest(language=language), override(language):
                message = json.loads(_refused_rolls(get_structure('dofus3'), {'str': 71}).content)['message']
                self.assertEqual(expected, message.replace('\xa0', ' '))
                self.assertIsNone(re.search('smith|forge|forja|schmied', message, re.I))
