#!/bin/bash
# Checks a pack of scripts/pack_wakfu_data.py and puts its files in the checkout the image is built from.
# Usage: install_wakfu_data.sh PACK.tar.gz | --check | --rollback
# The files it replaces stay in WAKFU_DATA_DIR/previous; --rollback puts them back, twice undoes it.
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/app}"
WAKFU_DATA_DIR="${WAKFU_DATA_DIR:-/root/wakfu_data}"
ENGINE=fashionistapulp/fashionistapulp
STATIC=fashionsite/chardata/static/chardata
INCOMING="$WAKFU_DATA_DIR/incoming"
OUTGOING="$WAKFU_DATA_DIR/outgoing"
PREVIOUS="$WAKFU_DATA_DIR/previous"
ROLLBACK=0

fail() {
    echo "ERROR: $1" >&2
    exit 1
}

# The two files and the picture folders a tree holds: each one is moved whole
units() {
    (
        cd "$1" || exit 1
        for path in "$ENGINE/items_wakfu.db" "$ENGINE/wakfu_special_items.py" "$STATIC"/*/wakfu; do
            if [ -e "$path" ]; then echo "$path"; fi
        done
    )
}

move_units() {
    local unit
    while read -r unit; do
        [ -n "$unit" ] || continue
        mkdir -p "$2/$(dirname "$unit")"
        mv -T "$1/$unit" "$2/$unit"
    done < <(units "$1")
}

put_back() {
    trap - ERR INT TERM HUP
    echo "ERROR: the swap stopped, putting the files back." >&2
    if [ "$SWAP_STEP" = 2 ]; then move_units "$APP_DIR" "$INCOMING"; fi
    move_units "$OUTGOING" "$APP_DIR"
    for name in SHA256SUMS DATA_VERSION; do
        if [ -e "$OUTGOING/$name" ]; then mv "$OUTGOING/$name" "$WAKFU_DATA_DIR/$name"; fi
    done
    if [ "$ROLLBACK" = 1 ]; then mv -T "$INCOMING" "$PREVIOUS"; fi
    exit 1
}

# Everything was checked before: only renames on one disk are left here
swap() {
    rm -rf "$OUTGOING"
    mkdir -p "$OUTGOING"
    SWAP_STEP=1
    trap put_back ERR INT TERM HUP
    move_units "$APP_DIR" "$OUTGOING"
    for name in SHA256SUMS DATA_VERSION; do
        if [ -e "$WAKFU_DATA_DIR/$name" ]; then mv "$WAKFU_DATA_DIR/$name" "$OUTGOING/$name"; fi
    done
    SWAP_STEP=2
    move_units "$INCOMING" "$APP_DIR"
    trap - ERR INT TERM HUP
    for name in SHA256SUMS DATA_VERSION; do
        if [ -e "$INCOMING/$name" ]; then mv "$INCOMING/$name" "$WAKFU_DATA_DIR/$name"; fi
    done
    rm -rf "$PREVIOUS" "$INCOMING"
    mv -T "$OUTGOING" "$PREVIOUS"
}

files_of() {
    (cd "$1" && units . | while read -r unit; do find "$unit" ! -type d; done | LC_ALL=C sort)
}

# Every listed file with its sum, and no other file beside them
check_tree() {
    (cd "$1" && sha256sum --quiet --strict -c "$2") || fail "a file of $1 is missing or changed."
    if ! diff <(cut -c67- "$2" | LC_ALL=C sort) <(files_of "$1") > /dev/null; then
        fail "$1 holds a Wakfu file its list does not name."
    fi
}

check_installed() {
    [ -e "$WAKFU_DATA_DIR/SHA256SUMS" ] || fail "no pack is installed."
    check_tree "$APP_DIR" "$WAKFU_DATA_DIR/SHA256SUMS"
    echo ">>> ok: $(wc -l < "$WAKFU_DATA_DIR/SHA256SUMS") files, data version $(cat "$WAKFU_DATA_DIR/DATA_VERSION")"
}

[ $# -eq 1 ] || fail "usage: install_wakfu_data.sh PACK.tar.gz | --check | --rollback"
[ -d "$APP_DIR/$ENGINE" ] && [ -d "$APP_DIR/$STATIC" ] || fail "$APP_DIR is not the site's checkout."

if [ "$1" = --check ]; then
    check_installed
    exit 0
fi

mkdir -p "$WAKFU_DATA_DIR"
chmod 700 "$WAKFU_DATA_DIR"
WAKFU_DATA_DIR="$(cd "$WAKFU_DATA_DIR" && pwd)"
case "$WAKFU_DATA_DIR/" in
    "$(cd "$APP_DIR" && pwd)"/*) fail "WAKFU_DATA_DIR is inside $APP_DIR, the image would take it." ;;
esac
[ "$(stat -c %d "$WAKFU_DATA_DIR")" = "$(stat -c %d "$APP_DIR/$ENGINE")" ] \
    || fail "$WAKFU_DATA_DIR and $APP_DIR are on two disks; set WAKFU_DATA_DIR to a folder on the disk of $APP_DIR."
if [ -n "$(units "$OUTGOING" 2>/dev/null)" ]; then
    fail "an earlier swap was cut: look at $OUTGOING and $APP_DIR before anything else."
fi

if [ "$1" = --rollback ]; then
    [ -d "$PREVIOUS" ] || fail "no previous copy in $PREVIOUS."
    if [ -e "$PREVIOUS/SHA256SUMS" ]; then check_tree "$PREVIOUS" "$PREVIOUS/SHA256SUMS"; fi
    rm -rf "$INCOMING"
    ROLLBACK=1
    mv -T "$PREVIOUS" "$INCOMING"
    swap
    if [ -e "$WAKFU_DATA_DIR/SHA256SUMS" ]; then
        check_installed
    else
        echo ">>> ok: back to the files from before the first pack"
    fi
    exit 0
fi

PACK="$1"
[ -f "$PACK" ] || fail "$PACK does not exist."
[ -f "$PACK.sha256" ] || fail "$PACK.sha256 does not exist."
echo ">>> checking $PACK"
[ "$(sha256sum < "$PACK" | cut -c1-64)" = "$(cut -c1-64 "$PACK.sha256")" ] \
    || fail "$PACK is not the file that was packed; copy it again."

names="$(tar -tzf "$PACK")"
if grep -qvE "^(SHA256SUMS|DATA_VERSION|$ENGINE/(items_wakfu\.db|wakfu_special_items\.py)|$STATIC/[a-z]+/wakfu/[A-Za-z0-9_./-]+)$" <<< "$names" \
        || grep -qE '(^|/)\.\.(/|$)' <<< "$names"; then
    fail "the pack holds a path that is not a Wakfu file."
fi
if tar -tvzf "$PACK" | grep -qv '^-'; then fail "the pack holds something else than files."; fi

need_mb=$(($(tar -tvzf "$PACK" | awk '{size += $3} END {printf "%d", size / 1048576}') + 1024))
free_mb="$(df -Pm "$WAKFU_DATA_DIR" | awk 'NR == 2 {print $4}')"
[ "$free_mb" -ge "$need_mb" ] || fail "$free_mb MB free, $need_mb MB needed; free some space first."

rm -rf "$INCOMING"
mkdir "$INCOMING"
tar -xzf "$PACK" -C "$INCOMING" --no-same-owner
check_tree "$INCOMING" "$INCOMING/SHA256SUMS"

echo ">>> installing data version $(cat "$INCOMING/DATA_VERSION") in $APP_DIR"
swap
check_installed
echo "    the files it replaced are in $PREVIOUS"
