#!/bin/bash
set -e

cd "$(dirname "$0")"

if [ -z "${DEPLOY_REEXECED:-}" ]; then
    echo ">>> git pull"
    git pull
    # deploy.sh / nginx.conf may have just been updated by the pull. Bash is already
    # running the PRE-pull version of this script, so its changes (the maintenance
    # logic below included) would not take effect until the NEXT deploy. Re-exec the
    # freshly pulled script so it applies on THIS run.
    export DEPLOY_REEXECED=1
    exec bash "$0" "$@"
fi

# Production reads its database passwords from .env (scripts/rotate_db_passwords.sh)
env_value() {
    grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2- || true
}
for pair in root:MYSQL_ROOT_PASSWORD fashionista:DB_PASSWORD; do
    user="${pair%%:*}"
    key="${pair#*:}"
    value="$(env_value "$key")"
    if [ -z "$value" ] || [ "$value" = "fashionista" ] || [ "$value" = "root_password" ]; then
        echo "ERROR: .env has no private $key." >&2
        echo "Run scripts/backup_db.sh, then scripts/rotate_db_passwords.sh, then deploy again." >&2
        exit 1
    fi
    if docker inspect -f '{{.State.Running}}' fashionista_mysql 2>/dev/null | grep -q true \
            && ! printf '%s\n' "$value" | docker exec -i fashionista_mysql sh -c \
                'read -r P; MYSQL_PWD="$P" mysql -u"$0" -e "SELECT 1" >/dev/null 2>&1' "$user"; then
        echo "ERROR: $key in .env does not log in as $user; nothing was changed." >&2
        exit 1
    fi
done

# Build the new web image first. The old web container keeps serving during the
# build, so there is no downtime until the swap further down.
echo ">>> build web image"
docker compose --profile production build --pull web

# Make sure nginx is running and apply any nginx.conf change via a live reload.
# A new image or changed mounts recreate the container, which drops port 443 for
# a moment. nginx must stay up across the web swap so users get the maintenance
# page instead of Cloudflare's origin-down error, so a config or an image it
# refuses stops the deploy here, while the old containers still serve.
echo ">>> ensure nginx up & reload config"
docker compose --profile production pull nginx || true
docker compose --profile production run --rm --no-deps -T nginx nginx -t
docker compose --profile production up -d --no-deps nginx
# git replaces the file, and a bind mount of one file keeps showing the old one:
# only a new container reads the new one.
if ! docker compose --profile production exec -T nginx cat /etc/nginx/nginx.conf \
        | cmp -s - docker/nginx.conf; then
    docker compose --profile production up -d --no-deps --force-recreate --timeout 3 nginx
fi
docker compose --profile production exec -T nginx nginx -t
docker compose --profile production exec -T nginx nginx -s reload

# Raise the maintenance page for the whole restart window. nginx stays up and
# serves maintenance.html while the flag exists, so users get the "updating" page
# (not Cloudflare's origin-down error) even while web is fully down.
echo ">>> enable maintenance page"
docker compose --profile production exec -T nginx touch /tmp/maintenance.on
trap 'docker compose --profile production exec -T nginx rm -f /tmp/maintenance.on' EXIT

origin_status() {
    curl --max-time 5 -ksS -o /dev/null -w '%{http_code}' \
        --resolve dofusfashionista.gg:443:127.0.0.1 --noproxy '*' https://dofusfashionista.gg/
}
status=$(origin_status)
if [ "$status" != 503 ]; then
    echo "ERROR: expected maintenance, got HTTP $status; web was not replaced." >&2
    exit 1
fi

# Swap in the freshly built web image (migrations, collectstatic, gunicorn boot).
echo ">>> restart web"
trap - EXIT
docker compose --profile production up -d -t 120 web

# Wait until web actually answers before lifting maintenance (up to ~10 min:
# the boot imports the item dumps before gunicorn listens, and they keep
# growing; 3 min was not enough once the monster data landed).
echo ">>> wait for web to come back"
deadline=$((SECONDS + 600))
while true; do
    remaining=$((deadline - SECONDS))
    if (( remaining <= 0 )); then
        echo "ERROR: web did not respond in time; leaving maintenance enabled." >&2
        exit 1
    fi
    if timeout -k 1 "$remaining" docker compose --profile production exec -T web \
        curl --max-time 5 -fsS -H 'Host: dofusfashionista.gg' http://localhost:8000/ >/dev/null 2>&1; then
        break
    fi
    if (( SECONDS < deadline )); then
        sleep 1
    fi
done

echo ">>> disable maintenance page"
docker compose --profile production exec -T nginx rm -f /tmp/maintenance.on

# nginx can keep the previous web address for ten seconds.
for attempt in {1..7}; do
    if status=$(origin_status) && [[ "$status" == [23]?? ]]; then
        docker compose --profile production ps
        echo ">>> done"
        exit 0
    fi
    sleep 2
done
echo "ERROR: origin failed after restart (HTTP $status); restoring maintenance." >&2
docker compose --profile production exec -T nginx touch /tmp/maintenance.on
exit 1
