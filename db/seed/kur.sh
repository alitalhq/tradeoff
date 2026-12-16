#!/usr/bin/env sh
# Sıfırdan bir veritabanı kurar: şema (migration'lar) + kurgusal piyasa + örnek veri.
# Kullanım: db/seed/kur.sh [veritabanı_adı]      varsayılan: tradeoff_sunum
# Aynı adlı veritabanı varsa silinip yeniden kurulur; bu yüzden uygulamanın veritabanına izin verilmez.
set -eu
DB="${1:-tradeoff_sunum}"
[ "$DB" != tradeoff ] || { echo "'tradeoff' uygulamanın veritabanıdır, silinmez. Başka bir ad verin." >&2; exit 1; }
cd "$(dirname "$0")/../.."
docker compose up -d --wait db > /dev/null 2>&1
docker compose exec -T db dropdb -U tradeoff --if-exists --force "$DB" 2> /dev/null
docker compose exec -T db createdb -U tradeoff "$DB"
URL="postgresql://tradeoff:tradeoff@localhost:55432/$DB"
(cd backend && DATABASE_URL="$URL" uv run python -m app.migrate && DATABASE_URL="$URL" uv run python -m app.ingest demo)
docker compose exec -T db psql -U tradeoff -d "$DB" -X -q -v ON_ERROR_STOP=1 < db/seed/ornek_veri.sql
echo "hazır: $DB"
