"""Delete share cards nobody read for a while: manage.py clean_build_cards [--days N] [--apply]."""
from django.core.management.base import BaseCommand, CommandError

from chardata import build_card


class Command(BaseCommand):
    help = ('Delete build card PNGs neither read nor written for --days days, then the longest '
            'unread ones while the folder is over BUILD_CARD_MAX_BYTES. Only card files inside '
            'the card folder are ever touched; a card asked again is drawn again.')

    def add_arguments(self, parser):
        parser.add_argument(
            '--days', type=int, default=build_card.UNREAD_DAYS,
            help='delete cards unread for this many days (default %(default)s)')
        parser.add_argument(
            '--apply', action='store_true',
            help='actually delete; without it the command only reports')

    def handle(self, *args, **options):
        if options['days'] < 1:
            raise CommandError('--days wants at least 1')
        stale = build_card.stale_cards(options['days'])
        self.stdout.write('card folder : %s' % build_card.card_dir())
        self.stdout.write('cards unread for %d days : %d' % (options['days'], len(stale)))
        if not options['apply']:
            self.stdout.write('dry run. Re-run with --apply to delete.')
            return
        self.stdout.write('deleted : %d' % build_card.remove_cards(stale))
        self.stdout.write('deleted over the cap : %d' % build_card.enforce_cap())
