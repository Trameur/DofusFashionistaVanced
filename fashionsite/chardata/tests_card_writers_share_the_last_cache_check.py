import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import TestCase

from chardata import build_card as cards


class CardCapTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(self.settings(BUILD_CARD_DIR=str(self.root), BUILD_CARD_MAX_BYTES=10))
        self.marker = self.root / '.cap-check'

    def store(self, number):
        token = 'ab0123456789'
        path = self.root / str(number) / (token + '-mini-fr.png')
        self.assertTrue(cards.store(str(path), b'fake', token))

    def test_the_first_write_after_the_interval_checks_even_in_a_new_worker(self):
        with patch.object(cards, '_card_files', wraps=cards._card_files) as scan:
            self.store(1)
            self.store(2)
            self.assertEqual(scan.call_count, 1)
            os.utime(self.marker, (1, 1))
            self.store(3)
            self.assertEqual(scan.call_count, 2)
        self.assertEqual(len(list(self.root.glob('*/*.png'))), 2)

    def test_an_overlapping_check_skips_the_scan_even_when_forced(self):
        def scan(root):
            with patch.object(cards, '_card_files') as nested:
                self.assertEqual(cards.enforce_cap(), 0)
                nested.assert_not_called()
            return []

        with patch.object(cards, '_card_files', side_effect=scan) as outer:
            self.store(1)
            outer.assert_called_once()

    def test_a_failed_check_can_retry_on_the_next_write(self):
        with patch.object(cards, '_card_files', side_effect=[OSError('busy'), []]) as scan:
            with self.assertLogs(cards.logger, level='WARNING'):
                self.store(1)
            self.store(2)
            self.assertEqual(scan.call_count, 2)
