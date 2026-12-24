# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""An imported Wakfu item leaves the build only when the finished build cannot wear it."""

import json
import random
import re
import unittest

from chardata import wakfu_build_file, wakfu_build_options, wakfu_outside_build, wakfu_solution
from chardata import wakfu_forge_code as forge
from chardata.models import Char
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.wakfu_draft import Draft, Piece
from chardata.wakfu_solution_for_tests import IOP, ResultPageCase, pieces
from chardata.wakfu_spells_data import index as spell_index
from fashionistapulp import wakfu_runes, wakfu_sublimations
from fashionistapulp.structure import get_structure

LEVEL = 200
SLOTS = ('HEAD', 'NECK', 'BELT', 'BACK', 'SHOULDERS')
NOT_MET = 'one of its conditions is not met'


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class AnImportedWakfuItemIsJudgedOnTheFinishedBuild(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        self.others = pieces(LEVEL, SLOTS)
        self.lock = next(ident for ident, rune in self.structure.shards.items()
                         if rune.names['en'] == 'Lock')

    def asking(self, text, slot=None):
        """The first item of the level whose condition holds that text."""
        kinds = {kind for kind, place in self.structure.get_type_positions()
                 if slot in (None, place)}
        return min((item for item in self.structure.get_available_items_list()
                    if item.level == LEVEL and item.type in kinds
                    and text in (getattr(item, 'criteria', None) or '')),
                   key=lambda item: item.id)

    def draft(self, *first, runes=0, **told):
        """The items first, then the plain ones with that many Lock runes among them."""
        worn = [Piece((ident,)) for ident in first]
        for ident in self.others.values():
            here = min(runes, wakfu_runes.sockets_of(self.structure.get_item_by_id(ident)))
            worn.append(Piece((ident,), runes=[(None, self.lock, None)] * here))
            runes -= here
        return Draft(**{'class_id': IOP, 'level': LEVEL, 'elements': ('fire',),
                        'pieces': worn, **told})

    def made(self, draft):
        return wakfu_outside_build.assemble(draft)

    def worn(self, outcome):
        return outcome.reading.solution.item_per_slot

    def lock_build(self):
        """(item, outcome) of a build that has the Lock of its item from its runes alone."""
        item = self.asking('GetCharac("TACKLE") >= 500', 'CHEST')
        return item, next(outcome for runes in range(4, 20) for outcome in [
            self.made(self.draft(item.id, runes=runes))]
            if 'CHEST' in self.worn(outcome))

    def test_the_runes_of_the_build_count_in_the_condition(self):
        item, outcome = self.lock_build()
        self.assertEqual([], outcome.left)
        self.assertEqual({'CHEST': item.id, **self.others}, self.worn(outcome))
        self.assertTrue(500 <= outcome.reading.solution.sheet_totals['tackle'] <= 600)

    def test_too_few_and_too_many_runes_leave_the_item_out_with_its_conditions(self):
        item = self.asking('GetCharac("TACKLE") >= 500', 'CHEST')
        for runes in (0, 20):
            with self.subTest(runes=runes):
                outcome = self.made(self.draft(item.id, runes=runes))
                self.assertEqual(self.others, self.worn(outcome))
                (_name, reason), = outcome.left
                self.assertIn(NOT_MET, reason)
                self.assertIn('500', reason)
                self.assertIn('600', reason)

    def test_the_points_of_the_build_count_in_the_condition(self):
        item = self.asking('GetCharacMax("WP") >= 8', 'LEGS')
        point = next(ident for (ident, language), name
                     in self.structure.aptitude_ability_names.items()
                     if (name, language) == ('Wakfu Points', 'en'))
        self.assertNotIn('LEGS', self.worn(self.made(self.draft(item.id))))
        self.assertEqual(item.id, self.worn(self.made(self.draft(
            item.id, aptitudes={point: 1})))['LEGS'])

    def test_every_item_left_out_for_a_condition_breaks_it_in_the_build_made(self):
        """One item per kind of condition, in builds of random items, runes and points."""
        kinds = {}
        for item in self.structure.get_available_items_list():
            criteria = getattr(item, 'criteria', None)
            if criteria and 150 <= item.level <= LEVEL and item.type in {
                    kind for kind, _place in self.structure.get_type_positions()}:
                kinds.setdefault(re.sub(r'\d+|\s', '', criteria), item)
        self.assertGreater(len(kinds), 15)
        chosen = random.Random(4)
        shards, points = sorted(self.structure.shards), sorted(self.structure.aptitude_abilities)
        left = 0
        for kind, item in sorted(kinds.items()):
            with self.subTest(kind=kind, item=item.name):
                draft = self.draft(item.id, runes=chosen.choice((0, 8)), aptitudes={
                    chosen.choice(points): 1, chosen.choice(points): 20})
                draft.pieces[0].runes = [(None, chosen.choice(shards), None)] * 2
                assembler = wakfu_outside_build._Assembler(draft, wakfu_outside_build.Answers())
                choices = assembler.run().reading.choices
                self.assertEqual([], assembler.broken_finished(choices, (), ()))
                if not any(NOT_MET in reason for _name, reason in assembler.out.left):
                    continue
                left += 1
                places = [place for kind_, place in self.structure.get_type_positions()
                          if kind_ == item.type]
                for place in places:
                    assembler.worn[place] = item.id
                    self.assertTrue(assembler.broken_finished(choices, (), ()))
                    del assembler.worn[place]
        self.assertGreater(left, 5)

    def test_an_effect_of_the_fight_leaves_before_the_item_whose_condition_it_breaks(self):
        item, outcome = self.lock_build()
        spells = spell_index('en').spells
        passive = next(ident for ident in wakfu_sublimations.passives_of(IOP, LEVEL)
                       if spells[ident].name == 'Interception')
        for runes in (0, sum(map(len, outcome.reading.solution.runes.values()))):
            with self.subTest(runes=runes):
                made = self.made(self.draft(item.id, runes=runes,
                                            spells=[((passive,), 'Interception')]))
                self.assertEqual(bool(runes), 'CHEST' in self.worn(made))
                self.assertEqual(['Interception' if runes else item.name],
                                 [name for name, _reason in made.left])

    def test_an_item_turned_down_leaves_its_place_to_the_next_one(self):
        weapon = self.asking('GetCharacMax("WP") >= 8', 'FIRST_WEAPON')
        second = pieces(LEVEL, ('SECOND_WEAPON',))['SECOND_WEAPON']
        self.assertIn('TWO_HANDED', str(weapon.flags).upper())
        outcome = self.made(self.draft(weapon.id, second))
        self.assertEqual({'SECOND_WEAPON': second, **self.others}, self.worn(outcome))
        self.assertEqual(1, len(outcome.left))
        self.assertIn(NOT_MET, outcome.left[0][1])

    def test_an_item_above_the_level_does_not_hold_its_slot(self):
        above = pieces(LEVEL + 15, ('HEAD',))['HEAD']
        self.assertGreater(self.structure.get_item_by_id(above).level, LEVEL)
        outcome = self.made(self.draft(above))
        self.assertEqual(self.others, self.worn(outcome))
        (_name, reason), = outcome.left
        self.assertIn('above the level', reason)

    def test_the_item_comes_in_by_a_code_by_names_by_a_file_and_by_a_link(self):
        item, outcome = self.lock_build()
        runes = {place: [(row[1], row[0], row[2]) for row in sockets if row[0] is not None]
                 for place, sockets in outcome.reading.solution.runes.items()}
        slots = {place: forge.Slot(ident, (), tuple(runes.get(place, ())))
                 for place, ident in self.worn(outcome).items()}
        code = forge.write(forge.Sheet(IOP, LEVEL, {}, slots, (), (), None, None))
        words = ['Iop %d fire' % LEVEL]
        for place, ident in self.worn(outcome).items():
            words.append(self.name(ident) + ''.join(
                ' (%d Lock %d)' % (len(runes[place]), runes[place][0][2])
                for _one in runes.get(place, ())[:1]))
        built = self.brought(code)
        self.assertEqual(self.worn(outcome), wakfu_solution.read(built).item_per_slot)
        named = wakfu_solution.read(self.brought('\n'.join(words))).item_per_slot
        self.assertEqual({self.name(one) for one in self.worn(outcome).values()},
                         {self.name(one) for one in named.values()})
        self.client.force_login(self.owner)
        for text in (json.dumps(wakfu_build_file.export_build(built)),
                     'https://dofusfashionista.gg/wakfu/solution/%d/' % built.pk):
            with self.subTest(text=text[:12]):
                self.assertEqual(self.worn(outcome), wakfu_solution.read(
                    self.brought(text)).item_per_slot)

    def test_a_build_just_imported_does_not_say_its_choices_changed(self):
        built = self.brought('Iop %d fire\n%s' % (LEVEL, '\n'.join(
            self.structure.get_item_by_id(one).name for one in self.others.values())))
        page = self.text(self.path('solution', built))
        self.assertIn('This set was imported:', page)
        self.assertNotIn('Your choices changed', page)
        wakfu_build_options.store(built, wakfu_build_options.WakfuChoices(
            class_id=IOP, preset='damage_melee_single', elements=('water',)))
        self.assertIn('Your choices changed', self.text(self.path('solution', built)))

    def name(self, ident):
        return self.structure.get_item_by_id(ident).name

    def brought(self, text):
        """The build the page makes of a text once confirmed."""
        def post(**extra):
            return self.client.post('/wakfu/import/text/', {'text': text, **extra},
                                    HTTP_USER_AGENT=BROWSER)
        answers = {} if text.startswith(('{', 'https:')) else {
            'answered': '1', 'class': str(IOP), 'level': str(LEVEL), 'role': 'damage',
            'reach': 'melee', 'target': 'single', 'element': 'fire'}
        for tag in re.findall('<input[^>]*>', post(**answers).content.decode()):
            held = dict(re.findall(r'(\w+)="?([^">\s]+)', tag))
            if held.get('name') == 'seen':
                answers['seen'] = held['value']
        self.assertEqual(302, post(confirm='1', **answers).status_code)
        return Char.objects.latest('pk')
