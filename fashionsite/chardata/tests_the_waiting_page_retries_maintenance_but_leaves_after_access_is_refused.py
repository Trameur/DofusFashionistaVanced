import json
import re

from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.tests_every_search_runs_in_the_background_and_standard_never_waits_behind_max import (
    FAST_DRIVER, _QueueMixin)


class MaintenancePollTests(_QueueMixin, TestCase):
    _node = scripts.FailedChangeTests._node

    def poll(self, answers):
        char = self.build()
        self.standard(char)
        page = self.client.get('/longsearch/%d/wait/' % char.pk).content.decode('utf-8')
        box = re.search(r'<div[^>]*id="long-search"[^>]*>', page).group()
        attributes = dict(re.findall(r'(data-[\w-]+)="([^"]*)"', box))
        start = page.index('(function() {', page.index('id="long-search"'))
        script = page[start:page.index('</script>', start)]
        driver = FAST_DRIVER.replace('ok: true, status: 200',
                                     "ok: typeof answer !== 'number', status: answer")
        result = self._node(driver % {'answers': json.dumps(answers),
                                      'attributes': json.dumps(attributes), 'script': script})
        return attributes, result

    def test_maintenance_backs_off_to_a_limit_and_a_good_poll_resets_the_delay(self):
        urls, result = self.poll([503] * 6 + ['queued', 503, 'done'])
        self.assertEqual([urls['data-result-url']], result['replaced'])
        self.assertEqual([1000, 2000, 4000, 8000, 15000, 15000, 250, 1000], result['waits'])

    def test_three_refusals_still_leave_the_waiting_page(self):
        for status in (403, 404):
            with self.subTest(status=status):
                urls, result = self.poll([503, status, status, status])
                self.assertEqual([urls['data-build-url']], result['replaced'])
                self.assertEqual(4, result['calls'])
