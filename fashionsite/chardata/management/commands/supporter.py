# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

from django.core.management.base import BaseCommand, CommandError

from chardata import kofi, supporters


class Command(BaseCommand):
    help = ('Flag an account as a supporter after a donation, remove the flag, or list them. '
            'add on an account already flagged adds its coffees. '
            'add and remove change nothing unless --go is given. Prints public names only.')

    def add_arguments(self, parser):
        parser.add_argument('action', choices=('add', 'remove', 'list'))
        parser.add_argument('account', nargs='?', default='',
                            help='Name as the site shows it, or #<user id>.')
        parser.add_argument('--since', default='',
                            help='Day the support started, YYYY-MM-DD. Today by default. '
                                 'A flagged account keeps its earliest day.')
        coffees = parser.add_mutually_exclusive_group()
        coffees.add_argument('--coffees', default='',
                             help='Set the total number of coffees to this.')
        coffees.add_argument('--add-coffees', default='',
                             help='Add this many coffees. One by default.')
        parser.add_argument('--kofi-name', default='',
                            help='The name the donor uses on Ko-fi: with add, their next donations '
                                 'under it are linked to the account by themselves.')
        parser.add_argument('--go', action='store_true',
                            help='Really change the flag. Without it the command only says what it would do.')

    def handle(self, *args, **options):
        if options['action'] == 'list':
            self._list()
            return
        user = supporters.find_account(options['account'])
        if user is None:
            raise CommandError('No account with that name, or two answer to it. '
                               'Give the name the site shows, or #<user id>.')
        name = '%s (id %d)' % (supporters.public_name(user), user.pk)
        if options['action'] == 'add':
            self._add(user, name, options)
        else:
            self._remove(user, name, options['go'])

    def _since(self, text):
        try:
            return supporters.donation_day(text)
        except ValueError:
            raise CommandError('--since takes a date as YYYY-MM-DD, from %s to today.'
                               % supporters.EARLIEST_DAY)

    def _count(self, options, key):
        if not options[key]:
            return None
        try:
            return supporters.coffee_count(options[key])
        except ValueError:
            raise CommandError('--%s takes a whole number from 1 to %d.'
                               % (key.replace('_', '-'), supporters.MAX_COFFEES))

    def _add(self, user, name, options):
        since = self._since(options['since'])
        coffees = self._count(options, 'coffees')
        add = self._count(options, 'add_coffees')
        kofi_name = options['kofi_name'].strip()
        if not options['go']:
            if coffees:
                change = 'set to %d coffees' % coffees
            else:
                change = 'given %d more coffees' % (add or 1)
            self.stdout.write('%s would be flagged as a supporter, or %s if already flagged.%s '
                              'Run again with --go.'
                              % (name, change, ' The Ko-fi name would be remembered.' if kofi_name else ''))
            return
        try:
            row, created = supporters.flag(user, since, coffees=coffees, add=add, kofi_name=kofi_name)
        except kofi.GenericName:
            raise CommandError('--kofi-name takes the name of one donor, not an address or a word like '
                               'Supporter. Nothing was noted.')
        except kofi.NameTaken as taken:
            raise CommandError('This Ko-fi name already goes to %s (id %d). Nothing was noted.'
                               % (supporters.public_name(taken.user), taken.user.pk))
        if created:
            self.stdout.write(self.style.SUCCESS('%s is a supporter since %s, %d coffees.'
                                                 % (name, row.since, row.coffees)))
        else:
            self.stdout.write(self.style.SUCCESS('%s was already a supporter, since %s: now %d coffees.'
                                                 % (name, row.since, row.coffees)))
        if kofi_name:
            self.stdout.write('The Ko-fi name is remembered for the next donations.')
        if row.capped:
            self.stdout.write(self.style.WARNING('The total stopped at the cap of %d: the coffees '
                                                 'past it are not counted.' % supporters.MAX_COFFEES))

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
            if user_id is None:
                flags = ['no account']
            else:
                flags = [] if row.show_badge else ['badge hidden']
                if row.show_on_list:
                    flags.append('name on the list')
            if row.until is not None:
                flags.append('until %s' % row.until)
            self.stdout.write('%s\t%s\t%d coffees\tsince %s%s' % (
                user_id if user_id is not None else '-', name or 'Anonymous', row.coffees, row.since,
                ('\t' + ', '.join(flags)) if flags else ''))
        self.stdout.write('%d supporters.' % len(rows))
