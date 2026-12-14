#!/usr/bin/env sh
# Dump the production database into backups/ and keep the newest $KEEP dumps (default 14).
# Run from the repository root, e.g. daily from cron:
#   15 3 * * * cd /srv/tradeoff && deploy/backup.sh >> backups/backup.log 2>&1
# Restore into an empty database:
#   docker compose -f docker-compose.prod.yml exec -T db pg_restore -U tradeoff -d tradeoff --clean --if-exists < backups/FILE.dump
set -eu

COMPOSE="${COMPOSE:-docker compose -f docker-compose.prod.yml --env-file .env.prod}"
DIR="${BACKUP_DIR:-backups}"
KEEP="${KEEP:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="$DIR/tradeoff-$STAMP.dump"

mkdir -p "$DIR"
# Custom format: compressed, and pg_restore can pick single tables out of it.
$COMPOSE exec -T db pg_dump -U tradeoff -d tradeoff --format=custom > "$FILE.part"
mv "$FILE.part" "$FILE"
echo "wrote $FILE ($(du -h "$FILE" | cut -f1))"

# Newest first; everything after the first $KEEP goes. (Portable: no GNU-only head -n -N.)
ls -1 "$DIR"/tradeoff-*.dump | sort -r | tail -n "+$((KEEP + 1))" | while read -r old; do
  rm -f "$old"
  echo "removed $old"
done
