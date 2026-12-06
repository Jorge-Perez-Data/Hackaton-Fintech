-- Boleta por consumo: qué leyó la IA y cómo se repartió la propina.
-- Aditivo (columnas nuevas, todas opcionales). Ejecutar una vez en Supabase > SQL Editor.
-- item.cantidad / item.precio_unitario e item_parte (ítems compartidos) ya existían en el esquema base.

alter table boleta add column if not exists comercio        text;
alter table boleta add column if not exists fecha_emision   date;
alter table boleta add column if not exists tipo_documento  text
  check (tipo_documento in ('boleta','precuenta','voucher','otro'));
alter table boleta add column if not exists proveedor_ia    text;      -- gemini | anthropic | mock
alter table boleta add column if not exists modelo_ia       text;
alter table boleta add column if not exists latencia_ms     integer check (latencia_ms >= 0);
alter table boleta add column if not exists advertencias    jsonb not null default '[]'::jsonb;

alter table solicitud_cobro add column if not exists propina_modo text not null default 'ninguna'
  check (propina_modo in ('ninguna','igual','proporcional'));

create index if not exists item_parte_parte_idx on item_parte (parte_id);
