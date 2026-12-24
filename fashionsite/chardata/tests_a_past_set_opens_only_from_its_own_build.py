# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The past sets of a build are opened, scored and restored through that build only, whoever asks."""
import pickle

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import tests as history_tests
from chardata.models import Char
from chardata.solution_history import record_solution_generation
from chardata.tests_a_restored_version_brings_back_its_points import SOLVED_POINTS
from fashionistapulp.modelresult import ModelResultMinimal


class APastSetBelongsToOneBuildTests(TestCase):

    _build_char_with_items = history_tests.SolutionGenerationHistoryTests._build_char_with_items
    _base_input = staticmethod(history_tests.SolutionGenerationHistoryTests._base_input)

    def setUp(self):
        self.owner, self.char, hats = self._build_char_with_items()
        self.past = record_solution_generation(
            self.char, ModelResultMinimal({'hat': hats[1].id}, self._base_input(), dict(SOLVED_POINTS)))
        self.reader = User.objects.create_user('setreader', 'setreader@example.test', 'pw')
        self.theirs = Char.objects.get(pk=self.char.pk)
        self.theirs.pk = None
        self.theirs.owner = self.reader
        self.theirs.minimal_solution = pickle.dumps(
            ModelResultMinimal({'hat': hats[0].id}, self._base_input(), {}))
        self.theirs.save()

    def addresses(self, char):
        return [('get', '/solutiongeneration/%d/%d/' % (char.pk, self.past.pk)),
                ('get', '/generationscore/%d/%d/' % (char.pk, self.past.pk)),
                ('post', '/restoregeneration/%d/%d/' % (char.pk, self.past.pk))]

    def test_another_build_of_another_account_does_not_open_it(self):
        self.client.force_login(self.reader)
        before = bytes(self.theirs.minimal_solution)
        for method, path in self.addresses(self.theirs):
            with self.subTest(path=path):
                self.assertEqual(404, getattr(self.client, method)(path).status_code)
        self.theirs.refresh_from_db()
        self.assertEqual(before, bytes(self.theirs.minimal_solution))

    def test_the_build_it_came_from_opens_and_restores_it(self):
        self.client.force_login(self.owner)
        self.assertEqual([200, 200, 302], [getattr(self.client, method)(path).status_code
                                           for method, path in self.addresses(self.char)])
        self.char.refresh_from_db()
        self.assertEqual(self.past.data_version, self.char.solved_version)
        self.assertEqual(self.past.created_time, self.char.stuff_time)
