# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build pasted in words: each line is read or shown with the reason it is not."""

import re
import unittest
from unittest import mock

from chardata import (wakfu_build_options, wakfu_deck, wakfu_encyclopedia_data, wakfu_outside_build,
                      wakfu_solution, wakfu_text_build, wakfu_text_names)
from chardata.models import Char, ImportAttempt
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.wakfu_solution_for_tests import ResultPageCase, pieces
from fashionistapulp import wakfu_runes, wakfu_sublimations
from fashionistapulp.structure import get_structure

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class EveryLineOfAPastedWakfuBuildIsReadOrExplained(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        self.worn = pieces()
        self.names = {language: {
            position: wakfu_encyclopedia_data.index(language).by_id[ident].name
            for position, ident in self.worn.items()} for language in LANGUAGES}

    def pasted(self, *lines, start='Iop 110 fire'):
        return '\n'.join((start, *lines))

    def outcome(self, text, **answers):
        return wakfu_outside_build.assemble(
            wakfu_text_build.read(text), wakfu_outside_build.Answers(**answers))

    def post(self, text, language='', **extra):
        return self.client.post('%s/wakfu/import/text/' % language, {'text': text, **extra},
                                HTTP_USER_AGENT=BROWSER)

    def fields(self, response):
        """The hidden fields of the form, whatever the order of their attributes."""
        found = {}
        for tag in re.findall('<input[^>]*>', response.content.decode()):
            held = dict(re.findall(r'(\w+)="?([^">\s]+)', tag))
            if held.get('name') in ('seen', 'answered'):
                found[held['name']] = held['value']
        return found

    def chosen(self):
        """The answers that name the very items of the fixture."""
        return {number: self.worn[position] for number, position in enumerate(self.worn)}

    def test_the_items_are_found_by_name_in_the_five_languages(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                draft = wakfu_text_build.read('\n'.join(self.names[language].values()))
                self.assertEqual([], draft.left)
                self.assertEqual(len(self.worn), len(draft.pieces))
                for piece, ident in zip(draft.pieces, self.worn.values()):
                    self.assertIn(ident, piece.idents)

    def test_accents_and_capitals_do_not_matter(self):
        name = self.names['fr']['NECK']
        self.assertEqual(wakfu_text_build.read(name).pieces[0].idents,
                         wakfu_text_build.read(name.upper()).pieces[0].idents)

    def test_a_line_that_names_nothing_is_shown_with_its_reason(self):
        found = self.outcome(self.pasted(self.names['en']['HEAD'], 'Zorglub Quietus'))
        self.assertEqual(['Zorglub Quietus'], [what for what, _why in found.left])
        self.assertTrue(all(why for _what, why in found.left))

    def test_every_word_is_read_or_left_with_a_reason(self):
        lexicon = wakfu_text_names.lexicon()
        for line in ('Zorglub 999', 'blip', 'hello there', '%s zorglub' % self.names['en']['HEAD'],
                     '12345', '%s x9 blop' % self.names['en']['NECK']):
            with self.subTest(line=line):
                draft = wakfu_text_build.read(line)
                left = ' '.join(what for what, _why in draft.left)
                for word, _start, _end in wakfu_text_names.words(line):
                    if (word,) in lexicon.names or word in ' '.join(
                            piece.source.lower() for piece in draft.pieces):
                        continue
                    self.assertIn(word, left.lower())

    def test_a_misspelt_name_is_suggested_and_not_taken(self):
        name = max(self.names['en'].values(), key=len)
        broken = name[:-2] + name[-1]
        draft = wakfu_text_build.read(broken)
        self.assertEqual([], draft.pieces)
        self.assertIn(name, ' '.join(why for _what, why in draft.left))

    def test_a_line_no_item_is_read_from_is_shown_whole(self):
        for line in ('Cape zorglub', 'Bottes : quietus zorglub', 'niveau zorglub', 'Zorglub 999'):
            with self.subTest(line=line):
                self.assertEqual([line], [what for what, _why in wakfu_text_build.read(line).left])

    def test_the_type_a_line_names_decides_the_name_suggested(self):
        book = wakfu_text_names.lexicon()
        kind_of = {}
        for kind, keys in book.by_type.items():
            for key in keys:
                kind_of.setdefault(key, set()).add(kind)
        for word, telling in (('cape', 'bouftou'), ('bottes', 'bouftou'), ('amulette', 'bouftou')):
            with self.subTest(word=word):
                near = wakfu_text_names.close_name(book, '%s du %s' % (word, telling))
                key = ' '.join(wakfu_text_names.key_of(near))
                self.assertTrue(book.types[word] & kind_of[key])
                self.assertIn(telling, key)

    def test_every_spell_a_text_can_name_is_one_the_page_can_show(self):
        known = wakfu_outside_build.wakfu_spells_data.index('en').spells
        named = {ident for kinds in wakfu_text_names.lexicon().names.values()
                 for ident in kinds.get(wakfu_text_names.SPELL, ())}
        self.assertTrue(named)
        self.assertEqual(set(), named - set(known))

    def test_a_text_past_what_a_build_holds_stops_and_says_so_once(self):
        name = min(self.names['en'].values(), key=len)
        for text in ('\n'.join([', '.join([name] * 12)] * 60),
                     '\n'.join(['fire iop ' * 60] * 60), '\n'.join(['1-2-3-4-5-6-7 ' * 40] * 60)):
            with self.subTest(text=text[:20]):
                draft = wakfu_text_build.read(text)
                self.assertLessEqual(len(draft.pieces), wakfu_text_build.MAX_PIECES)
                self.assertLessEqual(len(draft.spells), wakfu_text_build.MAX_WORDS)
                self.assertEqual(1, sum('all that follows is not read' in why
                                        for _what, why in draft.left))

    def test_an_item_repeated_is_drawn_once(self):
        name = self.names['en']['HEAD']
        drawn = []
        real = wakfu_outside_build.wakfu_items.cards
        with mock.patch.object(wakfu_outside_build.wakfu_items, 'cards',
                               lambda idents: drawn.extend(idents) or real(idents)):
            self.outcome(self.pasted(*[name] * 40))
        self.assertEqual(sorted(set(drawn)), sorted(drawn))

    def test_a_name_several_items_share_is_asked(self):
        index = wakfu_encyclopedia_data.index('en')
        shared = {}
        for item in self.structure.get_available_items_list():
            if item.id in index.by_id and item.level <= 110 and item.type == \
                    self.structure.get_item_by_id(self.worn['HEAD']).type:
                shared.setdefault(index.by_id[item.id].name, []).append(item.id)
        name, idents = next(one for one in sorted(shared.items()) if len(one[1]) > 1)
        found = self.outcome(self.pasted(name))
        self.assertEqual(1, len(found.picks))
        self.assertLessEqual(set(idents), {one['id'] for one in found.picks[0].options})
        for ident in idents:
            worn = self.outcome(self.pasted(name), picks={0: ident}).reading.solution
            self.assertEqual({'HEAD': ident}, worn.item_per_slot)

    def test_a_second_item_for_a_full_slot_is_left_out_with_the_one_that_holds_it(self):
        head = self.names['en']['HEAD']
        found = self.outcome(self.pasted(head, head), picks={0: self.worn['HEAD'],
                                                             1: self.worn['HEAD']})
        self.assertEqual([head], [what for what, _why in found.left])
        self.assertIn(head, found.left[0][1])

    def test_an_item_above_the_level_is_left_out(self):
        found = self.outcome(self.pasted(self.names['en']['HEAD'], start='Iop level 2 fire'))
        self.assertEqual([self.names['en']['HEAD']], [what for what, _why in found.left])

    def test_a_build_without_a_level_leaves_none_of_the_items_of_a_name_above_it(self):
        found = self.outcome(self.pasted(self.names['en']['HEAD'], start='Iop fire'))
        options = [one['level'] for pick in found.picks for one in pick.options]
        self.assertEqual(max(options + [found.rows[0].card['level']]), found.level)
        self.assertEqual([], found.left)

    def test_the_runes_go_on_the_item_before_them(self):
        position, item = next(
            (position, self.structure.get_item_by_id(ident))
            for position, ident in self.worn.items()
            if wakfu_runes.sockets_of(self.structure.get_item_by_id(ident)) > 1)
        rune = min(self.structure.shards.values(), key=lambda one: one.id)
        found = self.outcome(self.pasted('%s, 2x %s 2' % (
            self.names['en'][position], rune.names['en'])), picks={0: item.id})
        self.assertEqual([], found.left)
        self.assertEqual(2, sum(row[0] == rune.id and row[2] == 2
                                for row in found.reading.solution.runes[position]))

    def test_a_count_and_a_colour_around_a_rune_are_read_with_it(self):
        lock = next(ident for ident, rune in self.structure.shards.items()
                    if rune.names['en'] == 'Lock')
        for written, runes in (
                ('4 Lock 3', [(None, lock, 3)] * 4), ('4 runes Lock 3', [(None, lock, 3)] * 4),
                ('3 rouges Tacle 3', [(1, lock, 3)] * 3), ('Tacle vert x3', [(2, lock, None)] * 3),
                ('4 x Lock, level 3 (Red)', [(1, lock, 3)] * 4),
                ('2 blue Lock 3, 2 white Lock 2', [(3, lock, 3)] * 2 + [(4, lock, 2)] * 2)):
            with self.subTest(written=written):
                draft = wakfu_text_build.read('%s (%s)' % (self.names['en']['NECK'], written))
                self.assertEqual(([], runes), (draft.left, draft.pieces[0].runes))

    def test_an_empty_socket_is_shown_and_leaves_the_runes_before_it_alone(self):
        draft = wakfu_text_build.read(self.names['en']['NECK'] + ' (3 red Lock 3, 1 blue)')
        self.assertEqual([(1, 3)] * 3, [(colour, tier) for colour, _rune, tier
                                        in draft.pieces[0].runes])
        self.assertEqual(['1 blue'], [text for text, _reason in draft.left])

    def test_a_rune_without_an_item_is_left_out(self):
        rune = min(self.structure.shards.values(), key=lambda one: one.id)
        found = self.outcome(self.pasted(rune.names['fr']))
        self.assertEqual([rune.names['fr']], [what for what, _why in found.left])

    def test_no_element_is_chosen_for_the_player(self):
        found = self.outcome(self.pasted(self.names['en']['HEAD'], start='Iop 110'))
        self.assertEqual([wakfu_build_options.ELEMENTS], found.missing)
        self.assertEqual(200, self.post(self.pasted(self.names['en']['HEAD'],
                                                    start='Iop 110')).status_code)

    def test_links_of_other_builders_are_answered_and_never_fetched(self):
        for link, word in (('https://www.zenithwakfu.com/builder/abcde', 'Zenith'),
                           ('https://wakfuli.com/build/abcde', 'Wakfuli')):
            with self.subTest(link=link):
                response = self.post(link)
                self.assertEqual(400, response.status_code)
                self.assertContains(response, 'We do not read links from %s' % word,
                                    status_code=400)

    def test_a_deck_code_gives_the_class_and_the_spells(self):
        deck = wakfu_deck.Deck((), ())
        idx = wakfu_outside_build.wakfu_spells_data.index('en')
        unlocks = wakfu_outside_build.wakfu_spells_data.active_unlocks(idx, 8)
        own = [ident for ident, level in unlocks.items()
               if level <= 110 and idx.spells[ident].breed == 8]
        passives = [one for one in wakfu_sublimations.passives_of(8, 110)
                    if idx.spells[one].breed == 8]
        deck = wakfu_deck.playable(wakfu_deck.Deck(tuple(own), tuple(passives)), 8, 110, unlocks)
        code = '-'.join(map(str, (*deck.actives, *(0,) * (12 - len(deck.actives)),
                                  *deck.passives, *(0,) * (6 - len(deck.passives)))))
        found = self.outcome(code, level=110, elements=('fire',))
        self.assertEqual((8, deck), (found.class_id, found.reading.deck))
        self.assertEqual([], found.left)

    def test_a_build_that_lacks_an_answer_still_shows_all_that_was_read(self):
        idx = wakfu_outside_build.wakfu_spells_data.index('en')
        spells = [next(one for one, spell in sorted(idx.spells.items())
                       if spell.breed == 8 and bool(spell.passive) is passive)
                  for passive in (False, True)]
        code = '-'.join(map(str, (spells[0], *(0,) * 11, spells[1], *(0,) * 5)))
        found = self.outcome(code)
        self.assertTrue(found.missing)
        self.assertEqual(([idx.spells[spells[0]].name], [idx.spells[spells[1]].name]),
                         (found.actives, found.passives))

    def test_the_preview_creates_nothing_and_the_confirm_makes_the_build(self):
        text = self.pasted(*self.names['en'].values(), 'Zorglub Quietus')
        picks = {'pick_%d' % number: ident for number, ident in self.chosen().items()}
        answers = dict(picks, answered='1', level='110', role='damage', reach='melee',
                       target='single', element='fire', **{'class': '8'})
        before = Char.objects.count()
        preview = self.post(text, **answers)
        self.assertContains(preview, 'Zorglub Quietus')
        self.assertEqual(before, Char.objects.count())
        made = self.post(text, confirm='1', **{**answers, **self.fields(preview)})
        self.assertEqual(302, made.status_code)
        char = Char.objects.latest('pk')
        self.assertEqual((before + 1, 110, 'wakfu'),
                         (Char.objects.count(), char.level, char.game_version))
        solution = wakfu_solution.read(char)
        self.assertEqual((self.worn, wakfu_solution.IMPORTED),
                         (solution.item_per_slot, solution.origin))
        self.assertEqual('imported', ImportAttempt.objects.latest('pk').outcome)

    def test_a_change_that_leaves_other_lines_out_is_shown_before_the_build_is_made(self):
        text = self.pasted(*self.names['en'].values())
        answers = {'answered': '1', 'level': '110', 'role': 'damage', 'reach': 'melee',
                   'target': 'single', 'element': 'fire', 'class': '8'}
        seen = self.fields(self.post(text, **answers))
        self.assertEqual({'seen', 'answered'}, set(seen))
        before = Char.objects.count()
        response = self.post(text, confirm='1', **{**answers, **seen, 'level': '2'})
        self.assertEqual((200, before), (response.status_code, Char.objects.count()))
        self.assertContains(response, 'the lines left out are not the same')

    def test_nothing_the_player_wrote_is_kept_with_the_attempt(self):
        self.post('Zorglub Quietus')
        self.post(self.pasted(self.names['en']['HEAD'], 'Zorglub Quietus'))
        self.assertEqual(['nothing_read', ''],
                         [one.reason for one in ImportAttempt.objects.order_by('pk')])
        for row in ImportAttempt.objects.all():
            self.assertNotIn('Zorglub', str([
                getattr(row, one.attname) for one in ImportAttempt._meta.concrete_fields]))

    def test_no_text_reaches_the_page_as_an_error_of_ours(self):
        for text in ('-', '0', '1' * 5000, '0-0-0-0-0-0-0', '7:1-1-1-1-1-1-1-1-1', '[]', '()',
                     '1:999-16:0-500:2', 'x4', '4x', 'rune', 'niveau', 'mythical', '\x00',
                     'Iop\n' * 400, 'a' * 4000, '²³¹', 'www.', '٣٤ Iop ٣', '{"characters": [3]}',
                     '{"characters": [{"buildCode": "x"}]}', '{"characters": 5}',
                     '9' * 30 + '-1' * 9, 'Iop 0 fire', 'Iop fire water earth air 245'):
            with self.subTest(text=text[:30]):
                self.assertIn(self.post(text).status_code, (200, 400, 429))
