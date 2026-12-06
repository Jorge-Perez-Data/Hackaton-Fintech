# AlTiro — Facilitador de Cobros y Pagos P2P/Pyme sobre Payku

> Monorepo base para **Hack Infra Futuro 2026 — Track 03 Fintech y Dinero (Payku)**.
> **Payku mueve el dinero.** AlTiro es la capa web móvil (PWA) para cobrar con QR dinámico / NFC, dividir boletas con IA y entender tus cobros propios sin tocar cuentas ni cartolas.

---

## Arquitectura del Monorepo (cero conflictos entre roles)

```text
altiro-payku/
├── backend/       # [Rol A + Rol B] FastAPI: DB Postgres, PaykuAdapter, Webhooks, Visión IA, BI
├── frontend/      # [Rol C — Equipo Frontend] Django Mobile PWA (Templates + Tailwind + HTMX)
├── mcp_server/    # [Rol B] Servidor FastMCP conectado a FastAPI (lectura + 2 pasos con guardrails)
├── docs/          # [Rol D] Contexto v2, minuta y guion de pitch
├── AGENTS.md      # Reglas para Antigravity
└── CLAUDE.md      # Reglas para Claude Code
```

### Reparto de carpetas por rol
| Rol | Dueño de | Qué construye sobre esta base |
| :--- | :--- | :--- |
| **A — Backend & Payku** | `backend/app/providers/`, `backend/app/api/v1/`, `backend/app/services/`, `backend/app/models/` | Probar `PAYKU_PUBLIC_TOKEN` real en `des.payku.cl`, confirmar Marketplace (`maclient`/`maaffiliation`) y webhooks HTTPS. |
| **B — IA Boletas & MCP** | `backend/app/ai/`, `mcp_server/` | Conectar Claude/Gemini Visión real en `receipt_parser.py` y afinar tools en `mcp_server/server.py`. |
| **C — Frontend (Django PWA)** | `frontend/` | Pulir pantallas móviles, cámara de boletas, QR/NFC, experiencia de Login y vistas HTMX sobre `api_client.py`. |
| **D — Pitch & QA** | `docs/` | Probar flujo completo en Android + iPhone, video de respaldo y pitch de 3–5 min. |

---

## Arranque local rápido (sin Docker — 2 terminales)

### 1. Configurar entorno
```bash
cp .env.example .env
# (Opcional) Pon tu PAYKU_PUBLIC_TOKEN en .env.
# Si queda vacío, corre en modo simulador sandbox para desarrollar el frontend sin bloqueos.
```

### 2. Instalar dependencias (Python 3.11+)
```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r backend/requirements.txt -r frontend/requirements.txt
```

### 3. Terminal 1 — Backend FastAPI (puerto `8000`)
```bash
cd backend
uvicorn app.main:app --reload --port 8000
# Docs Swagger interactivas: http://127.0.0.1:8000/docs
```

### 4. Terminal 2 — Frontend Django PWA (puerto `8001`)
```bash
cd frontend
python manage.py migrate
python manage.py runserver 8001
# App móvil en navegador: http://127.0.0.1:8001/login
```

### 5. (Opcional) Levantar todo con Docker + PostgreSQL 16
```bash
docker compose up --build
```

### 6. (Opcional) Correr tests automatizados del backend
```bash
cd backend
pytest -v
```

### 7. (Opcional) Probar el servidor MCP con MCP Inspector
```bash
cd mcp_server
pip install -r requirements.txt
npx @modelcontextprotocol/inspector python server.py
```

---

## Credenciales y datos de prueba precargados
- Al arrancar el backend en desarrollo se crea el usuario demo **Camila Rojas**:
  - **Correo / RUT / Teléfono:** `camila@altiro.cl` · `18.456.789-K` · `+56 9 8765 4321`
  - **Contraseña:** `altiro2026`
- **Tarjetas Sandbox Payku (`des.payku.cl`):**
  - Aprobar: Visa `4051 8856 0044 6623` (CVV `123`) · Banco: RUT `11.111.111-1`, clave `123`
  - Rechazar: Mastercard `5186 0595 5959 0568` (CVV `123`)
