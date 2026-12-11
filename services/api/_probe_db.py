"""临时探测：确认 .env 的 DSN 能连库（跑完即删）。"""

import psycopg

from app.core.config import settings

url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
with psycopg.connect(url, connect_timeout=5) as conn, conn.cursor() as cur:
    cur.execute(
        "select current_user, current_database(), "
        "count(*) from information_schema.tables where table_schema='public'"
    )
    print("connected:", cur.fetchone())
