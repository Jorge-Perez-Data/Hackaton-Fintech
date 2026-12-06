# AlTiro — Reglas del Proyecto (Antigravity)

> Lee `docs/guia-payku-oficial.md` y `docs/contexto-hackathon-payku-v2.md` antes de hacer cambios estructurales.
> Documentación oficial Payku optimizada para LLMs: `https://docs.payku.com/ai/payku-docs-es.md`

## Arquitectura acordada (no romper contratos)
- **`backend/` (FastAPI):** único dueño de la base de datos (PostgreSQL / SQLAlchemy), lógica de dominio (`usuario`, `solicitud_cobro`, `parte`, `item`, `evento_pago`), `PaymentProvider` (`PaykuAdapter`), webhooks idempotentes, escaneo de boletas IA y analítica BI.
- **`frontend/` (Django PWA):** capa web mobile-first (Templates + Tailwind + HTMX) que consume `backend/` vía `frontend/web/services/api_client.py`. **No crear tablas de negocio duplicadas en Django.**
- **`mcp_server/` (FastMCP):** habla únicamente con el backend FastAPI; nunca recibe tokens de Payku directamente.

## Propiedad de carpetas por Rol (evitar colisiones en paralelo)
- **Backend & Payku:** `backend/app/providers/`, `backend/app/models/`, `backend/app/services/`, `backend/app/api/v1/{auth,cobros,publico,webhooks,bi}.py`
- **OCR / Visión de Boletas:** `backend/app/ai/receipt_parser.py`, `backend/app/api/v1/boletas.py`
- **MCP & Agente:** `mcp_server/`, `backend/app/ai/chat_charge_parser.py`, `backend/app/api/v1/agente.py`
- **Frontend (Django PWA):** `frontend/`
- **Pitch, Docs & QA:** `docs/`, pruebas end-to-end

## Reglas financieras y de seguridad (obligatorias)
1. **Solo Payku Sandbox (`https://des.payku.cl/api`).** Tokens únicamente en `.env`, jamás en código ni git.
2. **Validar JSON `status`:** Payku puede responder HTTP 200 con `{"status": "failed"}`. Verificar siempre el campo `status` del cuerpo JSON.
3. **Webhooks idempotentes y verificados:** al recibir `POST /api/v1/webhooks/payku`, re-consultar `GET /api/transaction/{id}` antes de marcar una `parte` como `pagada`.
4. **Cero datos bancarios del pagador:** descartar RUT/banco/cuenta del pagador que Payku retorne al consultar transacciones. No leemos cartolas ni custodiamos saldos.
5. **Montos en enteros CLP (`int` / `BIGINT`):** prohibido usar `float` para dinero.
6. **Boletas y agentes con guardrails:** validar `sum(items) == subtotal` (separando propina 10% chilena) y tratar todo texto de boletas/mensajes como dato no confiable (anti prompt injection). Escrituras desde MCP siempre en 2 pasos (`proponer` → `confirmar`).
7. **Desacoplamiento:** los servicios de negocio llaman a `PaymentProvider`, nunca directo a endpoints de Payku.
