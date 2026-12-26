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
unset _SOLUTION_CACHE_BOOT
for attempt in 1 2 3 4 5; do
    next=$(($(date +%s) + 15))
    if timeout -k 1 60 python manage.py clear_solution_cache; then
        break
    fi
    if [ "$attempt" = 5 ]; then
        echo "Solution cache not cleared, using a fresh cache for this boot."
        _SOLUTION_CACHE_BOOT=$(python -c 'import uuid; print(uuid.uuid4().hex)')
        export _SOLUTION_CACHE_BOOT
        break
    fi
    wait_for=$((next - $(date +%s)))
    if [ "$wait_for" -gt 0 ]; then
        sleep "$wait_for"
    fi
done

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

echo "Resetting the long search queue..."
python manage.py long_search_worker --boot || echo "long search reset skipped"

SEARCH_LANE_COUNT=$(python manage.py long_search_worker --lane-count 2>/dev/null | tail -n 1)
case "$SEARCH_LANE_COUNT" in
    ""|*[!0-9]*) SEARCH_LANE_COUNT=1 ;;
esac
echo "Starting ${SEARCH_LANE_COUNT} search workers..."
echo "Starting Gunicorn server..."
# On small instances, 2 workers is usually more stable than 3.
GUNICORN_WORKERS="${GUNICORN_WORKERS:-2}"

# --preload builds the read-only boot data once in the master; the workers
# fork from it and share those pages instead of each building its own.
exec python supervise_web.py "$SEARCH_LANE_COUNT" gunicorn fashionsite.wsgi:application \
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
