from django.urls import reverse

from chardata import public_counts
from chardata.account_deletion import destroy_account
from chardata.shared_builds_view import class_build_counts
from chardata.solution import set_minimal_solution
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors
from chardata.tests_builds_are_public_by_default import _Solution


class PublicBuildTests(_Doors):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)
        self.other_live.link_shared = False
        self.other_live.save()

    def delete(self):
        response = self.client.post(reverse('delete_projects'), {'projects': '[%d]' % self.live.pk})
        self.assertEqual(b'ok', response.content)

    def restore(self):
        response = self.client.post(reverse('restore_projects'), undo_form(self.client))
        self.assertEqual(302, response.status_code)

    def share(self, action):
        response = self.client.post(reverse(action, args=[self.live.pk]))
        self.assertEqual(200, response.status_code)

    def check_return(self, bring_back):
        self.assertEqual({}, class_build_counts('dofus3'))
        api = '/api/v1/shared-builds/'
        self.assertEqual(0, self.client.get(api).json()['total'])
        with self.captureOnCommitCallbacks(execute=True):
            bring_back()
            self.assertEqual({}, class_build_counts('dofus3'))
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))
        self.assertEqual(1, self.client.get(api).json()['total'])

    def test_republishing_the_last_build_reopens_its_class(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.share('hide_sharing_link')
        self.check_return(lambda: self.share('get_sharing_link'))

    def test_restoring_a_shared_build_reopens_its_class(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.delete()
        self.check_return(self.restore)

    def test_only_the_version_published_changes(self):
        before = public_counts.mark('dofus3')
        other = public_counts.mark('touch')
        with self.captureOnCommitCallbacks(execute=True):
            self.other_live.auto_publish = True
            set_minimal_solution(self.other_live, _Solution({'hat': 42}))
            self.assertEqual(before, public_counts.mark('dofus3'))
        self.assertNotEqual(before, public_counts.mark('dofus3'))
        self.assertEqual(other, public_counts.mark('touch'))

    def test_sharing_a_comparison_publishes_the_private_build(self):
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post('/get_compare_sharing_link/%d/%d/' % (
                self.live.pk, self.other_live.pk))
        self.assertEqual(200, response.status_code)
        self.assertEqual({'Iop': 2}, class_build_counts('dofus3'))

    def test_a_republished_detail_also_returns_the_new_name(self):
        path = '/api/v1/shared-builds/%s/' % self.live_code
        self.assertEqual(self.live.char_name, self.client.get(path).json()['char_name'])
        with self.captureOnCommitCallbacks(execute=True):
            self.share('hide_sharing_link')
            self.live.refresh_from_db()
            self.live.char_name = 'Tide'
            self.live.save()
            self.share('get_sharing_link')
        self.assertEqual('Tide', self.client.get(path).json()['char_name'])

    def test_deleting_an_account_refreshes_only_its_public_versions(self):
        self.other_live.game_version = 'touch'
        self.other_live.save()
        other = public_counts.mark('touch')
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))
        with self.captureOnCommitCallbacks(execute=True):
            destroy_account(self.owner.pk)
            self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))
        self.assertEqual({}, class_build_counts('dofus3'))
        self.assertEqual(other, public_counts.mark('touch'))

    def test_deleting_and_restoring_a_private_build_leaves_the_counts_alone(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.share('hide_sharing_link')
        before = public_counts.mark()
        with self.captureOnCommitCallbacks(execute=True):
            self.delete()
            self.restore()
        self.assertEqual(before, public_counts.mark())
