# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The site strings of the Wakfu pages: translated, in the client's words, in the site's tone."""

import ast
import contextlib
import functools
import os
import re
import sys
import unicodedata
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase
from django.utils import translation
from django.utils.translation import gettext, npgettext, ngettext, pgettext
from django.utils.translation.template import templatize

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_guides_content
from chardata.templatetags.wakfu_numbers import figure

ROOT = Path(settings.BASE_DIR).resolve()
CLIENTS = ROOT.parent / 'itemscraper' / 'wakfu_client'
LANGUAGES = ('fr', 'es', 'pt', 'de')
CLIENT_LANGUAGES = ('en', 'fr', 'es', 'pt')
CALLS = {'gettext': 1, 'gettext_lazy': 1, 'gettext_noop': 1, '_': 1, 'ngettext': 2,
         'pgettext': 1, 'pgettext_lazy': 1, 'npgettext': 2}

# Strings a language writes as English does
SAME = {
    'fr': {'%(spent)s point', 'Accessible', 'Air', 'Aptitudes', 'Budget', 'Conditions', 'Contact',
           'Costume', 'Deck', 'Description', 'Distance', 'Maximum', 'Minimums', 'Nation', 'Normal',
           'Page', 'Rune', 'Runes', 'Sources', 'Spam', 'Sublimation', 'Sublimations', 'Tank', 'Type'},
    'es': {'%(label)s:', 'Control', 'Normal', 'Sets', 'Spam'},
    'pt': {'%(label)s:', 'Deck', 'Normal', 'Spam'},
    # The stats keep the English names of the game texts German players read
    'de': {'% Damage inflicted', '% Damage inflicted on critical hits',
           '% Damage inflicted in the Fire element',
           '% Damage inflicted in the Water element',
           '% Damage inflicted in the Earth element',
           '% Damage inflicted in the Air element',
           '% Damage inflicted on normal hits', '% Damage inflicted with Light', '% HP',
           '% Heals performed', '% Heals performed on critical hits',
           '% Heals performed on normal hits', '% Indirect damage', '% Life steal',
           '%(label)s:', 'Armor', 'Budget', 'Control', 'Deck', 'Details', 'Maximum', 'Name',
           'Nation', 'Normal', 'Osamodas summon cooldown', 'Prospecting', 'Quadramental Breeze',
           'Rune', 'Sets', 'Spam', 'Stasis Point', 'Sublimation', 'Tank'},
}

