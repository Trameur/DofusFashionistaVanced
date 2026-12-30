"""A batch of detached builds the database refuses is sent once more, within the time budget."""
from django.contrib.auth.models import User
from django.db import connection
from django.test import TransactionTestCase

from chardata.account_deletion import destroy_account, purge_detached_builds
from chardata.account_deletion_fixtures import a_build
from chardata.models import Char, CharBaseStats

LOGGER = 'chardata.account_deletion'


class PurgeRefusedOnceTests(TransactionTestCase):

    def setUp(self):
        owner = User.objects.create_user('leaver')
        self.ids = [a_build(owner, 'Build%d' % number).pk for number in range(4)]
        destroy_account(owner.pk)

    def purge(self, refusals, **options):
        """(builds removed, deletions sent) when a row still points at a build for the first deletions."""
        sent = []

        def execute(run, sql, params, many, context):
            if sql.startswith('DELETE FROM "chardata_char" '):
                sent.append(sql)
                if len(sent) <= refusals:
                    CharBaseStats.objects.create(char_id=self.ids[0], stat='vit', total_value=1, scrolled_value=0)
            return run(sql, params, many, context)

        with connection.execute_wrapper(execute):
            return purge_detached_builds(self.ids, batch_size=2, **options), len(sent)

    def left(self):
        return Char.objects.filter(pk__in=self.ids).count()

    def test_refused_once_everything_goes_and_nothing_is_logged(self):
        with self.assertNoLogs(LOGGER, level='ERROR'):
            self.assertEqual((4, 3), self.purge(refusals=1))
        self.assertEqual(0, self.left())

    def test_refused_twice_the_purge_stops_and_says_so(self):
        with self.assertLogs(LOGGER, level='ERROR') as logged:
            self.assertEqual((0, 2), self.purge(refusals=2))
        self.assertIn('IntegrityError', logged.output[0])
        self.assertIn('4 detached builds were not purged', logged.output[1])
        self.assertEqual(4, Char.objects.filter(pk__in=self.ids, owner=None, deleted=True).count())

    def test_no_second_try_once_the_time_is_spent(self):
        ticks = iter([0, 1, 30])
        with self.assertLogs(LOGGER, level='ERROR'):
            self.assertEqual((0, 1), self.purge(refusals=1, clock=lambda: next(ticks)))
        self.assertEqual(4, self.left())

    def test_a_build_that_belongs_to_somebody_at_the_second_try_stays(self):
        keeper = User.objects.create_user('keeper')
        calls = []

        def clock():
            calls.append(True)
            if len(calls) == 3:
                Char.objects.filter(pk=self.ids[1]).update(owner=keeper)
            return 0

        with self.assertLogs(LOGGER, level='ERROR'):
            self.assertEqual((3, 3), self.purge(refusals=1, clock=clock))
        self.assertEqual([(self.ids[1], keeper.pk)],
                         list(Char.objects.filter(pk__in=self.ids).values_list('pk', 'owner_id')))
