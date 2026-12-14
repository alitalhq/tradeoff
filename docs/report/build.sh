#!/usr/bin/env sh
# Regenerates everything the report shows from the current migrations, then the PDF.
#   1. a fresh database (tradeoff_report) on the dev Postgres, migrated
#   2. output/*.txt: what the SQL scripts print
#   3. er.svg: the ER diagram, read from the catalog
#   4. rapor.pdf from rapor.md (pandoc, then headless Chrome prints the HTML)
# Run from anywhere: docs/report/build.sh   (needs `docker compose up -d db`)
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
DB=tradeoff_report
URL="postgresql://tradeoff:tradeoff@localhost:55432/$DB"
cd "$ROOT"

docker compose exec -T db dropdb -U tradeoff --if-exists --force "$DB"
docker compose exec -T db createdb -U tradeoff "$DB"
(cd backend && DATABASE_URL="$URL" uv run python -m app.migrate > /dev/null)

for f in 01_normalization 02_sample_queries; do
  # NOTICE lines (stderr) are part of the demonstration, so both streams are kept.
  docker compose exec -T db psql -U tradeoff -d "$DB" -X -q -v ON_ERROR_STOP=1 \
    < "$HERE/sql/$f.sql" > "$HERE/output/$f.txt" 2>&1
  echo "output/$f.txt"
done

uv --directory backend run python "$HERE/er_diagram.py" "$URL" > "$HERE/er.svg"
echo "er.svg"

cd "$HERE"
pandoc rapor.md --standalone --metadata title="Tradeoff · Proje Raporu" --css rapor.css -o rapor.html
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf="$HERE/rapor.pdf" \
  "file://$HERE/rapor.html" 2> /dev/null
rm rapor.html
echo "rapor.pdf"
