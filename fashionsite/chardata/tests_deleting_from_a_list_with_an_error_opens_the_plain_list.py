"""After a deletion or a copy, the list no longer repeats the error its address carried."""
import re

from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class ListAfterAnErrorTests(_Doors):

    def _reloaded(self, path):
        page = self.client.get(path).content.decode()
        left = re.search(r"history\.replaceState\(null, '', \"([^\"]*)\"\);", page)
        return left.group(1) if left else path

    def test_the_error_address_is_left(self):
        self.client.force_login(self.owner)
        for error in ('too_many', 'copy_limit', 'nothing_to_undo'):
            for prefix in ('', '/fr/retro'):
                with self.subTest(error=error, prefix=prefix):
                    self.assertEqual('%s/loadprojects/' % prefix,
                                     self._reloaded('%s/loadprojectserror/%s/' % (prefix, error)))

    def test_the_plain_list_reloads_itself(self):
        self.client.force_login(self.owner)
        path = '/loadprojects/?compare=%d' % self.live.pk
        self.assertEqual(path, self._reloaded(path))
