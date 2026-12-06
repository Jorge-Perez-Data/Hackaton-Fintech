-- Contactos: personas con las que un receptor divide cuentas.
-- Ejecutar una vez en Supabase (SQL Editor) sobre el esquema base.

create table if not exists contacto (
  id                    bigint generated always as identity primary key,
  receptor_id           bigint not null references receptor(id) on delete cascade,
  nombre                text not null,
  telefono              text,                                   -- +569XXXXXXXX
  email                 text,
  receptor_vinculado_id bigint references receptor(id) on delete set null, -- si también usa la app
  favorito              boolean not null default false,
  creado_en             timestamptz not null default now(),
  constraint contacto_telefono_o_email_chk check (telefono is not null or email is not null),
  constraint contacto_receptor_telefono_key unique (receptor_id, telefono)
);

create index if not exists contacto_receptor_idx on contacto (receptor_id, nombre);

-- Cada parte de un cobro dividido puede apuntar al contacto que debe pagarla
alter table parte add column if not exists contacto_id bigint references contacto(id) on delete set null;
create index if not exists parte_contacto_idx on parte (contacto_id);

alter table contacto enable row level security;
