"""Draw the ER diagram of the migrated schema as SVG, straight from the catalog.

    uv --directory backend run python ../docs/report/er_diagram.py postgresql://…/tradeoff_report > docs/report/er.svg

Boxes list each table's key columns (PK, FK, UNIQUE); arrows go from the referencing table to the
referenced one. Positions are fixed by domain so the picture stays stable as the schema grows; a
table missing from LAYOUT is drawn in an extra column, so nothing is silently left out.
"""
import sys
from html import escape

import psycopg

LAYOUT = [
    ("Kullanıcı ve model", ["app_user", "user_session", "user_api_credential", "llm_provider", "llm_model"]),
    ("Yarışma", ["agent", "agent_lesson", "agent_decision", "competition", "competitor", "competitor_equity",
                 "competition_asset"]),
    ("Oturum ve işlem", ["sim_session", "trading_period", "session_asset", "portfolio", "period_limit",
                         "trade_order", "fill"]),
    ("Değerlendirme", ["trade_review", "trade_review_news", "report_comment", "corporate_action_applied"]),
    ("Piyasa verisi", ["asset", "sector", "exchange", "price_bar", "live_quote", "corporate_action", "news", "news_asset",
                       "ingest_run"]),
]
COL_W, GAP_X, LINE_H, HEAD_H, GAP_Y, TOP = 210, 95, 15, 22, 26, 46

TABLES = """
SELECT c.relname AS t FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND NOT c.relispartition AND c.relname <> 'schema_migration'
"""
KEYS = """
SELECT conrelid::regclass::text AS t, contype, conkey, confrelid::regclass::text AS ref,
       (SELECT array_agg(attname ORDER BY array_position(conkey, attnum)) FROM pg_attribute
        WHERE attrelid = conrelid AND attnum = ANY (conkey)) AS cols
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace AND contype IN ('p', 'f', 'u')
"""
UNIQUE_INDEXES = """
SELECT i.indrelid::regclass::text AS t,
       (SELECT array_agg(attname) FROM pg_attribute WHERE attrelid = i.indrelid AND attnum = ANY (i.indkey)) AS cols
FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
WHERE i.indisunique AND NOT i.indisprimary AND c.relnamespace = 'public'::regnamespace
  AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid = i.indexrelid)
"""


def load(dsn: str):
    with psycopg.connect(dsn) as conn:
        tables = sorted(r[0] for r in conn.execute(TABLES))
        tags: dict[str, dict[str, set[str]]] = {t: {} for t in tables}
        edges = set()
        for t, kind, _, ref, cols in conn.execute(KEYS):
            if t not in tags:
                continue
            label = {"p": "PK", "f": "FK", "u": "UQ"}[kind]
            for col in cols:
                tags[t].setdefault(col, set()).add(label)
            if kind == "f" and ref in tags:
                edges.add((t, ref))
        for t, cols in conn.execute(UNIQUE_INDEXES):
            if t in tags and cols:
                for col in cols:
                    tags[t].setdefault(col, set()).add("UQ")
    return tags, sorted(edges)


def layout(tags):
    placed = {t for _, ts in LAYOUT for t in ts}
    columns = [(title, [t for t in ts if t in tags]) for title, ts in LAYOUT]
    extra = [t for t in tags if t not in placed]
    if extra:
        columns.append(("Diğer", extra))
    boxes = {}
    for ci, (_, ts) in enumerate(columns):
        y = TOP
        for t in ts:
            h = HEAD_H + LINE_H * len(tags[t]) + 8
            boxes[t] = (40 + ci * (COL_W + GAP_X), y, COL_W, h)
            y += h + GAP_Y
    return columns, boxes


def order_cols(cols: dict[str, set[str]]):
    rank = lambda item: ("PK" not in item[1], "FK" not in item[1], item[0])  # noqa: E731
    return sorted(cols.items(), key=rank)


def edge_path(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if abs(ax - bx) < 1:  # same column: loop out of the right side
        x1, y1, x2, y2 = ax + aw, ay + ah / 2, bx + bw, by + bh / 2
        bulge = 30 + min(abs(y2 - y1) / 6, 40)
        return f"M{x1},{y1} C{x1 + bulge},{y1} {x2 + bulge},{y2} {x2},{y2}"
    if bx > ax:
        x1, x2 = ax + aw, bx
    else:
        x1, x2 = ax, bx + bw
    y1, y2 = ay + ah / 2, by + min(bh / 2, HEAD_H / 2 + 4)
    mid = (x1 + x2) / 2
    return f"M{x1},{y1} C{mid},{y1} {mid},{y2} {x2},{y2}"


def render(tags, edges) -> str:
    columns, boxes = layout(tags)
    width = 40 + len(columns) * (COL_W + GAP_X)
    height = max(y + h for _, y, _, h in boxes.values()) + 30
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           'font-family="Helvetica, Arial, sans-serif" font-size="11">',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
           'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#5b6472"/></marker></defs>',
           '<rect width="100%" height="100%" fill="white"/>']
    for ci, (title, _) in enumerate(columns):
        out.append(f'<text x="{40 + ci * (COL_W + GAP_X)}" y="26" font-size="13" font-weight="bold" fill="#3b4bc8">'
                   f'{escape(title)}</text>')
    for src, dst in edges:
        out.append(f'<path d="{edge_path(boxes[src], boxes[dst])}" fill="none" stroke="#8a94a3" stroke-width="1" '
                   'marker-end="url(#arrow)"/>')
    for t, (x, y, w, h) in boxes.items():
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#ffffff" stroke="#3d4450"/>')
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{HEAD_H}" rx="4" fill="#e8ebf8" stroke="#3d4450"/>')
        out.append(f'<text x="{x + 8}" y="{y + 15}" font-weight="bold" font-size="12">{escape(t)}</text>')
        for i, (col, labels) in enumerate(order_cols(tags[t])):
            cy = y + HEAD_H + 13 + i * LINE_H
            tag = " ".join(sorted(labels, key=["PK", "FK", "UQ"].index))
            out.append(f'<text x="{x + 8}" y="{cy}">{escape(col)}</text>')
            out.append(f'<text x="{x + w - 8}" y="{cy}" text-anchor="end" fill="#5b6472" font-size="10">{tag}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    print(render(*load(sys.argv[1])))
