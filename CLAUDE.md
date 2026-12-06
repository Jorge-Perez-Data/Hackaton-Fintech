# AlTiro — Guía de Contexto para Claude Code

Lee `docs/guia-payku-oficial.md`, `docs/contexto-hackathon-payku-v2.md` y `AGENTS.md` antes de escribir código.
Documentación oficial Payku en español para LLMs: `https://docs.payku.com/ai/payku-docs-es.md`

## Resumen del Stack
- **Backend API & Dominio:** `backend/` (FastAPI + SQLAlchemy + Pydantic v2 + PostgreSQL/SQLite dev).
- **Frontend Móvil PWA:** `frontend/` (Django + Tailwind CDN + HTMX, consume `backend/` vía `httpx`).
- **Agente / MCP:** `mcp_server/` (FastMCP conectado a `backend/`, nunca directo a Payku).

## Reglas no negociables
1. Solo sandbox de Payku (`https://des.payku.cl/api`). Tokens en `.env`, nunca en el repo.
2. Revisar siempre `status` del JSON de Payku, no solo HTTP status code.
3. En `/api/v1/webhooks/payku`, re-consultar `GET /api/transaction/{id}` antes de marcar `pagada` (idempotente).
4. Nunca guardar datos bancarios del pagador (RUT, banco, cuenta) ni leer cartolas.
5. Toda llamada al proveedor de pagos pasa por `backend/app/providers/base.py` (`PaymentProvider` / `PaykuAdapter`).
6. No tocar carpetas de otros roles sin avisar (`frontend/` es del equipo Frontend; `backend/app/ai/` y `mcp_server/` de IA/MCP; resto de `backend/` de Backend/Payku).
7. Trabaja en pasos pequeños y ejecuta `pytest` en `backend/` y `python manage.py check` en `frontend/` antes de hacer commit.
