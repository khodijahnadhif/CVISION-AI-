# 3 · Programmer — CVision AI (Python FastAPI + HTML)

Implementasi web lengkap dengan **Backend Python (FastAPI + SQLAlchemy + `google-genai`)**, **Frontend HTML/CSS/JS (*Optical Clarity*)**, dan **26 Tabel ERD Original + 2 Tabel Fitur PRD** (`template_cv`, `perusahaan_favorit`).

## Menjalankan
- **Windows (cepat):** klik dua kali [`../jalankan-website.bat`](../jalankan-website.bat) → buka **http://localhost:8000**.
- **Terminal:**
  ```bash
  .venv\Scripts\python -m uvicorn backend.main:app --reload --port 8000
  ```
- **Pengujian E2E:** `.venv\Scripts\python scripts/test_python_app.py`
- **Ekspor SQL PostgreSQL:** `.venv\Scripts\python scripts/export_sql.py` (memperbarui `../1-data-analyst/database/cvision.sql`)