# (client key, context, msgid, French, Spanish, Portuguese)
CLIENT_WORDS = (
    ('desc.equipment.head', None, 'Helmet', 'Casque', 'Casco', 'Capacete'),
    ('desc.equipment.neck', None, 'Amulet', 'Amulette', 'Amuleto', 'Amuleto'),
    ('desc.equipment.chest', None, 'Breastplate', 'Plastron', 'Coraza', 'Peitoral'),
    ('desc.equipment.shoulder', None, 'Epaulettes', 'Épaulettes', 'Hombreras', 'Dragonas'),
    ('content.15.32232', 'wakfu', 'Cloak', 'Cape', 'Capa', 'Capa'),
    ('desc.equipment.belt', None, 'Belt', 'Ceinture', 'Cinturón', 'Cinto'),
    ('desc.equipment.legs', None, 'Boots', 'Bottes', 'Botas', 'Botas'),
    ('desc.equipment.pet', None, 'Pet', 'Familier', 'Mascota', 'Mascote'),
    ('desc.equipment.costume', None, 'Costume', 'Costume', 'Ropa', 'Traje'),
    ('AIR', None, 'Air', 'Air', 'Aire', 'Ar'),
    ('FIRE', None, 'Fire', 'Feu', 'Fuego', 'Fogo'),
    ('WATER', None, 'Water', 'Eau', 'Agua', 'Água'),
    ('EARTH', None, 'Earth', 'Terre', 'Tierra', 'Terra'),
    ('breed.role.name.1', None, 'Positioning', 'Placement', 'Posicionamiento', 'Posicionamento'),
    ('breed.role.name.4', None, 'Support', 'Soutien', 'Apoyo', 'Apoio'),
    ('breed.role.name.5', 'wakfu', 'Damage', 'Dégâts', 'Daños', 'Danos'),
    ('area', None, 'Area', 'Zone', 'Zona', 'Área'),
    ('spellProperty.8', None, 'Single target', 'Monocible', 'Monobjetivo', 'Alvo único'),
    ('content.8.5087', 'wakfu', 'Melee', 'Mêlée', 'Melé', 'Curta distância'),
    ('content.8.5086', None, 'Distance', 'Distance', 'Distancia', 'Distância'),
    ('range', 'wakfu', 'Range', 'Portée', 'Alcance', 'Alcance'),
    ('loot.type.0', 'wakfu', 'Prospecting', 'Prospection', 'Prospección', 'Prospecção'),
    ('FEROCITY', None, 'Critical hit', 'Coup critique', 'Golpe crítico', 'Golpe crítico'),
    ('armor', None, 'Armor', 'Armure', 'Armadura', 'Armadura'),
    ('slots', None, 'Sockets', 'Châsses', 'Engarces', 'Engastes'),
    ('gemEffects', None, 'Runes', 'Runes', 'Runas', 'Runas'),
    ('sublimations', None, 'Sublimations', 'Sublimations', 'Sublimaciones', 'Sublimações'),
    ('content.15.27083', None, 'Shards', 'Éclats', 'Esquirlas', 'Fragmentos'),
    ('enchantment.machine.name', None, 'Enchantment workshop',
     "Atelier d'enchantement", 'Taller de encantamiento', 'Ateliê de encantamento'),
    ('build.spell.passive', None, 'Passives', 'Passifs', 'Pasivos', 'Passivos'),
    ('activeSpells', None, 'Spells', 'Sorts', 'Hechizos', 'Feitiços'),
    ('content.38.593', None, 'Sidekicks', 'Compagnons', 'Compañeros', 'Companheiros'),
    ('characterCreation.nation', None, 'Nation', 'Nation', 'Nación', 'Nação'),
    ('market.characteristics', None, 'Characteristics',
     'Caractéristiques', 'Características', 'Características'),
    ('red', None, 'Red', 'Rouge', 'Rojo', 'Vermelho'),
    ('green', None, 'Green', 'Vert', 'Verde', 'Verde'),
    ('blue', None, 'Blue', 'Bleu', 'Azul', 'Azul'),
    ('white', None, 'White', 'Blanc', 'Blanco', 'Branco'),
    ('title.rarity.5', None, 'Relic', 'Relique', 'Reliquia', 'Relíquia'),
    ('characterCreation.characterName', 'wakfu', 'Character Name',
     'Nom du personnage', 'Nombre del personaje', 'Nome do personagem'),
)

# Words the site keeps out of its own sentences
FORBIDDEN = {
    'fr': r'\b(vous|votre|vos|projets?)\b',
    'es': r'\b(usted|ustedes|proyectos?)\b',
    'pt': r'\bprojetos?\b',
    'de': r'\b(Ihre?[nmrs]?|Projekte?|Level|Minima|Fassung|Fertigkeiten)\b|(?<=[a-z,] )Sie\b',
    'en': r'\bprojects?\b',
}
PROMISES = r'(?i)\b(optimal\w*|optimum|optimaux|[óo]ptim[oa]s?)\b'


def _python_strings(source):
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, 'id', getattr(node.func, 'attr', ''))
        if name not in CALLS:
            continue
        texts = [one.value for one in node.args
                 if isinstance(one, ast.Constant) and isinstance(one.value, str)]
        context = texts.pop(0) if name.startswith(('pgettext', 'npgettext')) and texts else None
        if len(texts) >= CALLS[name]:
            yield context, texts[0], texts[1] if CALLS[name] == 2 else None


_CALL = re.compile(r'\b(?:npgettext|pgettext|ngettext|gettext|_)\((?=u?[\'"])')


def _template_strings(source):
    written = templatize(source)
    for found in _CALL.finditer(written):
        depth, quote, end = 0, '', found.end() - 1
        while True:
            letter = written[end]
            if quote:
                if letter == '\\':
                    end += 1
                elif letter == quote:
                    quote = ''
            elif letter in '\'"':
                quote = letter
            elif letter == '(':
                depth += 1
            elif letter == ')':
                depth -= 1
                if not depth:
                    break
            end += 1
        call = re.sub(r',\s*count\b.*$', ')', written[found.start():end + 1], flags=re.S)
        yield from _python_strings(call)


