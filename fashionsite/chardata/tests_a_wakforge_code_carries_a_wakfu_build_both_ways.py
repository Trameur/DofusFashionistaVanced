# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build goes out as a WakForge code or a deck code and comes back the same."""

import json
import random
import unittest
from unittest import mock

from chardata import (fashionista_build, wakfu_build_options, wakfu_deck, wakfu_outside_build,
                      wakfu_solution, wakfu_text_build)
from chardata import wakfu_forge_code as forge
from chardata.models import ImportAttempt
from chardata.solution import set_minimal_solution
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, pieces
from fashionistapulp import wakfu_runes, wakfu_sublimations
from fashionistapulp.structure import get_structure

INVENTED = forge.Sheet(8, 110, {1: 5, 10: 7}, {
    'HEAD': forge.Slot(4321, ('fire', 'air'), ((1, 27097, 3), (4, 27100, 2)), 27152),
    'BELT': forge.Slot(4322)}, (11, 12, 13), (21,), 31, 32)


class AWakforgeCodeCarriesAWakfuBuildBothWays(ResultPageCase):

    def test_a_code_reads_back_what_was_written(self):
        self.assertEqual(INVENTED, forge.read(forge.write(INVENTED)))

    def test_a_code_is_found_inside_a_sentence(self):
        code = forge.write(INVENTED)
        self.assertEqual(code, forge.find('my build: %s, enjoy' % code))

    def test_a_code_cut_or_changed_never_raises_anything_else(self):
        code, chance = forge.write(INVENTED), random.Random(7)
        for _ in range(400):
            broken = list(code)
            for _change in range(chance.randint(1, 4)):
                broken[chance.randrange(len(broken))] = chance.choice(forge.ALPHABET)
            text = ''.join(broken[:chance.randint(1, len(broken))])
            try:
                self.assertIsInstance(forge.read(text), forge.Sheet)
            except forge.CodeError:
                pass

    def test_a_code_that_unpacks_to_more_than_a_build_is_refused(self):
        import zlib
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        bomb = packer.compress(b'\x91' * 10 ** 6) + packer.flush()
        with self.assertRaises(forge.CodeError):
            forge.read(forge._to_code(bomb))
        deep = zlib.compressobj(9, zlib.DEFLATED, -15)
        with self.assertRaises(forge.CodeError):
            forge.read(forge._to_code(deep.compress(b'\x91' * 9000) + deep.flush()))

    def test_a_class_wakforge_does_not_have_is_refused(self):
        with self.assertRaises(ValueError):
            forge.write(INVENTED._replace(breed=20))

    def test_a_code_that_does_not_read_back_is_said(self):
        code = forge.write(INVENTED)
        response = self.client.post('/wakfu/import/text/', {'text': code[:30]},
                                    HTTP_USER_AGENT=BROWSER)
        self.assertContains(response, 'does not read back', status_code=400)
        self.assertEqual('forge_code', ImportAttempt.objects.get().reason)

    def test_the_file_wakforge_downloads_asks_which_build(self):
        other = INVENTED._replace(breed=9)
        text = json.dumps({'characters': [
            {'id': 1, 'name': 'Zorglub', 'buildCode': forge.write(INVENTED)},
            {'id': 2, 'name': 'Quietus', 'buildCode': forge.write(other)}]})
        first, second = (wakfu_text_build.read(text, number) for number in (0, 1))
        self.assertEqual((8, 9), (first.class_id, second.class_id))
        self.assertEqual(('Zorglub', 'Quietus'), first.builds)
        self.assertEqual('Quietus', second.name)

    def test_a_name_no_page_can_write_is_shown_with_a_mark(self):
        text = json.dumps({'characters': [
            {'name': 'Zorglub \ud800', 'buildCode': forge.write(INVENTED)},
            {'name': '\udfff Quietus', 'buildCode': forge.write(INVENTED)}]})
        draft = wakfu_text_build.read(text)
        self.assertEqual(('Zorglub ?', ('Zorglub ?', '? Quietus')), (draft.name, draft.builds))
        response = self.client.post('/wakfu/import/text/', {'text': text}, HTTP_USER_AGENT=BROWSER)
        self.assertContains(response, 'Zorglub ?')

    def test_a_text_no_page_can_write_is_read_with_a_mark(self):
        body = ('--edge\r\nContent-Disposition: form-data; name="text"\r\n\r\n'
                'Zorglub \\ud800\r\n--edge--\r\n')
        response = self.client.generic(
            'POST', '/wakfu/import/text/', body,
            'multipart/form-data; boundary=edge; charset=raw_unicode_escape',
            HTTP_USER_AGENT=BROWSER)
        self.assertContains(response, 'Zorglub ?', status_code=400)

    def test_the_import_says_it_is_not_available_without_the_generated_block(self):
        code = forge.write(INVENTED)
        file = json.dumps({'format': 'fashionista-build', 'game': 'wakfu'})
        for text in (code, 'Iop 245', file):
            with self.subTest(text=text[:9]), mock.patch.object(
                    wakfu_sublimations, 'load', lambda: None):
                response = self.client.post('/wakfu/import/text/', {'text': text},
                                            HTTP_USER_AGENT=BROWSER)
                self.assertContains(response, 'The Wakfu import is not available right now',
                                    status_code=503)
        with mock.patch.object(wakfu_sublimations, 'load', lambda: None):
            self.assertContains(self.client.get('/wakfu/import/text/'),
                                'is not available right now', status_code=503)
            sent = fashionista_build.encode_link_data({'game': 'wakfu', 'name': 'Zorglub'})
            self.assertContains(self.client.get('/import/build/', {'data': sent}, follow=True),
                                'is not available right now', status_code=503)
        self.assertEqual(0, ImportAttempt.objects.count())


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class AWakfuBuildOfOursGoesOutAsACode(ResultPageCase):

    def setUp(self):
        super().setUp()
        structure = get_structure('wakfu')
        worn = pieces()
        rune = min((one for one in structure.shards.values() if one.stat is not None),
                   key=lambda one: one.id)
        slots = {position: forge.Slot(ident, ('fire', 'water', 'earth')[:max(
            [count for _stat, _value, count in
             structure.get_item_by_id(ident).element_spread or ()], default=0)],
            ((rune.colour, rune.id, 1),) if wakfu_runes.sockets_of(
                structure.get_item_by_id(ident)) else ())
            for position, ident in worn.items()}
        self.sheet = forge.Sheet(8, 110, {1: 5}, slots, (), (), None, None)
        self.code = forge.write(self.sheet)

    def bring_in(self, code):
        answers = {'text': code, 'answered': '1', 'class': '8', 'level': '110', 'role': 'damage',
                   'reach': 'melee', 'target': 'single', 'element': 'fire', 'confirm': '1',
                   'seen': self.seen(code)}
        response = self.client.post('/wakfu/import/text/', answers, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(302, response.status_code, response.content[:300])
        return int(response['Location'].rstrip('/').split('/')[-1])

    def seen(self, code):
        from chardata import wakfu_outside_form
        return wakfu_outside_form.seen(wakfu_outside_build.assemble(
            wakfu_text_build.read(code), wakfu_outside_build.Answers(
                8, 110, 'damage_melee_single', ('fire',))))

    def codes(self, pk, status=200):
        response = self.client.get('/wakfu/export/codes/%d/' % pk)
        self.assertEqual(status, response.status_code)
        return response.json() if status == 200 else None

    def test_a_code_brought_in_goes_out_the_same(self):
        out = self.codes(self.bring_in(self.code))
        self.assertEqual(self.sheet, forge.read(out['wakforge']['code']))

    def test_the_deck_goes_out_and_comes_back(self):
        spells = wakfu_outside_build.wakfu_spells_data
        unlocks = spells.active_unlocks(spells.index('en'), 8)
        deck = wakfu_deck.playable(wakfu_deck.Deck(
            tuple(sorted(unlocks)), tuple(wakfu_sublimations.passives_of(8, 110))),
            8, 110, unlocks)
        wakfu_deck.store(self.char, deck)
        code = self.codes(self.char.pk)['deck']['code']
        self.assertEqual(18, len(code.split('-')))
        found = wakfu_outside_build.assemble(
            wakfu_text_build.read(code),
            wakfu_outside_build.Answers(8, 110, None, ('fire',)))
        self.assertEqual((deck, []), (found.reading.deck, found.left))

    def test_a_deck_saved_without_passives_goes_out_without_any(self):
        spells = wakfu_outside_build.wakfu_spells_data
        active = min(spells.active_unlocks(spells.index('en'), 8))
        held = wakfu_solution.read(self.char)
        held.passives = tuple(wakfu_sublimations.passives_of(8, 110))[:2]
        set_minimal_solution(self.char, held)
        self.char.save()
        self.assertEqual(held.passives, forge.read(
            self.codes(self.char.pk)['wakforge']['code']).passives)
        wakfu_deck.store(self.char, wakfu_deck.Deck((active,), ()))
        out = self.codes(self.char.pk)
        sheet = forge.read(out['wakforge']['code'])
        self.assertEqual(((active,), ()), (sheet.actives, sheet.passives))
        self.assertEqual({'0'}, set(out['deck']['code'].split('-')[-6:]))

    def test_a_wakforge_file_without_a_character_says_so(self):
        response = self.client.post('/wakfu/import/text/', {'text': '{"characters":[]}'},
                                    HTTP_USER_AGENT=BROWSER)
        self.assertContains(response, 'This WakForge file holds no build.', status_code=400)

    def test_what_a_code_does_not_hold_is_said(self):
        out = self.codes(self.char.pk)
        self.assertTrue(out['wakforge']['notes'])
        self.assertEqual('', out['deck']['code'])
        self.assertTrue(out['deck']['notes'])

    def test_a_class_a_code_cannot_name_gets_a_reason_and_no_code(self):
        char = make_char(self.owner, class_id=20)
        out = self.codes(char.pk)
        self.assertEqual('', out['wakforge']['code'])
        self.assertTrue(out['wakforge']['notes'])

    def test_only_the_owner_gets_the_codes(self):
        self.client.logout()
        self.assertNotEqual(200, self.client.get(
            '/wakfu/export/codes/%d/' % self.char.pk).status_code)

    def test_the_choices_of_the_build_stay_ours(self):
        pk = self.bring_in(self.code)
        choices = wakfu_build_options.read(type(self.char).objects.get(pk=pk))
        self.assertEqual((8, ('fire',), (), {}), (
            choices.class_id, choices.elements, choices.locked, choices.minimums))
