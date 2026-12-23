#!/bin/sh
set -e

# Unbuffered Python output: during the 2026-07-20 outage the boot looked
# frozen because every print was stuck in a stdio buffer while only the
# sqlite CLI's stderr reached the logs.
export PYTHONUNBUFFERED=1

echo "Starting DofusFashionistaVanced container..."

# Merge the existing configuration with the defaults
CONFIG_DIR="/etc/fashionista"
CONFIG_FILE="${CONFIG_DIR}/gen_config.json"

echo "Merging configuration files..."
python3 /app/merge_docker_config.py

echo "Checking that no secret is a public default..."
python3 /app/check_docker_secrets.py

# Wait for the database
echo "Waiting for database to be available..."
until python3 -c "
import pymysql
import sys
import os
try:
    conn = pymysql.connect(
        host=os.environ.get('DB_HOST', 'mysql'),
        port=int(os.environ.get('DB_PORT', '3306')),
        user=os.environ.get('DB_USER', 'fashionista'),
        password=os.environ['DB_PASSWORD'],
        database=os.environ.get('DB_NAME', 'fashionista')
    )
    conn.close()
    print('Database connection successful!')
    sys.exit(0)
except Exception as e:
    print(f'Database not yet available: {e}')
    sys.exit(1)
"; do
    echo "Database not yet available, waiting..."
    sleep 3
done

# Django project folder
cd /app/fashionsite

# Django migrations
echo "Running Django migrations..."
python manage.py migrate --noinput

# Memoized solves are keyed on the player's request alone, not on the data or
# the solver, so every boot forgets them. Saved builds are left alone.
echo "Forgetting memoized solves..."
python manage.py clear_solution_cache || echo "solution cache not cleared"

# No --clear: the static_files volume persists between deploys, and --clear
# would copy every file again at each boot. The incremental copy is enough.
echo "Collecting static files..."
python manage.py collectstatic --noinput

# A body is 539 parts and takes 22 s to bake, a head 10 s. Baked on demand that
# lands on the first visitor of each class. Skipped when the bundles are absent.
echo "Baking character bodies and heads..."
python manage.py prebake_characters || echo "no character bundles, preview off"

# View records keep an IP address to count one visit per address per 24 h.
# The view also prunes as it goes, which covers long stretches without a deploy.
echo "Dropping view records older than a day..."
python manage.py cleanup_old_views || echo "view cleanup skipped"

# Nothing else deletes expired sessions.
echo "Dropping expired sessions..."
python manage.py clearsessions || echo "session cleanup skipped"

# Every login start writes one nonce row; this drops the old ones and the
# unused codes and expired associations. Linked accounts are left alone.
echo "Dropping old social login data..."
python manage.py clearsocial || echo skipped

# No long search worker runs yet: free its lease, fail what the last one left
# running and drop the old search rows.
echo "Resetting the long search queue..."
python manage.py long_search_worker --boot || echo "long search reset skipped"

# Every search runs here, outside the requests: one worker per lane, each
# running one search at a time. SEARCH_LANES says what each lane runs (default
# "any,standard": one lane for every search, one kept for Standard ones). A
# worker stops after a few searches to hand back its memory and its loop
# starts a fresh one; queued searches wait for it. After the exec below
# gunicorn is PID 1, so docker stop signals gunicorn only and the workers are
# killed with the container: the --boot reset above queues their searches
# again. A TERM sent to a loop by hand reaches its worker, which fails its
# search and hands over the lease.
SEARCH_LANE_COUNT=$(python manage.py long_search_worker --lane-count 2>/dev/null | tail -n 1)
case "$SEARCH_LANE_COUNT" in
    ""|*[!0-9]*) SEARCH_LANE_COUNT=1 ;;
esac
echo "Starting ${SEARCH_LANE_COUNT} search workers..."
lane=0
while [ "$lane" -lt "$SEARCH_LANE_COUNT" ]; do
    (
        worker=""
        trap 'if [ -n "$worker" ]; then kill -TERM "$worker" 2>/dev/null; wait "$worker"; fi; exit 0' TERM
        while true; do
            python manage.py long_search_worker --lane "$lane" &
            worker=$!
            wait "$worker" || true
            worker=""
            echo "search worker of lane $lane stopped, restarting"
            sleep 5
        done
    ) &
    lane=$((lane + 1))
done

echo "Starting Gunicorn server..."
# On small instances, 2 workers is usually more stable than 3.
GUNICORN_WORKERS="${GUNICORN_WORKERS:-2}"

# --preload builds the read-only boot data once in the master; the workers
# fork from it and share those pages instead of each building its own.
export FASHIONISTA_PRELOAD=1
export FIGHT_CACHE_DIR="${FIGHT_CACHE_DIR:-/tmp/fashionista-fights}"
exec gunicorn fashionsite.wsgi:application \
    --preload \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS}" \
    --timeout 120 \
    --max-requests 1000 \
    --max-requests-jitter 100 \
    --keep-alive 5 \
    --access-logfile - \
    --error-logfile - \
    --log-level info
