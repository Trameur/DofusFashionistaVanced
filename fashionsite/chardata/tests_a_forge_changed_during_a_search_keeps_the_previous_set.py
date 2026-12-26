from django.test import TestCase
from django.utils import timezone

from chardata import long_search
from chardata.models import Char, LongSearch
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _StoppedModel, _outcome
from fashionistapulp.weapon_forge import write_choice


class AForgeChangedDuringASearchKeepsThePreviousSetTests(_FlowMixin, TestCase):
    version = 'dofus2'
    prefix = '/dofus2'

    def change_forge(self, char):
        forge = write_choice({'damage': ('fire', 'weak')})
        Char.objects.filter(pk=char.pk).update(weapon_forge=forge)

    def test_the_request_drops_the_finished_set(self):
        char = self.build()
        model = _StoppedModel([_outcome(self.hat, 1000.0, proven=True)],
                              during=lambda: self.change_forge(char))
        with self.solver(model):
            response = self.client.get('/dofus2/fashion/%d/' % char.pk)
        char.refresh_from_db()
        self.assertEqual(200, response.status_code)
        self.assertTrue(char.weapon_forge)
        self.assertFalse(char.minimal_solution)

    def test_the_worker_drops_the_finished_set(self):
        char = self.build()
        long_search.hold_lease('w')
        now = timezone.now()
        LongSearch.objects.create(char=char, level='standard', scale=1, visitor='x',
                                  kind='solve', created=now, seen=now)
        job = long_search.claim_next()
        model = _StoppedModel([_outcome(self.hat, 1000.0, proven=True)],
                              during=lambda: self.change_forge(char))
        with self.solver(model):
            long_search.run(job)
        job.refresh_from_db()
        char.refresh_from_db()
        self.assertEqual(LongSearch.CHANGED, job.state)
        self.assertTrue(char.weapon_forge)
        self.assertFalse(char.minimal_solution)

    def test_a_continued_search_keeps_the_previous_set(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1050.0))
        previous = bytes(char.minimal_solution)
        _model, response = self.search_on(
            char, _outcome(self.other_hat, 1030.0, 1060.0, start=1000.0),
            during=lambda: self.change_forge(char))
        self.assertEqual(200, response.status_code)
        self.assertTrue(char.weapon_forge)
        self.assertEqual(previous, bytes(char.minimal_solution))
