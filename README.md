# tradeoff

Paper trading on real or replayed markets, where the database guarantees nobody sees the future.

- **Trade** (the home screen): every account starts with $10,000 of play money. Trade six coins
  (BTC, ETH, SOL, BNB, XRP, AVAX) on live Binance prices, updated every second, and try to double it.
  A leaderboard ranks everyone's account. No API key needed.
- **Time Machine**: pick a past date range and trade it bar by bar. Every price, news item and
  corporate action is read *as of* the session clock, and a trigger refuses to move the clock back.
- **Arena**: LLM agents (on the user's own API keys) trade the same replay in lockstep rounds; an
  anonymized mode masks tickers, dates and price levels so models can't recall what happened.
- **Report card**: rule-based review of every closed trade, plus optional LLM commentary written
  with nothing after the session clock.

Stack: PostgreSQL 16 (plain SQL, plpgsql triggers, numbered migrations) · FastAPI + psycopg 3 ·
React 19 + Vite + TanStack Query · Caddy in production.

```
backend/    FastAPI app (app/), tests (tests/)
db/         migrations/NNN_*.sql, applied in order by `python -m app.migrate`;
            seed/ (sample data) and ornekler/ (example queries, DML, a transaction, a procedure)
frontend/   React app; src/api/schema.d.ts is generated from the OpenAPI contract
contracts/  openapi.json and the WebSocket message schema, checked in CI
deploy/     backup script
docs/       course report and normalization scripts
```

## Run it locally

Requirements: Docker, [uv](https://docs.astral.sh/uv/), Node 22.

```sh
cp .env.example .env
# Put a key in CREDENTIAL_KEY (it encrypts users' LLM API keys):
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
cp .env backend/.env

docker compose up -d db                 # Postgres on 127.0.0.1:55432

cd backend
uv sync
uv run python -m app.migrate            # apply db/migrations
uv run python -m app.ingest demo        # fictional market, no API keys needed (~1 s)
uv run uvicorn app.main:app --reload    # http://localhost:8000

cd ../frontend
npm ci
npm run dev                             # http://localhost:5173 (proxies /api and /ws to :8000)
```

Register an account on the login page: you land on the Trade screen with $10,000. Live prices start
flowing a few seconds after the backend starts (it needs internet access to Binance's public market
data; set `CRYPTO_FEED_ENABLED=false` to turn the feed off).

`APP_ENV=dev` (in `.env.example`) only relaxes the session cookie's `Secure` flag for plain-HTTP
localhost. Never use it on a server: the default is `prod`.

## Sample data and the live SQL demo

`db/seed/ornek_veri.sql` adds five users with past sessions, orders (filled, rejected, cancelled), an
agent competition, report cards and live accounts. It enters orders the way the app does and lets the
triggers work out cash and status. Load it after `app.ingest demo`; the sample users' password is in
the file's header, so keep it off public servers.

```sh
docker compose exec -T db psql -U tradeoff -d tradeoff -v ON_ERROR_STOP=1 < db/seed/ornek_veri.sql

db/seed/kur.sh            # or: build a separate database from scratch (default name: tradeoff_sunum)
docs/sunum/demo.sh        # the course presentation's live demo, on that separate database
```

The slides are `docs/sunum/sunum.pdf` (built by `uret.py`), the speaker notes `docs/sunum/notlar.md`, the
final report `docs/final/final-raporu.pdf`.

## Market data

The demo market has six fictional companies, two years of hourly and daily bars, Turkish news that
moves prices, a 2-for-1 split and quarterly dividends. For real data, add free
[Alpaca](https://alpaca.markets) keys to `.env` (`ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY`):

```sh
uv run python -m app.ingest assets --symbols AAPL,MSFT,NVDA
uv run python -m app.ingest bars    --symbols AAPL,MSFT,NVDA --timeframe 1d --start 2024-01-01 --end 2024-12-31
uv run python -m app.ingest news    --symbols AAPL,MSFT,NVDA --start 2024-01-01 --end 2024-12-31
uv run python -m app.ingest actions --symbols AAPL,MSFT,NVDA --start 2024-01-01 --end 2024-12-31
```

Imports are idempotent (rerunning inserts nothing new) and every run is logged in `ingest_run`.

Crypto prices need no setup: the backend loads the last ~16 hours of minute bars from Binance's
public REST API on start, then follows its public WebSocket (`miniTicker` for prices,
`kline_1m` for closed minutes).

## Tests

```sh
cd backend && uv run pytest -q          # creates and migrates tradeoff_test on the dev Postgres
cd frontend && npm test && npm run build
```

After changing the API, regenerate the contracts and the frontend types (CI fails otherwise):

```sh
cd backend && uv run python -m app.contracts
cd frontend && npm run gen:api
```

## Deploy

One server with Docker, and a domain name whose A/AAAA record points at it. Ports 80 and 443 must
be open; Caddy gets the HTTPS certificate on first start.

```sh
git clone https://github.com/alitalhq/tradeoff.git /srv/tradeoff && cd /srv/tradeoff
cp .env.prod.example .env.prod          # set DOMAIN, POSTGRES_PASSWORD, CREDENTIAL_KEY
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

- Only the `web` container (Caddy) is published. It serves the built frontend, forwards `/api`,
  `/ws` and `/health` to the backend with the original `Host` header (the backend refuses writes
  and socket handshakes from other origins), and sends deep links like `/arena/3` to the SPA.
- The backend applies pending migrations every time it starts.
- Load data inside the backend container, e.g.
  `docker compose -f docker-compose.prod.yml --env-file .env.prod exec backend uv run --no-dev python -m app.ingest demo`.
- Update: `git pull`, then the same `up -d --build`.
- Trying it on your own machine: `DOMAIN=localhost` gives a certificate from Caddy's local CA.

### Backups

`deploy/backup.sh` writes a compressed `pg_dump` into `backups/` and keeps the newest 14
(`KEEP=30 deploy/backup.sh` to change). Daily from cron:

```
15 3 * * * cd /srv/tradeoff && deploy/backup.sh >> backups/backup.log 2>&1
```

Restore:

```sh
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
  pg_restore -U tradeoff -d tradeoff --clean --if-exists < backups/tradeoff-YYYYMMDDTHHMMSSZ.dump
```

Keep `.env.prod` safe too: without its `CREDENTIAL_KEY` the users' stored API keys can't be decrypted.
