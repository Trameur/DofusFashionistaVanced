from chardata import long_search
from chardata.models import LongSearch
from chardata.tests_wakfu_searches_go_through_the_queue_of_every_game import _QueueCase
from chardata.wakfu_solution_view import FAILURES


class BrowserFailureTests(_QueueCase):
    def test_only_the_successful_build_loses_its_previous_timeout_on_landing(self):
        first = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)
        with self.solver():
            self.work(first)
        self.assertEqual(LongSearch.NO_SET, first.state)
        self.assertEqual(self.path('infeasible'), self.landed())
        session = self.client.session
        entry = session[FAILURES][str(self.char.pk)]
        other = str(self.char.pk + 1)
        session[FAILURES] = {str(self.char.pk): entry, other: entry}
        session.save()
        second = self.queued(self.client.post(self.path('searchagain')), long_search.SOLVE)
        with self.solver(self.better()):
            self.work(second)
        self.assertEqual(LongSearch.FOUND, second.state)
        self.assertIn(str(self.char.pk), self.client.session[FAILURES])
        self.assertEqual(self.path('solution'), self.landed())
        self.assertEqual({other: entry}, self.client.session[FAILURES])
        self.assertRedirects(self.client.get(self.path('infeasible')), self.path('solution'),
                             fetch_redirect_response=False)
