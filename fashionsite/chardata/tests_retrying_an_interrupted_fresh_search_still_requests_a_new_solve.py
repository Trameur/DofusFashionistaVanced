from chardata import long_search
from chardata.models import LongSearch
from chardata.tests_wakfu_searches_go_through_the_queue_of_every_game import _QueueCase
from chardata.wakfu_solution import MEMORY


class FreshRetryTests(_QueueCase):
    def test_the_retry_form_starts_another_seeded_search_despite_a_cached_set(self):
        MEMORY.keep_better(self.stored.key, self.stored)
        first = self.queued(self.client.post(self.path('searchagain')), long_search.SOLVE, seed=1)
        LongSearch.objects.filter(pk=first.pk).update(state=LongSearch.FAILED)
        wait = '/wakfu/longsearch/%d/wait/' % self.char.pk
        page = self.client.get(wait)
        self.assertContains(page, 'action="%s"' % self.path('searchagain'))
        retry = self.client.post(page.context['start_url'], {'level': first.level})
        second = self.queued(retry, long_search.SOLVE, seed=1)
        self.assertNotEqual(first.pk, second.pk)
        with self.solver(self.better()) as solve:
            self.work(second)
        solve.assert_called_once()
        self.assertEqual(LongSearch.FOUND, second.state)
