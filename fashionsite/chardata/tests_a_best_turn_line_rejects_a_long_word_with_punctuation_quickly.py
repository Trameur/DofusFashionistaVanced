import time

from django.test import TestCase

from chardata.text_build_sheet import label_of


class ABestTurnLineTests(TestCase):

    def test_a_long_word_is_not_split_into_every_possible_triple(self):
        self.assertEqual(('best turn', '1,903 points of damage'),
                         label_of('Best turn: 1,903 points of damage'))
        self.assertIsNone(label_of('Best turn: 42 one two three four'))
        line = 'Best turn: 42 ' + 'a' * 1000 + '!'
        start = time.thread_time()
        self.assertIsNone(label_of(line))
        self.assertLess(time.thread_time() - start, 1)