@functools.lru_cache(maxsize=None)
def site_strings():
    """{(context, msgid, plural)} of the Wakfu templates and modules."""
    here = ROOT / 'chardata'
    found = set()
    for path in here.glob('wakfu_*.py'):
        found.update(_python_strings(path.read_text(encoding='utf-8')))
    for path in (here / 'templates' / 'chardata' / 'wakfu').glob('*.html'):
        found.update(_template_strings(path.read_text(encoding='utf-8')))
    return frozenset(found)


def translated(language, context, msgid, plural=None):
    with translation.override(language):
        if plural is None:
            return [pgettext(context, msgid) if context else gettext(msgid)]
        return [npgettext(context, msgid, plural, count) if context
                else ngettext(msgid, plural, count) for count in (1, 2)]


@functools.lru_cache(maxsize=None)
def client_texts():
    """{language: {key: text}} of the newest client on this machine, {} when there is none."""
    held = sorted(CLIENTS.glob('*/i18n_en.jar'), key=lambda path: path.stat().st_mtime)
    if not held:
        return {}
    tools = str(CLIENTS.parent)
    sys.path.insert(0, tools)
    try:
        import wakfu_client
    finally:
        sys.path.remove(tools)
    return {language: wakfu_client._properties(held[-1].with_name('i18n_%s.jar' % language),
                                               language)
            for language in CLIENT_LANGUAGES}


def plain(text):
    """Case and accents dropped: the client writes Eclats and Epaulettes without them."""
    return ''.join(one for one in unicodedata.normalize('NFD', text.strip().casefold())
                   if not unicodedata.combining(one))


class EveryWakfuSiteStringIsTranslatedInTheWordsOfTheGameTests(SimpleTestCase):
    def test_every_string_of_the_wakfu_pages_has_its_own_text_in_each_language(self):
        self.assertGreater(len(site_strings()), 500)
        for language in LANGUAGES:
            untranslated = {
                msgid for context, msgid, plural in site_strings()
                if any(letter.isalpha() for letter in msgid)
                and translated(language, context, msgid, plural)[0] == msgid}
            self.assertEqual(SAME[language], untranslated, language)

    def test_no_string_of_the_wakfu_pages_breaks_the_tone_of_the_site(self):
        for language, banned in FORBIDDEN.items():
            texts = [text for one in site_strings() for text in translated(language, *one)]
            texts += [str(value) for guide in wakfu_guides_content.GUIDES.values()
                      for value in guide['i18n'][language].values()]
            for text in texts:
                shown = re.sub(r'<[^>]*>|\[\[[^\]]*\]\]', ' ', text)
                self.assertNotRegex(shown, banned, language)
                self.assertNotRegex(shown, PROMISES, language)
                self.assertNotRegex(shown, '[\u2013\u2014\u2600-\u27bf\U0001f000-\U0001faff]',
                                    language)

    def test_the_words_the_game_has_are_the_ones_the_site_writes(self):
        for key, context, msgid, *words in CLIENT_WORDS:
            self.assertEqual(words, [translated(language, context, msgid)[0]
                                     for language in CLIENT_LANGUAGES[1:]], key)

    def test_the_words_pinned_here_are_the_ones_of_the_client(self):
        texts = client_texts()
        if not texts:
            self.skipTest('no decoded Wakfu client on this machine')
        for key, _context, msgid, *words in CLIENT_WORDS:
            self.assertEqual([plain(one) for one in (msgid, *words)],
                             [plain(texts[language][key]) for language in CLIENT_LANGUAGES], key)

    def test_a_stat_label_reads_alone_in_every_language(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        with contextlib.closing(data.connect()) as conn:
            for language in CLIENT_LANGUAGES:
                labels = data.stat_labels(conn, language)
                self.assertGreater(len(labels), 25)
                for key, label in labels.items():
                    self.assertTrue(label[0].isupper(), (language, key, label))
                    self.assertNotRegex(label, r'(?i)^de ', (language, key))

    def test_a_figure_takes_the_marks_of_the_readers_language(self):
        for language, thousands, decimals in (
                ('en', '12,345', '1,234.5'), ('fr', '12\u202f345', '1\u202f234,5'),
                ('es', '12\xa0345', '1\xa0234,5'), ('pt', '12.345', '1.234,5'),
                ('de', '12.345', '1.234,5')):
            with translation.override(language):
                self.assertEqual([thousands, decimals, '-461', ''],
                                 [figure(12345), figure(1234.5), figure(-461), figure('')])
