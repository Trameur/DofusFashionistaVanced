# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The sets, runes, sublimations and items the Wakfu pages show equal Ankama's raw records."""
import collections
import io
import json
import math
import os
import random
import re
import sys

from django.test import SimpleTestCase

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_encyclopedia_data as data

SCRAPER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'itemscraper')
if SCRAPER not in sys.path:
    sys.path.insert(0, SCRAPER)

from wakfu_mirror import current_build_dir  # noqa: E402

SEED = 20261221
RUNE_TYPE, SUBLIMATION_TYPE, STATE_ACTION = 811, 812, 304
SPREAD_MASTERY = 1068
LANGUAGES = ('fr', 'en', 'es', 'pt')
# Raw action to its label, and to the action that takes the same thing away
SUMMED = {20: ('HP', 21), 173: ('Lock', 174), 175: ('Dodge', 176), 31: ('AP', 56),
          41: ('MP', 57), 1052: ('Melee Mastery', 1059), 1053: ('Distance Mastery', 1060),
          149: ('Critical Mastery', 1056)}
_raw = {}


def raw(name):
    if name not in _raw:
        with io.open(os.path.join(str(current_build_dir()), name), encoding='utf-8') as source:
            _raw[name] = json.load(source)
    return _raw[name]


def raw_items():
    if 'by id' not in _raw:
        _raw['by id'] = {one['definition']['item']['id']: one for one in raw('items.json')}
    return _raw['by id']


def equip_effects(ident):
    return [one['effect']['definition']
            for one in raw_items()[ident]['definition']['equipEffects']]


def number(params, level):
    return math.floor(params[0] + params[1] * level + 1e-6)


def plain_line(effect, level):
    """What a raw effect reads as in English, for the texts made of one number and a label."""
    template = next((one.get('description', {}).get('en') for one in raw('actions.json')
                     if one['definition']['id'] == effect['actionId']), None)
    if effect['actionId'] == SPREAD_MASTERY:
        count = int(effect['params'][2])
        return '%d Mastery with %d element%s' % (
            number(effect['params'], level), count, 's' if count > 1 else '')
    if not template:
        return None
    text = re.sub(r'\[#charac \w+\] ', '', template)
    if re.fullmatch(r'-?\[#1\]%? [A-Za-z ]+', text) is None:
        return None
    return text.replace('[#1]', '{:,}'.format(number(effect['params'], level)))


class WakfuPagesEqualTheRawRecordsTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = current_build_dir()
        cls.missing = not os.path.exists(data.database_path()) or folder is None or \
            not os.path.exists(os.path.join(str(folder), 'items.json'))

    @classmethod
    def tearDownClass(cls):
        _raw.clear()
        super().tearDownClass()

    def setUp(self):
        if self.missing:
            self.skipTest('no Wakfu database or no mirrored build')

    def sample_of_forty_items(self):
        """One item of each type, then others drawn among all the live ones."""
        idx = data.index('en')
        by_type = collections.defaultdict(list)
        for one in idx.items:
            if one.id in raw_items():
                by_type[one.type].append(one.id)
        draw = random.Random(SEED)
        found = [draw.choice(sorted(by_type[one])) for one in sorted(by_type)]
        others = sorted({one for held in by_type.values() for one in held} - set(found))
        return found + draw.sample(others, 40 - len(found)), len(by_type)

    def test_the_lines_of_forty_items_of_every_type_equal_the_raw_effects(self):
        sample, types = self.sample_of_forty_items()
        self.assertEqual(40, len(set(sample)))
        self.assertEqual(len(data.index('en').types), types)
        compared = 0
        for ident in sample:
            detail = data.item_detail(ident, 'en')
            record = raw_items()[ident]
            with self.subTest(item=ident):
                self.assertEqual(record['title']['en'].strip(), detail.item.name)
                self.assertEqual(record['definition']['item']['level'], detail.item.level)
                self.assertEqual(record['definition']['item']['baseParameters']['rarity'],
                                 detail.item.rarity)
                level, held = level_and_effects_held(ident, detail.item.level)
                expected = [plain_line(one, level) for one in equip_effects(ident)
                            if one['id'] in held]
                known = collections.Counter(one for one in expected
                                            if one and not one.startswith('0 '))
                shown = collections.Counter(line.text for line in detail.lines)
                self.assertEqual(collections.Counter(), known - shown)
                others = list((shown - known).elements())
                self.assertLessEqual(len(others), expected.count(None), others)
                compared += sum(known.values())
        self.assertGreater(compared, 200)

    def test_every_rune_has_the_colour_costs_levels_and_values_of_its_record(self):
        runes = {one.id: one for one in catalogue_data.catalogue('en').runes}
        records = {ident: one for ident, one in raw_items().items()
                   if one['definition']['item']['baseParameters']['itemTypeId'] == RUNE_TYPE}
        self.assertEqual(set(), set(runes) - set(records))
        for ident, one in runes.items():
            held = records[ident]['definition']['item']['shardsParameters']
            with self.subTest(rune=ident):
                self.assertEqual(records[ident]['title']['en'].strip(), one.name)
                self.assertEqual(held['color'], one.colour)
                self.assertEqual(held['shardLevelingCurve'], [step.cost for step in one.steps])
                self.assertEqual(held['shardLevelRequirement'],
                                 [step.item_level for step in one.steps])
                for step in one.steps:
                    self.assertEqual(1, len(step.lines), step)
                    if 'previously' in step.lines[0].text:
                        continue
                    value = int(re.match(r'\d+', step.lines[0].text).group())
                    self.assertIn(value, [number(effect['params'], step.level)
                                          for effect in equip_effects(ident)])
                    self.assertEqual(2 * value, int(re.match(
                        r'\d+', step.doubled_lines[0].text).group()))

    def test_every_sublimation_has_the_scrolls_colours_and_kind_of_its_records(self):
        shown = {scroll.item: (one, scroll) for one in catalogue_data.catalogue(
            'en').sublimations for scroll in one.scrolls}
        absent = 0
        for ident, record in raw_items().items():
            item = record['definition']['item']
            if item['baseParameters']['itemTypeId'] != SUBLIMATION_TYPE:
                continue
            if ident not in shown:
                absent += 1
                continue
            one, scroll = shown[ident]
            held = item['sublimationParameters']
            given = [effect['params'] for effect in equip_effects(ident)
                     if effect['actionId'] == STATE_ACTION]
            with self.subTest(scroll=ident):
                self.assertEqual([one.id, scroll.level], [int(given[0][0]), int(given[0][2])])
                self.assertEqual(tuple(held['slotColorPattern']), one.colours)
                self.assertEqual('epic' if held['isEpic'] else
                                 'relic' if held['isRelic'] else 'normal', one.kind)
                self.assertEqual(record['title']['en'].strip(), scroll.name.strip())
                self.assertEqual(item['baseParameters']['rarity'], scroll.rarity)
        print('scrolls shown %d, absent from the client %d' % (len(shown), absent))
        self.assertGreater(len(shown), 400)

    def test_every_set_the_open_data_names_carries_that_name_and_holds_its_pieces(self):
        official = raw('sets.json')
        by_set = collections.defaultdict(set)
        live = data.index('en').by_id
        for ident, record in raw_items().items():
            held = record['definition']['item']['baseParameters']['itemSetId']
            if held and ident in live:
                by_set[held].add(ident)
        for language in LANGUAGES:
            sets = data.index(language).sets_by_id
            for ident, names in official.items():
                if int(ident) in sets:
                    self.assertEqual(names[language].strip(), sets[int(ident)].name.strip(),
                                     ident)
        for ident, pieces in sorted(by_set.items()):
            shown = {one.id for one in data.set_detail(ident, 'en').pieces}
            self.assertEqual(set(), pieces - shown, ident)

    def test_the_total_of_a_sample_of_sets_is_the_sum_of_the_raw_effects(self):
        idx = data.index('en')
        with_name = [one.id for one in idx.sets if one.size >= 4]
        for ident in random.Random(SEED).sample(sorted(with_name), 12):
            pieces = data.set_detail(ident, 'en').pieces
            total = catalogue_data.set_total(pieces, 'en')
            conn = data.connect()
            worn = catalogue_data._worn_together(conn, pieces)
            conn.close()
            self.assertEqual(len(worn), total.counted)
            self.assertEqual(len(pieces), total.counted + total.left_out)
            lines = [line.text for line in total.lines]
            for action, (label, taken) in SUMMED.items():
                value = sum((1 if effect['actionId'] == action else -1)
                            * number(effect['params'], one.level)
                            for one in worn for effect in equip_effects(one.id)
                            if effect['actionId'] in (action, taken))
                with self.subTest(set=ident, label=label):
                    wanted = ['{:,} {}'.format(value, label)] if value else []
                    self.assertEqual(wanted, [one for one in lines if re.fullmatch(
                        r'-?[\d,]+ ' + label, one)])


def level_and_effects_held(ident, level):
    """The level an item is shown at and its effects within the levels the client bounds,
    which the open data does not carry."""
    conn = data.connect()
    try:
        shown = data.display_level(conn, ident, level)
        return shown, {row[0] for row in conn.execute(
            'SELECT id FROM effects WHERE container = ? AND COALESCE(min_level, 0) <= ?'
            ' AND COALESCE(max_level, 32767) >= ?', (ident, shown, shown))}
    finally:
        conn.close()
