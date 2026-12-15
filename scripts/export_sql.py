"""Ekspor DDL PostgreSQL dari seluruh 26 tabel ERD Original (+2 tabel fitur PRD)."""
import sys
from pathlib import Path
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.database.models import Base

out = ROOT.parent / "1-data-analyst" / "database" / "cvision.sql"
dialect = postgresql.dialect()

lines = ["-- CVision AI — PostgreSQL DDL (26 Tabel ERD Original + 2 Tabel Fitur PRD)\n"]
for table in Base.metadata.sorted_tables:
    lines.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";\n")
    for idx in table.indexes:
        lines.append(str(CreateIndex(idx).compile(dialect=dialect)).strip() + ";\n")

out.write_text("\n".join(lines), encoding="utf-8")
print(f"Exported {len(Base.metadata.sorted_tables)} tables to {out}")
