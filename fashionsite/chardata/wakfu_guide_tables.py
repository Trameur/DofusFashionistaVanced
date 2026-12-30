# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The numbers, names and tables of the Wakfu guides, read from the data and the solver's modules.

A guide body holds [[name]] or [[name:argument:...]] tokens and [[if:sublimations]]...[[/if]]
passages; fill() replaces them for one language.
"""

import contextlib
import functools
import html
import re

from django.conf import settings
from django.urls import reverse
from django.utils import translation

from chardata import wakfu_encyclopedia_data as data
from fashionistapulp import (wakfu_aptitudes, wakfu_defense, wakfu_presets, wakfu_runes,
                             wakfu_solve, wakfu_sublimations, wakfu_value)
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_aura import SHARE_ACTION
from fashionistapulp.wakfu_slots import LEGACY_RARITY
from fashionistapulp.wakfu_stats import OUT_OF_COMBAT_CAPS

ENGLISH_ONLY_LANGUAGES = ('de',)
DECIMAL_POINT = ('en',)
GROUPING = {'en': ',', 'fr': '\u202f', 'es': '\u00a0'}
SPACED_PERCENT = ('fr', 'de')
CHARGES_TEXT = 'enchantment.tutorial.global.desc'
REFUND_TEXT = 'enchantment.tutorial.effects.desc'
EXAMPLE = {
    'base': 100, 'mastery': 800, 'critical_mastery': 400, 'ferocity': 20,
    'resistance': 500, 'hit': 1000, 'item_level': 200,
}
POINT_LEVELS = (20, 50, 100, 150, 200)
INTELLIGENCE, STRENGTH, AGILITY, FORTUNE, MAJOR = 2, 3, 4, 5, 6
HP_PERCENT, RESISTANCE, MASTERY, DISTANCE, FLAT_HP = 1, 16, 23, 30, 31
CRITICAL, CRITICAL_MASTERY, ACTION_POINT, INFLICTED, INDIRECT = 9, 11, 2, 8, 39
POSITION_TYPES = {'HEAD': 134, 'NECK': 120, 'CHEST': 136, 'SHOULDERS': 138, 'BACK': 132,
                  'BELT': 133, 'LEGS': 119, 'LEFT_HAND': 103, 'RIGHT_HAND': 103}

TEXT = {
    'fr': {
        'and': 'et', 'weapon': 'Arme', 'yes': 'oui', 'no': 'non',
        'colours': {1: 'rouge', 2: 'verte', 3: 'bleue', 4: 'blanche'},
        'situation': 'Situation', 'damage': 'Dégâts',
        'hit_normal': 'Coup normal', 'hit_critical': 'Coup critique, sans maîtrise critique',
        'hit_critical_mastery': 'Coup critique avec {critical_mastery} de maîtrise critique',
        'hit_rear': 'Coup normal dans le dos',
        'hit_resisted': 'Coup normal face à {resistance} de résistance',
        'chance': 'Chances de coup critique', 'average': 'Coup moyen',
        'plus_mastery': '+100 de maîtrise', 'plus_critical_mastery': '+100 de maîtrise critique',
        'plus_critical': '+10 % de coup critique',
        'raw': 'Résistance', 'reduction': 'Réduction', 'left': 'Un coup de {hit} devient',
        'role': 'Rôle', 'shares': 'Ce qui compte, et son poids',
        'roles': {'damage': 'Dégâts (mêlée, distance ou les deux)', 'tank': 'Tank',
                  'heal': 'Soin', 'support': 'Soutien', 'placement': 'Placement',
                  'hindrance': 'Entrave', 'mule': 'Mule'},
        'components': {'damage': 'dégâts', 'life': 'vie effective', 'heal': 'soins',
                       'armor': 'armure', 'placement': 'placement', 'hindrance': 'entrave',
                       'lock': 'tacle', 'dodge': 'esquive', 'initiative': 'initiative',
                       'mule': 'sagesse et prospection'},
        'colour': 'Couleur', 'effect': 'Rune', 'top_value': 'Valeur au niveau {top}',
        'doubled_value': 'Doublée', 'doubled_on': 'Doublée sur',
        'not_counted': 'non compté par le site',
        'tier': 'Niveau de rune', 'item_level': "Niveau de l'objet",
        'step_cost': 'Éclats pour ce niveau', 'total_cost': 'Éclats au total',
        'sublimation': 'Sublimation', 'order': 'Ordre des châsses',
        'first_level': 'Au niveau 1', 'cap': 'Niveau maximum', 'at_cap': 'Au maximum',
        'no_cap': 'sans',
        'sockets': "Châsses de l'objet", 'fits': 'La sublimation se pose',
        'worn': 'Niveaux portés', 'counted': 'Niveau compté', 'gives': 'Donne',
        'level': 'Niveau', 'aptitude': 'Aptitude', 'per_point': 'Par point',
        'max_points': 'Points max', 'at_max': 'Au maximum',
        'already': '% de PV déjà obtenus', 'ten_hp': '10 points en % de PV',
        'ten_resistance': '10 points en résistance', 'spent': '20 points dans',
        'gain': 'Gain', 'ap_owned': 'PA avant le point', 'major_choice': 'Point majeur dans',
    },
    'en': {
        'and': 'and', 'weapon': 'Weapon', 'yes': 'yes', 'no': 'no',
        'colours': {1: 'red', 2: 'green', 3: 'blue', 4: 'white'},
        'situation': 'Situation', 'damage': 'Damage',
        'hit_normal': 'Normal hit', 'hit_critical': 'Critical hit, no critical mastery',
        'hit_critical_mastery': 'Critical hit with {critical_mastery} critical mastery',
        'hit_rear': 'Normal hit from behind',
        'hit_resisted': 'Normal hit into {resistance} resistance',
        'chance': 'Critical hit chance', 'average': 'Average hit',
        'plus_mastery': '+100 mastery', 'plus_critical_mastery': '+100 critical mastery',
        'plus_critical': '+10% critical hit',
        'raw': 'Resistance', 'reduction': 'Reduction', 'left': 'A hit of {hit} becomes',
        'role': 'Role', 'shares': 'What counts, and how much',
        'roles': {'damage': 'Damage (melee, distance or both ranges)', 'tank': 'Tank',
                  'heal': 'Healing', 'support': 'Support', 'placement': 'Positioning',
                  'hindrance': 'Hindrance', 'mule': 'Mule'},
        'components': {'damage': 'damage', 'life': 'effective life', 'heal': 'heals',
                       'armor': 'armor', 'placement': 'positioning', 'hindrance': 'hindrance',
                       'lock': 'lock', 'dodge': 'dodge', 'initiative': 'initiative',
                       'mule': 'wisdom and prospecting'},
        'colour': 'Color', 'effect': 'Rune', 'top_value': 'Value at level {top}',
        'doubled_value': 'Doubled', 'doubled_on': 'Doubled on',
        'not_counted': 'not counted by the site',
        'tier': 'Rune level', 'item_level': 'Item level',
        'step_cost': 'Shards for this level', 'total_cost': 'Shards in total',
        'sublimation': 'Sublimation', 'order': 'Socket order',
        'first_level': 'At level 1', 'cap': 'Highest level', 'at_cap': 'At the highest',
        'no_cap': 'none',
        'sockets': 'Sockets of the item', 'fits': 'The sublimation fits',
        'worn': 'Levels worn', 'counted': 'Level counted', 'gives': 'Gives',
        'level': 'Level', 'aptitude': 'Characteristic', 'per_point': 'Per point',
        'max_points': 'Max points', 'at_max': 'At the maximum',
        'already': '% HP you already have', 'ten_hp': '10 points in % HP',
        'ten_resistance': '10 points in resistance', 'spent': '20 points in',
        'gain': 'Gain', 'ap_owned': 'AP before the point', 'major_choice': 'Major point in',
    },
    'es': {
        'and': 'y', 'weapon': 'Arma', 'yes': 'sí', 'no': 'no',
        'colours': {1: 'rojo', 2: 'verde', 3: 'azul', 4: 'blanco'},
        'situation': 'Situación', 'damage': 'Daños',
        'hit_normal': 'Golpe normal', 'hit_critical': 'Golpe crítico, sin dominio crítico',
        'hit_critical_mastery': 'Golpe crítico con {critical_mastery} de dominio crítico',
        'hit_rear': 'Golpe normal por la espalda',
        'hit_resisted': 'Golpe normal contra {resistance} de resistencia',
        'chance': 'Probabilidad de golpe crítico', 'average': 'Golpe medio',
        'plus_mastery': '+100 de dominio', 'plus_critical_mastery': '+100 de dominio crítico',
        'plus_critical': '+10% de golpe crítico',
        'raw': 'Resistencia', 'reduction': 'Reducción', 'left': 'Un golpe de {hit} se queda en',
        'role': 'Rol', 'shares': 'Lo que cuenta, y cuánto pesa',
        'roles': {'damage': 'Daños (melé, distancia o ambas)', 'tank': 'Tanque',
                  'heal': 'Curas', 'support': 'Apoyo', 'placement': 'Posicionamiento',
                  'hindrance': 'Traba', 'mule': 'Mula'},
        'components': {'damage': 'daños', 'life': 'vida efectiva', 'heal': 'curas',
                       'armor': 'armadura', 'placement': 'posicionamiento',
                       'hindrance': 'traba', 'lock': 'placaje', 'dodge': 'esquiva',
                       'initiative': 'iniciativa', 'mule': 'sabiduría y prospección'},
        'colour': 'Color', 'effect': 'Runa', 'top_value': 'Valor a nivel {top}',
        'doubled_value': 'Duplicado', 'doubled_on': 'Se duplica en',
        'not_counted': 'el sitio no lo cuenta',
        'tier': 'Nivel de runa', 'item_level': 'Nivel del objeto',
        'step_cost': 'Esquirlas para este nivel', 'total_cost': 'Esquirlas en total',
        'sublimation': 'Sublimación', 'order': 'Orden de los engarces',
        'first_level': 'A nivel 1', 'cap': 'Nivel máximo', 'at_cap': 'Al máximo',
        'no_cap': 'sin límite',
        'sockets': 'Engarces del objeto', 'fits': 'La sublimación encaja',
        'worn': 'Niveles equipados', 'counted': 'Nivel que cuenta', 'gives': 'Da',
        'level': 'Nivel', 'aptitude': 'Característica', 'per_point': 'Por punto',
        'max_points': 'Puntos máx.', 'at_max': 'Al máximo',
        'already': '% de PdV que ya tienes', 'ten_hp': '10 puntos en % de PdV',
        'ten_resistance': '10 puntos en resistencia', 'spent': '20 puntos en',
        'gain': 'Ganancia', 'ap_owned': 'PA antes del punto', 'major_choice': 'Punto mayor en',
    },
    'pt': {
        'and': 'e', 'weapon': 'Arma', 'yes': 'sim', 'no': 'não',
        'colours': {1: 'vermelho', 2: 'verde', 3: 'azul', 4: 'branco'},
        'situation': 'Situação', 'damage': 'Danos',
        'hit_normal': 'Golpe normal', 'hit_critical': 'Golpe crítico, sem domínio de crítico',
        'hit_critical_mastery': 'Golpe crítico com {critical_mastery} de domínio de crítico',
        'hit_rear': 'Golpe normal pelas costas',
        'hit_resisted': 'Golpe normal contra {resistance} de resistência',
        'chance': 'Chance de golpe crítico', 'average': 'Golpe médio',
        'plus_mastery': '+100 de domínio', 'plus_critical_mastery': '+100 de domínio de crítico',
        'plus_critical': '+10% de golpe crítico',
        'raw': 'Resistência', 'reduction': 'Redução', 'left': 'Um golpe de {hit} vira',
        'role': 'Função', 'shares': 'O que conta, e com que peso',
        'roles': {'damage': 'Danos (curta distância, distância ou ambas)', 'tank': 'Tanque',
                  'heal': 'Curas', 'support': 'Apoio', 'placement': 'Posicionamento',
                  'hindrance': 'Entrave', 'mule': 'Mula'},
        'components': {'damage': 'danos', 'life': 'vida efetiva', 'heal': 'curas',
                       'armor': 'armadura', 'placement': 'posicionamento',
                       'hindrance': 'entrave', 'lock': 'bloqueio', 'dodge': 'esquiva',
                       'initiative': 'iniciativa', 'mule': 'sabedoria e prospecção'},
        'colour': 'Cor', 'effect': 'Runa', 'top_value': 'Valor no nível {top}',
        'doubled_value': 'Dobrado', 'doubled_on': 'Dobra em',
        'not_counted': 'o site não conta',
        'tier': 'Nível de runa', 'item_level': 'Nível do item',
        'step_cost': 'Fragmentos para este nível', 'total_cost': 'Fragmentos no total',
        'sublimation': 'Sublimação', 'order': 'Ordem dos engastes',
        'first_level': 'No nível 1', 'cap': 'Nível máximo', 'at_cap': 'No máximo',
        'no_cap': 'sem limite',
        'sockets': 'Engastes do item', 'fits': 'A sublimação encaixa',
        'worn': 'Níveis equipados', 'counted': 'Nível contado', 'gives': 'Dá',
        'level': 'Nível', 'aptitude': 'Habilidade', 'per_point': 'Por ponto',
        'max_points': 'Pontos máx.', 'at_max': 'No máximo',
        'already': '% de PV que você já tem', 'ten_hp': '10 pontos em % de PV',
        'ten_resistance': '10 pontos em resistência', 'spent': '20 pontos em',
        'gain': 'Ganho', 'ap_owned': 'PA antes do ponto', 'major_choice': 'Ponto principal em',
    },
    'de': {
        'and': 'und', 'weapon': 'Waffe', 'yes': 'ja', 'no': 'nein',
        'colours': {1: 'rot', 2: 'grün', 3: 'blau', 4: 'weiß'},
        'situation': 'Situation', 'damage': 'Schaden',
        'hit_normal': 'Normaler Treffer',
        'hit_critical': 'Kritischer Treffer ohne Critical Mastery',
        'hit_critical_mastery':
            'Kritischer Treffer mit {critical_mastery} Critical Mastery',
        'hit_rear': 'Normaler Treffer in den Rücken',
        'hit_resisted': 'Normaler Treffer gegen {resistance} Resistance',
        'chance': 'Kritische Trefferchance', 'average': 'Durchschnittlicher Treffer',
        'plus_mastery': '+100 Mastery',
        'plus_critical_mastery': '+100 Critical Mastery',
        'plus_critical': '+10 % Critical Hit',
        'raw': 'Resistance', 'reduction': 'Verringerung', 'left': 'Aus {hit} Schaden werden',
        'role': 'Rolle', 'shares': 'Was zählt, und wie stark',
        'roles': {'damage': 'Schaden (Nahkampf, Fernkampf oder beides)', 'tank': 'Tank',
                  'heal': 'Heilung', 'support': 'Unterstützung', 'placement': 'Positionierung',
                  'hindrance': 'Behinderung', 'mule': 'Mule'},
        'components': {'damage': 'Schaden', 'life': 'effektives Leben', 'heal': 'Heilung',
                       'armor': 'Armor', 'placement': 'Positionierung',
                       'hindrance': 'Behinderung', 'lock': 'Lock', 'dodge': 'Dodge',
                       'initiative': 'Initiative', 'mule': 'Wisdom und Prospecting'},
        'colour': 'Farbe', 'effect': 'Rune', 'top_value': 'Wert auf Stufe {top}',
        'doubled_value': 'Verdoppelt', 'doubled_on': 'Verdoppelt auf',
        'not_counted': 'zählt die Seite nicht',
        'tier': 'Runenstufe', 'item_level': 'Gegenstandsstufe',
        'step_cost': 'Splitter für diese Stufe', 'total_cost': 'Splitter insgesamt',
        'sublimation': 'Sublimation', 'order': 'Reihenfolge der Sockel',
        'first_level': 'Auf Stufe 1', 'cap': 'Höchste Stufe', 'at_cap': 'Auf der höchsten',
        'no_cap': 'keine',
        'sockets': 'Sockel des Gegenstands', 'fits': 'Die Sublimation passt',
        'worn': 'Getragene Stufen', 'counted': 'Gezählte Stufe', 'gives': 'Gibt',
        'level': 'Stufe', 'aptitude': 'Eigenschaft', 'per_point': 'Pro Punkt',
        'max_points': 'Max. Punkte', 'at_max': 'Voll ausgebaut',
        'already': '% HP, die du schon hast', 'ten_hp': '10 Punkte in % HP',
        'ten_resistance': '10 Punkte in Resistance', 'spent': '20 Punkte in',
        'gain': 'Gewinn', 'ap_owned': 'AP vor dem Punkt', 'major_choice': 'Major-Punkt in',
    },
}
LANGUAGES = tuple(TEXT)

_TOKEN = re.compile(r'\[\[([a-z_]+)((?::[^\]:]+)*)\]\]')
_IF_SUBLIMATIONS = re.compile(r'\[\[if:sublimations\]\](.*?)\[\[/if\]\]', re.S)


def number(value, language, digits=0):
    """A number as the language writes it, without a useless zero after the point."""
    text = '{:,.{}f}'.format(value, digits)
    whole, _point, fraction = text.partition('.')
    whole = whole.replace(',', GROUPING.get(language, '.'))
    fraction = fraction.rstrip('0')
    if not fraction:
        return whole
    return whole + ('.' if language in DECIMAL_POINT else ',') + fraction


def percent(value, language, digits=0):
    return number(value, language, digits) + (
        '\u00a0%' if language in SPACED_PERCENT else '%')


def _signed(text):
    return text if text.startswith('-') else '+' + text


def _game_language(language):
    return 'en' if language in ENGLISH_ONLY_LANGUAGES else language


def game_text(text, language):
    """Escaped game text, marked as English where the game has no text in the language."""
    escaped = html.escape(text, quote=False)
    if language in ENGLISH_ONLY_LANGUAGES:
        return '<span lang="en">%s</span>' % escaped
    return escaped


def _table(heads, rows, language):
    """rows: lists of cells, the first one a row heading; a bare string is a full-width heading."""
    out = ['<div class="fm-guide-table" tabindex="0"><table><thead><tr>']
    out.extend('<th scope="col">%s</th>' % head for head in heads)
    out.append('</tr></thead><tbody>')
    for row in rows:
        if isinstance(row, str):
            out.append('<tr class="fm-guide-table-group"><th scope="colgroup" colspan="%d">%s'
                       '</th></tr>' % (len(heads), row))
            continue
        out.append('<tr><th scope="row">%s</th>%s</tr>' % (
            row[0], ''.join('<td>%s</td>' % cell for cell in row[1:])))
    out.append('</tbody></table></div>')
    return ''.join(out)


def _structure():
    return get_structure('wakfu')


def top_level():
    return wakfu_presets.bracket_of(10 ** 6)[1]


def _query(sql, parameters):
    with contextlib.closing(data.connect()) as conn:
        return conn.execute(sql, parameters).fetchall()


def _labels(language):
    with contextlib.closing(data.connect()) as conn:
        labels = data.stat_labels(conn, _game_language(language))
    structure = _structure()
    abilities = wakfu_aptitudes.table(structure, top_level(), False).abilities
    for ident, (_category, _cap, lines, _notes) in sorted(abilities.items()):
        if len(lines) == 1:
            labels.setdefault(lines[0][0], _ability_name(ident, language).lstrip('% '))
    labels['indirect_dmg'] = _ability_name(INDIRECT, language).lstrip('% ')
    return labels


_PERCENT_KEYS = frozenset((
    'ferocity', 'block', 'hp_percent', 'final_dmg_in_percent', 'final_heal_in_percent',
    'armor_given_percent', 'armor_received_percent', 'indirect_dmg', 'life_stolen_bonus'))


def _stat_line(key, value, language, labels):
    amount = (percent if key in _PERCENT_KEYS else number)(value, language, 1)
    return '%s %s' % (_signed(amount), game_text(labels[key], language))


def _ability_name(ident, language):
    return _structure().aptitude_ability_names[(ident, _game_language(language))]


def _token_ability(language, ident):
    return game_text(_ability_name(int(ident), language), language)


def _token_category(language, ident):
    names = _structure().aptitude_category_names
    return game_text(names[(int(ident), _game_language(language))], language)


def _token_rule(language, name, content=None):
    value = wakfu_value.rule(name)
    return number(value[content] if content else value, language, 2)


def _token_percent(language, name, content=None):
    value = wakfu_value.rule(name)
    return percent(100 * (value[content] if content else value), language, 1)


def _token_bonus(language, name):
    return percent(100 * (wakfu_value.rule(name) - 1), language, 1)


def _token_points(language, name):
    return percent(wakfu_value.rule(name), language, 1)


def _token_inverse(language, name):
    return percent(1 / wakfu_value.rule(name), language, 1)


def _token_complement(language, name):
    return percent(100 * (1 - wakfu_value.rule(name)), language, 1)


def _token_cap(language, name):
    return number(OUT_OF_COMBAT_CAPS[name], language)


def _token_example(language, name):
    return number(EXAMPLE[name], language)


def _token_top(language):
    return number(top_level(), language)


def _token_rarity(language, ident=str(LEGACY_RARITY)):
    (name,), = _query('SELECT name FROM rarity_names WHERE rarity = ? AND language = ?',
                      (int(ident), _game_language(language)))
    return game_text(name, language)


def _token_link(language, target):
    from chardata.wakfu_guides_content import slug_for
    if target in ('credits', 'home', 'setup'):
        return reverse('wakfu:' + target)
    with translation.override(settings.LANGUAGE_CODE):
        return reverse('wakfu:guide', args=[slug_for(target, language)])


def _client_number(key, pattern):
    (text,), = _query('SELECT text FROM client_enchantment_texts WHERE key = ? AND language = ?',
                      (key, 'en'))
    return int(re.search(pattern, text).group(1))


def _token_charges(language):
    return number(_client_number(CHARGES_TEXT, r'yields (\d+) charges'), language)


def _token_refund(language):
    return percent(_client_number(REFUND_TEXT, r'recover (\d+)%'), language)


def _hit_rows(language):
    words = {name: number(value, language) for name, value in EXAMPLE.items()}
    base, mastery = EXAMPLE['base'], EXAMPLE['mastery']
    hits = (
        ('hit_normal', wakfu_value.hit_damage(base, mastery)),
        ('hit_critical', wakfu_value.hit_damage(base, mastery, critical=True)),
        ('hit_critical_mastery', wakfu_value.hit_damage(
            base, mastery, critical=True, critical_mastery=EXAMPLE['critical_mastery'])),
        ('hit_rear', wakfu_value.hit_damage(
            base, mastery, orientation=wakfu_value.rule('rear_hit_multiplier'))),
        ('hit_resisted', wakfu_value.hit_damage(
            base, mastery,
            resistance=wakfu_defense.resistance_percent(EXAMPLE['resistance']))),
    )
    return [(TEXT[language][name].format(**words), hit) for name, hit in hits]


def _table_hit(language):
    text = TEXT[language]
    return _table([text['situation'], text['damage']],
                  [[name, number(hit, language)] for name, hit in _hit_rows(language)], language)


def _average(mastery, critical_mastery, ferocity):
    chance = wakfu_value.critical_chance(ferocity)
    return EXAMPLE['base'] * wakfu_value.expected_factor(mastery, critical_mastery, chance)


def critical_rows():
    """[(chance, average hit, gain of 100 mastery, of 100 critical mastery, of 10 % chance)]."""
    bare = wakfu_value.rule('base_critical_hit_percent')
    mastery, critical = EXAMPLE['mastery'], EXAMPLE['critical_mastery']
    rows = []
    for chance in (bare, 20, 40, 60, 80, 100):
        ferocity = chance - bare
        now = _average(mastery, critical, ferocity)
        rows.append((chance, now, _average(mastery + 100, critical, ferocity) - now,
                     _average(mastery, critical + 100, ferocity) - now,
                     _average(mastery, critical, ferocity + 10) - now))
    return rows


def _table_critical(language):
    text = TEXT[language]
    return _table(
        [text['chance'], text['average'], text['plus_mastery'], text['plus_critical_mastery'],
         text['plus_critical']],
        [[percent(chance, language), number(now, language)]
         + [_signed(number(gain, language, 1)) for gain in gains]
         for chance, now, *gains in critical_rows()], language)


def _cap_resistance():
    cap = wakfu_defense.rule('resistance_cap_percent')
    return next(raw for raw in range(0, 10 ** 4)
                if wakfu_defense.resistance_percent(raw) == cap)


def _token_resistance_cap(language):
    return number(_cap_resistance(), language)


def _table_resistance(language):
    text = TEXT[language]
    rows = []
    for raw in (*range(100, _cap_resistance(), 100), _cap_resistance()):
        reduction = wakfu_defense.resistance_percent(raw)
        rows.append([number(raw, language), percent(reduction, language),
                     number(EXAMPLE['hit'] * (100 - reduction) / 100, language)])
    return _table([text['raw'], text['reduction'],
                   text['left'].format(hit=number(EXAMPLE['hit'], language))], rows, language)


def role_shares():
    """[(role key, {component: share})] before what a class changes, damage first."""
    damage = {'damage': 1, 'life': wakfu_value.rule('defense_weight')}
    return [('damage', damage)] + list(wakfu_presets.STARTING_SHARES.items())


def _table_roles(language):
    text = TEXT[language]
    return _table(
        [text['role'], text['shares']],
        [[text['roles'][role], ', '.join(
            '%s %s' % (text['components'][name], percent(100 * share, language, 1))
            for name, share in sorted(shares.items(), key=lambda one: -one[1]))]
         for role, shares in role_shares()], language)


def _colour(ident, language):
    return '<span class="fm-guide-socket fm-guide-socket-%d">%s</span>' % (
        ident, TEXT[language]['colours'][ident])


def _colours(idents, language):
    return ', '.join(_colour(one, language) for one in idents)


def _position_name(position, language):
    if position == 'FIRST_WEAPON':
        return TEXT[language]['weapon']
    (name,), = _query('SELECT name FROM item_type_names WHERE item_type = ? AND language = ?',
                      (POSITION_TYPES[position], _game_language(language)))
    return game_text(name, language)


def _token_slot(language, position):
    return _position_name(position, language)


def _rune_name(rune, language):
    return game_text(rune.names[_game_language(language)], language)


def _token_rune_name(language, ident):
    return _rune_name(_structure().shards[int(ident)], language)


def _token_rune(language, ident, item_level, position):
    rune = _structure().shards[int(ident)]
    tier = wakfu_runes.allowed_tier(rune, int(item_level))
    return number(wakfu_runes.value(rune, tier, position in rune.doubles), language)


def _token_sockets(language):
    return number(max(item.shard_slots[1] for item in _structure().get_available_items_list()),
                  language)


def _any_rune():
    return next(iter(wakfu_runes.valued(_structure()).values()))


def _token_tier(language, item_level):
    return number(wakfu_runes.allowed_tier(_any_rune(), int(item_level)), language)


def _token_tiers(language):
    return number(len(_any_rune().costs), language)


def _token_shards(language, tier):
    return number(wakfu_runes.shards_at(_any_rune(), int(tier)), language)


def _token_shards_for(language, item_level):
    rune = _any_rune()
    return number(wakfu_runes.shards_at(rune, wakfu_runes.allowed_tier(rune, int(item_level))), language)


def _token_last_step(language):
    rune = _any_rune()
    top = len(rune.costs)
    whole = wakfu_runes.shards_at(rune, top)
    return percent(100 * (whole - wakfu_runes.shards_at(rune, top - 1)) / whole, language)


def _table_runes(language):
    text = TEXT[language]
    top = len(_any_rune().costs)
    order = list(POSITION_TYPES) + ['FIRST_WEAPON']
    rows = []
    for rune in sorted(_structure().shards.values(), key=lambda one: (one.colour, one.id)):
        doubled = list(dict.fromkeys(
            _position_name(one, language) for one in order if one in rune.doubles))
        if rune.stat is None:
            values = [text['not_counted']] * 2
        else:
            values = [number(wakfu_runes.value(rune, top, twice), language)
                      for twice in (False, True)]
        rows.append([_rune_name(rune, language), _colour(rune.colour, language), *values,
                     ', '.join(doubled)])
    return _table([text['effect'], text['colour'], text['top_value'].format(top=top),
                   text['doubled_value'], text['doubled_on']], rows, language)


def _table_tiers(language):
    text = TEXT[language]
    rune = _any_rune()
    return _table(
        [text['tier'], text['item_level'], text['step_cost'], text['total_cost']],
        [[str(tier), number(needed, language), number(cost, language),
          number(wakfu_runes.shards_at(rune, tier), language)]
         for tier, (needed, cost) in enumerate(zip(rune.requirements, rune.costs), 1)], language)


def _state_name(state, language):
    (name,), = _query('SELECT name FROM state_texts WHERE state = ? AND language = ?',
                      (state, _game_language(language)))
    return game_text(name, language)


def _token_state(language, state):
    return _state_name(int(state), language)


def _items_of(state):
    return [(level, kind, pattern) for one, level, kind, pattern
            in wakfu_sublimations.load().SUBLIMATIONS.values() if one == state]


def _pattern_of(state):
    return _items_of(state)[0][2]


def _token_pattern(language, state):
    return _colours(_pattern_of(int(state)), language)


def _states_of(kind):
    return sorted({one[0] for one in wakfu_sublimations.load().SUBLIMATIONS.values()
                   if one[2] == kind})


def _counted(state):
    entry = wakfu_sublimations.load().STATES[state]
    return bool(entry['lines'] or entry['shares'] or entry['conversions'])


def _token_sublimations(language, kind, counted=None):
    states = _states_of(kind)
    return number(sum(1 for one in states if _counted(one)) if counted else len(states),
                  language)


@functools.lru_cache(maxsize=None)
def trigger_share_states():
    """States holding a share of damage or heals applied when a hit triggers it, at any depth."""
    return frozenset(state for state, in _query(
        "WITH RECURSIVE tree(state, effect) AS ("
        " SELECT container, id FROM effects WHERE container_type = 'STATE'"
        " UNION SELECT tree.state, effect_groups.effect FROM effect_groups"
        " JOIN tree ON effect_groups.group_id = tree.effect)"
        " SELECT DISTINCT tree.state FROM tree JOIN effects ON effects.id = tree.effect"
        " WHERE effects.action = ?", (SHARE_ACTION,)))


def fixed_sublimations():
    """States of the three-socket sublimations whose readable part is plain stats, a gain among
    them, with no condition and on every turn."""
    states = wakfu_sublimations.load().STATES
    found = []
    for state in _states_of('normal'):
        entry = states[state]
        if (state not in trigger_share_states() and entry['lines']
                and not entry['shares'] and not entry['conversions']
                and not entry['conditions'] and not entry['uncounted']
                and not entry.get('first_turn')
                and any(wakfu_sublimations.value_at(base, per_level, entry['cap'] or 1) > 0
                        for _family, _key, base, per_level, _guards in entry['lines'])):
            found.append(state)
    return found


def _lines_at(state, level, language, labels):
    return ', '.join(
        _stat_line(key, wakfu_sublimations.value_at(base, per_level, level), language, labels)
        for _family, key, base, per_level, _guards
        in wakfu_sublimations.load().STATES[state]['lines'])


def _table_sublimations(language):
    text = TEXT[language]
    labels = _labels(language)
    rows = []
    for state in fixed_sublimations():
        entry = wakfu_sublimations.load().STATES[state]
        if any(line[1] not in labels for line in entry['lines']):
            continue
        cap = entry['cap']
        rows.append([
            _state_name(state, language), _colours(_pattern_of(state), language),
            _lines_at(state, 1, language, labels), str(cap) if cap else text['no_cap'],
            _lines_at(state, cap, language, labels) if cap else ''])
    rows.sort(key=lambda row: re.sub('<[^>]*>', '', row[0]))
    return _table([text['sublimation'], text['order'], text['first_level'], text['cap'],
                   text['at_cap']], rows, language)


def pattern_examples(state):
    """[(socket colours, whether the sublimation fits)] around its own order."""
    pattern = tuple(_pattern_of(state))
    other = next(one for one in wakfu_runes.RUNE_COLOURS if one not in pattern)
    shuffled = (pattern[1], pattern[0]) + pattern[2:]
    sockets = (pattern + (other,), (other,) + pattern, shuffled + (other,),
               (wakfu_runes.WHITE,) + pattern[1:] + (other,),
               pattern[:1] + (other,) + pattern[1:])
    return [(one, wakfu_sublimations.pattern_fits(pattern, one)) for one in sockets]


def _table_pattern(language, state):
    text = TEXT[language]
    return _table([text['sockets'], text['fits']],
                  [[_colours(colours, language), text['yes'] if fits else text['no']]
                   for colours, fits in pattern_examples(int(state))], language)


def _table_stack(language, state):
    text, state = TEXT[language], int(state)
    labels = _labels(language)
    levels = sorted({level for level, _kind, _pattern in _items_of(state)})
    top, low = levels[-1], levels[0]
    rows = []
    for worn in ((low,), (top,), (top, low), (top, top), (top, top, top)):
        counted = wakfu_sublimations.counted_level(
            worn, wakfu_sublimations.load().STATES[state]['cap'])
        rows.append([' + '.join(str(one) for one in worn), str(counted),
                     _lines_at(state, counted, language, labels)])
    return _table([text['worn'], text['counted'], text['gives']], rows, language)


def _table_points(language):
    structure = _structure()
    categories = sorted(structure.aptitude_categories)
    rows = []
    for level in (*POINT_LEVELS, top_level()):
        budgets = wakfu_aptitudes.budgets(structure, level)
        rows.append([number(level, language)] + [str(budgets[one]) for one in categories])
    return _table([TEXT[language]['level']]
                  + [_token_category(language, one) for one in categories], rows, language)


def _token_major_levels(language):
    levels = _structure().aptitude_categories[MAJOR]
    return '%s %s %s' % (', '.join(map(str, levels[:-1])), TEXT[language]['and'], levels[-1])


def _token_budget(language, category, level=None):
    budgets = wakfu_aptitudes.budgets(_structure(), int(level) if level else top_level())
    return number(budgets[int(category)], language)


def unweighed_aptitudes():
    """Aptitudes the solver gives no worth to in any role."""
    return sorted(set(wakfu_solve.UNVALUED_APTITUDES) - set(wakfu_solve.PRICED_BY))


def _token_unweighed(language):
    return ', '.join(_token_ability(language, one) for one in unweighed_aptitudes())


def _table_aptitudes(language):
    text = TEXT[language]
    structure = _structure()
    labels = _labels(language)
    abilities = wakfu_aptitudes.table(structure, top_level(), False).abilities
    most = wakfu_aptitudes.caps(structure, top_level())
    rows = []
    for category in sorted(structure.aptitude_categories):
        rows.append(_token_category(language, category))
        for ident, (home, _cap, lines, _notes) in sorted(abilities.items()):
            if home != category:
                continue
            name = _ability_name(ident, language)

            def shown(points):
                if not lines:
                    return text['not_counted']
                if len(lines) == 1 and not name.startswith('%'):
                    return _signed(number(lines[0][1] * points, language))
                if len(lines) == 1 and lines[0][0] in _PERCENT_KEYS:
                    return _signed(percent(lines[0][1] * points, language))
                return ', '.join(_stat_line(key, each * points, language, labels)
                                 for key, each in lines)

            star = ' *' if ident in unweighed_aptitudes() else ''
            rows.append([game_text(name, language) + star, shown(1), str(most[ident]),
                         shown(most[ident])])
    return _table([text['aptitude'], text['per_point'], text['max_points'], text['at_max']],
                  rows, language)


def _line(ident):
    return wakfu_aptitudes.table(_structure(), top_level(), False).abilities[ident][2][0][1]


def _token_per_point(language, ident):
    return number(_line(int(ident)), language)


def _token_most(language, ident):
    return number(wakfu_aptitudes.caps(_structure(), top_level())[int(ident)], language)


def intelligence_rows():
    """[(% HP already there, gain of 10 points in % HP, in resistance)], effective life."""
    level = top_level()
    share = wakfu_defense.share_taken
    raised = EXAMPLE['resistance'] + 10 * _line(RESISTANCE)
    rows = []
    for owned in (0, 50, 100, 150):
        before = wakfu_defense.life(level, {'hp_percent': owned})
        after = wakfu_defense.life(level, {'hp_percent': owned + 10 * _line(HP_PERCENT)})
        rows.append((owned, 100 * (after / before - 1),
                     100 * (share(EXAMPLE['resistance']) / share(raised) - 1)))
    return rows


def _table_intelligence(language):
    text = TEXT[language]
    return _table([text['already'], text['ten_hp'], text['ten_resistance']],
                  [[percent(owned, language)] + [_signed(percent(gain, language, 1))
                                                 for gain in gains]
                   for owned, *gains in intelligence_rows()], language)


def mastery_spread():
    """(mastery with every point in the elemental one, with distance filled first)."""
    structure, level = _structure(), top_level()
    budget = wakfu_aptitudes.budgets(structure, level)[STRENGTH]
    filled = wakfu_aptitudes.caps(structure, level)[DISTANCE]
    return (budget * _line(MASTERY),
            filled * _line(DISTANCE) + (budget - filled) * _line(MASTERY))


def _token_spread(language, which):
    return number(mastery_spread()[which == 'distance'], language)


def _token_life(language, spent_in=None):
    """Health points of a bare character of the top level, one category spent on them."""
    budgets = wakfu_aptitudes.budgets(_structure(), top_level())
    totals = {}
    if spent_in == 'percent':
        totals = {'hp_percent': budgets[INTELLIGENCE] * _line(HP_PERCENT)}
    elif spent_in == 'flat':
        totals = {'hp': budgets[STRENGTH] * _line(FLAT_HP)}
    return number(wakfu_defense.life(top_level(), totals), language)


def fortune_rows():
    """[(aptitude, gain in percent of the average hit)] for 20 points in each."""
    mastery, critical = EXAMPLE['mastery'], EXAMPLE['critical_mastery']
    ferocity = EXAMPLE['ferocity']
    now = _average(mastery, critical, ferocity)
    return [(CRITICAL, 100 * (_average(
                mastery, critical, ferocity + 20 * _line(CRITICAL)) / now - 1)),
            (CRITICAL_MASTERY, 100 * (_average(
                mastery, critical + 20 * _line(CRITICAL_MASTERY), ferocity) / now - 1))]


def _token_example_chance(language):
    return percent(100 * wakfu_value.critical_chance(EXAMPLE['ferocity']), language)


def _table_fortune(language):
    text = TEXT[language]
    return _table([text['spent'], text['gain']],
                  [[_token_ability(language, ident), _signed(percent(gain, language, 1))]
                   for ident, gain in fortune_rows()], language)


def major_rows():
    """[(AP before, gain of one AP, gain of the damage inflicted)], percent of a turn."""
    role = wakfu_value.DamageDealer(('fire',), 'distance')
    turn = functools.partial(wakfu_value.turn_damage, role)
    rows = []
    for owned in (6, 8, 10, 12, 14):
        now = turn({'ap': owned})
        rows.append((owned, 100 * (turn({'ap': owned + _line(ACTION_POINT)}) / now - 1),
                     100 * (turn({'ap': owned,
                                  'final_dmg_in_percent': _line(INFLICTED)}) / now - 1)))
    return rows


def _table_major(language):
    text = TEXT[language]
    return _table(
        [text['ap_owned'], _token_ability(language, ACTION_POINT),
         _token_ability(language, INFLICTED)],
        [[str(owned)] + [_signed(percent(gain, language, 1)) for gain in gains]
         for owned, *gains in major_rows()], language)


TABLES = {
    'hit': _table_hit, 'critical': _table_critical, 'resistance': _table_resistance,
    'roles': _table_roles, 'runes': _table_runes, 'tiers': _table_tiers,
    'sublimations': _table_sublimations, 'pattern': _table_pattern, 'stack': _table_stack,
    'points': _table_points, 'aptitudes': _table_aptitudes,
    'intelligence': _table_intelligence, 'fortune': _table_fortune, 'major': _table_major,
}


def _token_table(language, name, *arguments):
    return TABLES[name](language, *arguments)


TOKENS = {
    'table': _token_table, 'rule': _token_rule, 'percent': _token_percent,
    'bonus': _token_bonus, 'points': _token_points, 'cap': _token_cap,
    'inverse': _token_inverse, 'complement': _token_complement, 'sockets': _token_sockets,
    'shards_for': _token_shards_for, 'last_step': _token_last_step,
    'example': _token_example, 'example_chance': _token_example_chance, 'top': _token_top,
    'rarity': _token_rarity, 'link': _token_link, 'charges': _token_charges,
    'refund': _token_refund, 'resistance_cap': _token_resistance_cap, 'slot': _token_slot,
    'rune_name': _token_rune_name, 'rune': _token_rune, 'tier': _token_tier,
    'tiers': _token_tiers, 'shards': _token_shards, 'state': _token_state,
    'pattern': _token_pattern, 'sublimations': _token_sublimations,
    'ability': _token_ability, 'category': _token_category, 'budget': _token_budget,
    'major_levels': _token_major_levels, 'unweighed': _token_unweighed,
    'per_point': _token_per_point, 'most': _token_most, 'spread': _token_spread,
    'life': _token_life,
    'pvp_dodge': lambda language: number(wakfu_presets.PVP_SHARES['dodge'], language, 2),
}


def _resolve(text, language):
    def keep(match):
        return match.group(1) if wakfu_sublimations.load() else ''

    def value(match):
        arguments = match.group(2).split(':')[1:]
        return TOKENS[match.group(1)](language, *arguments)

    return _TOKEN.sub(value, _IF_SUBLIMATIONS.sub(keep, text))


@functools.lru_cache(maxsize=64)
def _resolved(text, language, _stamp, _active_language):
    return _resolve(text, language)


def fill(text, language):
    """`text` with its tokens replaced, kept until the database file changes."""
    if '[[' not in text:
        return text
    return _resolved(text, language, data._stamp(), translation.get_language())
