"""Apply the import capture retention: manage.py purge_import_attempts [--apply]."""
from django.core.management.base import BaseCommand, CommandError

from chardata import import_capture


class Command(BaseCommand):
    help = ('Delete import attempts and sent screenshots past their retention, '
            'and blank the hour-old paste hashes.')

    def add_arguments(self, parser):
        parser.add_argument(
            '--days', type=int, default=import_capture.CONTENT_DAYS,
            help='delete attempts older than this many days (default %(default)s)')
        parser.add_argument(
            '--image-days', type=int, default=import_capture.IMAGE_DAYS,
            help='delete screenshots older than this many days (default %(default)s)')
        parser.add_argument(
            '--apply', action='store_true',
            help='actually delete; without it the command only reports')

    def handle(self, *args, **options):
        if options['days'] < 1 or options['image_days'] < 1:
            raise CommandError('--days and --image-days want at least 1')
        plan = import_capture.purge_plan(content_days=options['days'],
                                         image_days=options['image_days'])
        counts = {name: queryset.count() for name, queryset in plan.items()}
        self.stdout.write('attempts older than %d days : %d'
                          % (options['days'], counts['attempts']))
        self.stdout.write('screenshots older than %d days : %d'
                          % (options['image_days'], counts['images']))
        self.stdout.write('paste hashes to blank : %d' % counts['hashes'])

        if not options['apply']:
            self.stdout.write('dry run. Re-run with --apply to delete.')
            return

        plan['images'].delete()
        plan['attempts'].filter(images__isnull=True).delete()
        plan['hashes'].update(paste_hash='')
        self.stdout.write(self.style.SUCCESS('purged.'))
