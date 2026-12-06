# AlTiro — Guía de Contexto para Claude Code (Django 100%)

Lee `docs/guia-payku-oficial.md`, `docs/contexto-hackathon-payku-v2.md` y `AGENTS.md` antes de escribir código.
Documentación oficial Payku en español para LLMs: `https://docs.payku.com/ai/payku-docs-es.md`

## Apps Django y dueños exclusivos
- **`cobros/` (Backend & Payku + Modelos base):** `Receptor`, `SolicitudCobro`, `Parte`, `ItemBoleta`, `EventoPago`, `cobros/providers/payku.py`, vistas de lista/crear/detalle QR/BI.
- **`cuentas/` (Auth & Receptor):** Login correo/RUT/teléfono + Google/Apple SSO con `django.contrib.auth`, registro y alta del receptor (RUT, banco, cuenta, alias, teléfono).
- **`publico/` (Pagador & Webhooks):** `/p/<token_publico>/`, `/u/<alias>/`, `/pago/retorno/`, `/webhooks/payku/`.
- **`boletas/` (Rol OCR):** `boletas/parser.py` y `boletas/views.py`.
- **`mcp_server/` (Rol MCP):** `mcp_server/server.py` contra `/cobros/api/mcp/...`.
- **`templates/base.html` y `static/`:** Base móvil PWA compartida.

## Reglas no negociables
1. Solo sandbox de Payku (`https://des.payku.cl/api`), tokens en `.env`.
2. Revisar siempre `status` del JSON de Payku (puede volver con HTTP 200).
3. En `/webhooks/payku/`, re-consultar `GET /api/transaction/{id}` antes de marcar `pagada` (idempotente).
4. Nunca persistir datos bancarios del pagador ni leer cartolas.
5. Correr `python manage.py test` antes de hacer push.
