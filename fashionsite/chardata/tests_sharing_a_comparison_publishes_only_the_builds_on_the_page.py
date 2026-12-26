from chardata.encoded_char_id import encode_char_id
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors, _a_build


class SharingAComparisonTests(_Doors):

    def test_an_old_link_cannot_publish_the_build_the_page_skipped(self):
        self.client.force_login(self.owner)
        mine = _a_build(self.owner, 'Mine', shared=False)
        guest = _a_build(self.stranger, 'Guest')
        signed = 's' + encode_char_id(guest.pk)
        old = '/compare_sets/%d/s%s/%s/' % (mine.pk, self.live_code, signed)
        self.live.link_shared = False
        self.live.save()

        page = self.client.get(old)
        self.assertEqual(200, page.status_code)
        address = page.context['get_compare_link_url']
        self.assertContains(page, "$.post('%s'" % address)
        self.assertEqual(200, self.client.post(address).status_code)
        mine.refresh_from_db()
        self.live.refresh_from_db()
        self.assertTrue(mine.link_shared)
        self.assertFalse(self.live.link_shared)
        self.assertEqual('/get_compare_sharing_link/%d/%s' % (mine.pk, signed), address)
