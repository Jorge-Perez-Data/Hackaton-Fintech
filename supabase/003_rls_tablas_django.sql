-- Bloquea la API pública de Supabase (anon/authenticated) sobre las tablas que crea Django.
-- Django se conecta como "postgres", que ignora RLS, así que la app no se ve afectada.
-- Volver a ejecutar después de cada "migrate" que cree tablas nuevas.
do $$
declare t text;
begin
  for t in
    select tablename from pg_tables
    where schemaname = 'public' and (tablename like 'auth\_%' or tablename like 'django\_%' or tablename like 'cobros\_%' or tablename like 'cuentas\_%')
  loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;
