#!/usr/bin/env python

# Copyright (C) 2020 The Dofus Fashionista
# 
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
# 
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
# 
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

from subprocess import call
import datetime
import json
import os
import platform
import subprocess
import sys
import time

import s3_fashionista

if sys.platform == 'win32':
    CONFIG_DIR = os.path.join(os.environ.get('APPDATA', ''), 'fashionista')
else:
    CONFIG_DIR = '/etc/fashionista'
CONFIG_DIR = os.environ.get('FASHIONISTA_CONFIG_DIR', CONFIG_DIR)

TEMP_LOCATION = '/tmp/'
DBBACKUP_S3_BUCKET = 'fashionista-dbbackup'
MYSQL_DB_NAME = 'fashionista'

# A dump runs to hundreds of megabytes: anything this small is an error message.
MINIMUM_DUMP_BYTES = 1024 * 1024

def mysql_connection():
    """The database runs in its own container, with no local socket: connect with the settings the site reads."""
    stored = {}
    try:
        with open(os.path.join(CONFIG_DIR, 'gen_config.json')) as handle:
            stored = json.loads(handle.read())
    except (OSError, ValueError):
        pass
    return {
        'host': os.environ.get('DB_HOST', 'localhost'),
        'port': os.environ.get('DB_PORT', '3306'),
        'name': os.environ.get('DB_NAME', MYSQL_DB_NAME),
        'user': os.environ.get('DB_USER', stored.get('mysql_USER', 'root')),
        'password': os.environ.get('DB_PASSWORD',
                                   stored.get('mysql_PASSWORD', '')),
    }


def dump_database(path):
    """A failed dump stops the run: a truncated backup would be trusted."""
    where = mysql_connection()
    command = ['mysqldump',
               '--host', where['host'], '--port', str(where['port']),
               '--user', where['user'],
               # Without it the dump mixes rows from before and after a transaction, as the site keeps writing.
               '--single-transaction',
               where['name']]
    environment = dict(os.environ)
    if where['password']:
        # Never as --password=: the command line of a running process is
        # readable by anyone with a shell on the machine.
        environment['MYSQL_PWD'] = where['password']
    with open(path, 'wb') as out:
        code = subprocess.call(command, stdout=out, env=environment)
    if code != 0:
        raise RuntimeError('mysqldump exited %d; nothing was backed up' % code)
    size = os.path.getsize(path)
    if size < MINIMUM_DUMP_BYTES:
        raise RuntimeError('the dump is %d bytes, under the %d expected of a '
                           'real database; nothing was backed up'
                           % (size, MINIMUM_DUMP_BYTES))
    return size


def upload(bucket, local_path, key_name):
    if bucket is None:
        raise RuntimeError('no S3 bucket: credentials are not configured, '
                           'so the dump was written but never sent')
    bucket.upload_file(local_path, key_name, Callback=_update_progress)


def main():
    print('[%s]' % datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"))

    backup_file_radical = _get_filename()
    backup_file = backup_file_radical + '.dump'
    backup_file_path = TEMP_LOCATION + backup_file
    backup_file_zipped = backup_file + '.gz'
    backup_file_zipped_path = TEMP_LOCATION + backup_file_zipped

    try:
        print('Writing backup file to %s' % backup_file_path)
        size = dump_database(backup_file_path)
        print('Dumped %d bytes' % size)

        print('GZipping to %s' % backup_file_zipped)
        call(['gzip', backup_file_path])

        print('Uploading to S3 bucket %s' % DBBACKUP_S3_BUCKET)
        upload(s3_fashionista.get_s3_bucket(DBBACKUP_S3_BUCKET),
               backup_file_zipped_path, backup_file_zipped)
        print('Uploaded %s' % backup_file_zipped)
    finally:
        for leftover in (backup_file_path, backup_file_zipped_path):
            if os.path.exists(leftover):
                print('Deleting %s' % leftover)
                os.remove(leftover)

def _get_filename():
    return 'backup-%s-%s' % (platform.node(),
                             time.strftime("%Y-%m-%d-%H-%M-%S"))

def _update_progress(so_far):
    print('%d bytes transferred' % so_far)

if __name__ == '__main__':
    main()
