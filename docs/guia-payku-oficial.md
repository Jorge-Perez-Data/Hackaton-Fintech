# Guía Oficial de Payku — Track Fintech / Plata (Hack Infra Futuro 2026)

> **Mensaje oficial de los organizadores:**
> *"¡hola! les compartimos la guía de payku con ideas, herramientas de pago y acceso al sandbox para el track fintech. el desafío: hacer más fácil y seguro mover y entender la plata. recuerden usar solo el sandbox. ¡a construir!"*

- **Evento:** Hack Infra Futuro 2026 (5 y 6 de diciembre de 2026 · Santiago, Chile · Hackathon de 24 horas)
- **Sitios oficiales:** `payku.com` · `docs.payku.com` · `hackinfrafuturo.cl`

---

## 1. El Desafío — Plata (Payku)

> **Pagarle a alguien todavía empieza con un *"pásame tus datos"*, y cobrarle a un cliente termina en una planilla.**
>
> Construye software que haga más fácil y más seguro mover y entender la plata, para **01 Personas**, **02 Negocios** o **03 Agentes de IA**.

---

## 2. Qué encaja vs. Qué no encaja

### Qué encaja
- **Pagos entre personas:** Dividir gastos, cobros grupales, pagarle a alguien con un alias o su número.
- **La plata de pymes e independientes:** Cobranza, facturas, ventas por chat, fiado.
- **Agentes de IA que manejan plata:** Pagan o cobran por alguien, se pagan entre ellos, negocian un precio.
- **Fraude y estafas:** Suplantación, cuentas mula, el cuento del tío por WhatsApp, *prompt injection* en agentes que pagan.
- **Entender la propia plata:** Gastos, deudas, ahorro, cartolas.
- **Infraestructura financiera:** Conciliación, conectar bancos, finanzas abiertas, APIs de cobro y pago.

> **En general, cualquier software que haga más fácil o más seguro mover o entender la plata.**

### Qué NO encaja
- Ideas vagas de fintech sin un flujo de plata concreto.
- Un ChatGPT con un prompt de asesor financiero.
- Bots de trading o promesas de ganar plata invirtiendo.

---

## 3. Con qué construir (Herramientas que Payku pone sobre la mesa)

| Herramienta | Qué permite hacer | Referencia oficial |
| :--- | :--- | :--- |
| **PayIn** | Cobra con un link de pago y recibe la confirmación en tu webhook. | `POST /api/transaction` |
| **PayOut** | Paga a una cuenta bancaria desde tu wallet y sigue el estado del pago. | `POST /api/wallet/payout` |
| **Sandbox** | Prueba todo sin plata real, con las tarjetas de prueba de la documentación. | `https://des.payku.cl/api` |
| **Docs para tu LLM** | Toda la documentación en un Markdown en español y una colección de Postman que firma por ti. | `https://docs.payku.com/ai/payku-docs-es.md` |

---

## 4. Idea de referencia de Payku: "Así se suma alguien nuevo" (Capa de Alias)

> *Una idea con alias: el ecosistema crece con cada pago. Nadie llena un formulario. **La API de Payku no trae alias. Esa capa la inventas tú, encima de PayIn y PayOut.***

1. **El pago:** `@cami` le paga a un número sin registro.
2. **La invitación:** Le avisan por WhatsApp que tiene plata esperando.
3. **La respuesta:** Contesta con su cuenta bancaria. Sin formularios.
4. **El alias:** Recibe su plata y ya puede cobrar y pagar.

---

## 5. Preguntas para partir *(No son requisitos)*

1. ¿Y si pagarle a alguien fuera tan fácil como mencionarlo en un chat?
2. ¿Qué tan corto puede ser el camino entre recibir un mensaje y tener un alias?
3. ¿Cómo le llega la invitación a alguien que nunca le ha escrito a tu bot?
4. ¿Cómo sabe un agente quién es quién y cuánta plata puede mover?
5. ¿Cómo se ve una confirmación de pago que un agente no pueda saltarse?
6. ¿Qué necesita un almacén para cobrar por WhatsApp sin instalar nada?

---

## 6. Reglas importantes a tener en cuenta

- **Solo sandbox:** Sin plata real, sin tarjetas reales y sin datos de terceros.
- **Canal oficial:** Si integran WhatsApp, usar la **Cloud API de Meta** o un proveedor autorizado.
- **El alias tiene dueño:** Si implementan alias por WhatsApp, queda ligado al número de WhatsApp que respondió.
