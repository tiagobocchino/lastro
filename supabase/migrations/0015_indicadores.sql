-- Lastro · 0015: indicadores com metas e alertas (card LST-64, ADR 0012).
-- O indicador nasce de uma análise aprovada; cada recálculo vira uma linha de histórico (o passado não muda).
create table if not exists indicadores (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  nome text not null,
  demanda_id bigint not null references demandas (id),
  medida jsonb not null,
  periodo text not null check (periodo in ('mes', 'total')),
  meta double precision,
  sentido text not null default 'maior' check (sentido in ('maior', 'menor')),
  ativo boolean not null default true,
  criado_por text not null,
  criado_em timestamptz not null default now()
);
create table if not exists indicador_valores (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  indicador_id bigint not null references indicadores (id),
  em timestamptz not null default now(),
  valor double precision,
  anterior double precision,
  variacao double precision,
  ate date,
  rotulo text not null default '',
  alertas jsonb not null default '[]'
);
alter table indicadores enable row level security;
alter table indicador_valores enable row level security;
create policy indicadores_le on indicadores for select using (tenant_id = meu_tenant());
create policy indicadores_cria on indicadores for insert
  with check (tenant_id = meu_tenant() and meu_papel() in ('admin', 'gestor', 'analista'));
create policy indicadores_muda on indicadores for update
  using (tenant_id = meu_tenant() and meu_papel() in ('admin', 'gestor', 'analista')) with check (tenant_id = meu_tenant());
create policy indicador_valores_le on indicador_valores for select using (tenant_id = meu_tenant());
-- O recálculo grava em nome de quem pediu ou do agendador (claims de admin do tenant da carga). Ninguém apaga histórico.
create policy indicador_valores_grava on indicador_valores for insert with check (tenant_id = meu_tenant());
create index if not exists indicadores_tenant on indicadores (tenant_id);
create index if not exists indicador_valores_ind on indicador_valores (tenant_id, indicador_id, em desc);
revoke all on indicadores, indicador_valores from anon, authenticated;
grant select, insert, update on indicadores to authenticated;
grant select, insert on indicador_valores to authenticated;
grant usage on all sequences in schema public to authenticated;
