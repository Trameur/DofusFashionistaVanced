# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from chardata import supporters


class Command(BaseCommand):
    help = ('Flag an account as a supporter after a donation, remove the flag, or list them. '
            'add and remove change nothing unless --go is given. Prints public names only.')

    def add_arguments(self, parser):
        parser.add_argument('action', choices=('add', 'remove', 'list'))
        parser.add_argument('account', nargs='?', default='',
                            help='Name as the site shows it, or #<user id>.')
        parser.add_argument('--since', default='',
                            help='Day the support started, YYYY-MM-DD. Today by default.')
        parser.add_argument('--go', action='store_true',
                            help='Really change the flag. Without it the command only says what it would do.')

    def handle(self, *args, **options):
        if options['action'] == 'list':
            self._list()
            return
        user = supporters.find_account(options['account'])
        if user is None:
            raise CommandError('No account with that name. Give the name the site shows, or #<user id>.')
        name = '%s (id %d)' % (supporters.public_name(user), user.pk)
        if options['action'] == 'add':
            self._add(user, name, options)
        else:
            self._remove(user, name, options['go'])

    def _since(self, text):
        if not text:
            return None
        try:
            since = datetime.date.fromisoformat(text)
        except ValueError:
            raise CommandError('--since takes a date as YYYY-MM-DD.')
        if since > timezone.localdate():
            raise CommandError('--since cannot be in the future.')
        return since

    def _add(self, user, name, options):
        since = self._since(options['since'])
        if not options['go']:
            self.stdout.write('%s would be flagged as a supporter. Run again with --go.' % name)
            return
        row, created = supporters.flag(user, since)
        if created:
            self.stdout.write(self.style.SUCCESS('%s is a supporter since %s.' % (name, row.since)))
        else:
            self.stdout.write('%s was already a supporter, since %s.' % (name, row.since))

    def _remove(self, user, name, go):
        if not go:
            self.stdout.write('%s would lose the supporter flag. Run again with --go.' % name)
            return
        if supporters.unflag(user):
            self.stdout.write(self.style.SUCCESS('%s is no longer a supporter.' % name))
        else:
            self.stdout.write('%s was not a supporter.' % name)

    def _list(self):
        rows = supporters.listing()
        for user_id, name, row in rows:
            flags = [] if row.show_badge else ['badge hidden']
            if row.until is not None:
                flags.append('until %s' % row.until)
            self.stdout.write('%d\t%s\tsince %s%s' % (user_id, name, row.since,
                                                      ('\t' + ', '.join(flags)) if flags else ''))
        self.stdout.write('%d supporters.' % len(rows))
