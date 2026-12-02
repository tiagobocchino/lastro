-- Lastro · 0018: CRM e vendas (card LST-67, grill de 02/12).
-- O operador vê e mexe só no que tem o e-mail dele como responsável; admin e gestor veem a empresa.
-- A configuração (etapas, campos, motivos) é lida por todos do CRM e mudada só por admin e gestor.
-- Datas de calendário em texto ISO (previsao, prazo); instantes em epoch (double), como o SQLite local.
create or replace function public.crm_equipe() returns boolean
language sql stable set search_path = '' as $$ select public.meu_papel() in ('admin', 'gestor') $$;
create or replace function public.crm_usa() returns boolean
language sql stable set search_path = '' as $$ select public.meu_papel() in ('admin', 'gestor', 'operador') $$;

create table if not exists crm_etapas (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  nome text not null,
  ordem integer not null,
  tipo text not null check (tipo in ('aberta', 'ganho', 'perdido'))
);
create table if not exists crm_motivos (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  nome text not null,
  ativo boolean not null default true
);
create table if not exists crm_campos (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  entidade text not null check (entidade in ('cliente', 'oportunidade')),
  nome text not null,
  tipo text not null check (tipo in ('texto', 'numero', 'data', 'lista')),
  opcoes text not null default '[]',
  ativo boolean not null default true
);
create table if not exists crm_clientes (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  nome text not null,
  documento text,
  email text,
  telefone text,
  responsavel text not null,
  campos text not null default '{}',
  criado_em double precision not null,
  criado_por text not null
);
create table if not exists crm_contatos (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  cliente_id bigint not null references crm_clientes (id),
  nome text not null,
  email text,
  telefone text,
  cargo text
);
create table if not exists crm_oportunidades (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  cliente_id bigint not null references crm_clientes (id),
  titulo text not null,
  valor double precision not null default 0,
  etapa_id bigint not null references crm_etapas (id),
  responsavel text not null,
  previsao text,
  status text not null check (status in ('aberta', 'ganha', 'perdida')),
  motivo_id bigint references crm_motivos (id),
  motivo_obs text,
  fechada_em double precision,
  campos text not null default '{}',
  criado_em double precision not null
);
create table if not exists crm_atividades (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  tipo text not null check (tipo in ('ligacao', 'reuniao', 'tarefa')),
  descricao text not null,
  prazo text not null,
  cliente_id bigint not null references crm_clientes (id),
  oportunidade_id bigint references crm_oportunidades (id),
  responsavel text not null,
  feita boolean not null default false,
  feita_em double precision,
  criado_em double precision not null
);
create index if not exists crm_clientes_tenant on crm_clientes (tenant_id, responsavel);
create index if not exists crm_oportunidades_tenant on crm_oportunidades (tenant_id, status, responsavel);
create index if not exists crm_atividades_tenant on crm_atividades (tenant_id, responsavel, feita, prazo);
create index if not exists crm_contatos_cliente on crm_contatos (tenant_id, cliente_id);

alter table crm_etapas enable row level security;
alter table crm_motivos enable row level security;
alter table crm_campos enable row level security;
alter table crm_clientes enable row level security;
alter table crm_contatos enable row level security;
alter table crm_oportunidades enable row level security;
alter table crm_atividades enable row level security;

-- configuração
create policy crm_etapas_le on crm_etapas for select using (tenant_id = meu_tenant() and crm_usa());
create policy crm_etapas_grava on crm_etapas for all using (tenant_id = meu_tenant() and crm_equipe()) with check (tenant_id = meu_tenant() and crm_equipe());
create policy crm_motivos_le on crm_motivos for select using (tenant_id = meu_tenant() and crm_usa());
create policy crm_motivos_grava on crm_motivos for all using (tenant_id = meu_tenant() and crm_equipe()) with check (tenant_id = meu_tenant() and crm_equipe());
create policy crm_campos_le on crm_campos for select using (tenant_id = meu_tenant() and crm_usa());
create policy crm_campos_grava on crm_campos for all using (tenant_id = meu_tenant() and crm_equipe()) with check (tenant_id = meu_tenant() and crm_equipe());

-- registros com dono: a equipe vê tudo, o operador só o que é dele (e não passa para outro)
create policy crm_clientes_dono on crm_clientes for all
  using (tenant_id = meu_tenant() and crm_usa() and (crm_equipe() or responsavel = meu_email()))
  with check (tenant_id = meu_tenant() and crm_usa() and (crm_equipe() or responsavel = meu_email()));
create policy crm_oportunidades_dono on crm_oportunidades for all
  using (tenant_id = meu_tenant() and crm_usa() and (crm_equipe() or responsavel = meu_email()))
  with check (tenant_id = meu_tenant() and crm_usa() and (crm_equipe() or responsavel = meu_email()));
create policy crm_atividades_dono on crm_atividades for all
  using (tenant_id = meu_tenant() and crm_usa() and (crm_equipe() or responsavel = meu_email()))
  with check (tenant_id = meu_tenant() and crm_usa() and (crm_equipe() or responsavel = meu_email()));
-- contato segue o cliente: a subconsulta passa pela RLS de crm_clientes
create policy crm_contatos_cliente on crm_contatos for all
  using (tenant_id = meu_tenant() and exists (select 1 from crm_clientes c where c.id = cliente_id))
  with check (tenant_id = meu_tenant() and exists (select 1 from crm_clientes c where c.id = cliente_id));

-- A cota conta a empresa inteira, inclusive o que o operador não vê.
create or replace function public.crm_uso() returns table (clientes bigint, oportunidades bigint)
language sql stable security definer set search_path = '' as $$
  select (select count(*) from public.crm_clientes where tenant_id = public.meu_tenant()),
         (select count(*) from public.crm_oportunidades where tenant_id = public.meu_tenant() and status = 'aberta') $$;
revoke all on function public.crm_uso() from public, anon;
grant execute on function public.crm_uso() to authenticated;

revoke all on crm_etapas, crm_motivos, crm_campos, crm_clientes, crm_contatos, crm_oportunidades, crm_atividades from anon, authenticated;
grant select, insert, update, delete on crm_etapas, crm_motivos, crm_campos, crm_clientes, crm_contatos, crm_oportunidades, crm_atividades to authenticated;
grant usage on all sequences in schema public to authenticated;

-- Indicadores prontos do CRM (origem 'crm'): têm fonte (o instantâneo do CRM), não análise; gestor também ativa.
alter table indicadores drop constraint if exists indicadores_origem_check;
alter table indicadores add constraint indicadores_origem_check check (origem in ('analise', 'modelo', 'livre', 'crm'));
alter table indicadores drop constraint if exists indicadores_tem_origem;
alter table indicadores add constraint indicadores_tem_origem
  check ((origem in ('livre', 'crm') and fonte_id is not null) or (origem not in ('livre', 'crm') and demanda_id is not null));
