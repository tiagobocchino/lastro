-- Lastro · 0020: Financeiro (card LST-69, grill de 02/12).
-- Admin e gestor veem e lançam; os demais papéis não leem nada do Financeiro. Só o admin muda a configuração
-- (saldo, origem Lastro ou ERP), as categorias e o fechamento do mês. Contas não se apagam: cancelada fica no histórico.
create or replace function public.fin_ve() returns boolean
language sql stable set search_path = '' as $$ select public.meu_papel() in ('admin', 'gestor') $$;
create or replace function public.fin_admin() returns boolean
language sql stable set search_path = '' as $$ select public.meu_papel() = 'admin' $$;

create table if not exists fin_config (
  tenant_id text primary key references tenants (id),
  saldo_inicial double precision not null default 0,
  saldo_data text,
  origem text not null default 'lastro' check (origem in ('lastro', 'erp')),
  erp text,          -- JSON (texto: o mesmo SQL serve ao SQLite)
  plano text,
  atualizado_em double precision not null
);

create table if not exists fin_categorias (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  nome text not null,
  grupo_dre text not null check (grupo_dre in ('receita_bruta', 'impostos', 'custos', 'despesas', 'financeiras')),
  ativa boolean not null default true
);

create table if not exists fin_contas (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  tipo text not null check (tipo in ('pagar', 'receber')),
  descricao text not null,
  parceiro text,
  categoria_id bigint references fin_categorias (id),
  vencimento text not null,
  valor double precision not null check (valor > 0),
  situacao text not null check (situacao in ('aberta', 'quitada', 'cancelada')),
  pago_em text,
  valor_pago double precision,
  grupo text,
  parcela text,
  criado_por text not null,
  criado_em double precision not null
);
create index if not exists fin_contas_venc on fin_contas (tenant_id, vencimento);

create table if not exists fin_fechamentos (
  tenant_id text not null references tenants (id),
  mes text not null,
  retrato text not null,  -- JSON
  fechado boolean not null default true,
  fechado_por text not null,
  fechado_em double precision not null,
  primary key (tenant_id, mes)
);

alter table fin_config enable row level security;
alter table fin_categorias enable row level security;
alter table fin_contas enable row level security;
alter table fin_fechamentos enable row level security;

create policy fin_config_le on fin_config for select using (tenant_id = meu_tenant() and fin_ve());
create policy fin_config_cria on fin_config for insert with check (tenant_id = meu_tenant() and fin_admin());
create policy fin_config_muda on fin_config for update
  using (tenant_id = meu_tenant() and fin_admin()) with check (tenant_id = meu_tenant() and fin_admin());

create policy fin_categorias_le on fin_categorias for select using (tenant_id = meu_tenant() and fin_ve());
create policy fin_categorias_cria on fin_categorias for insert with check (tenant_id = meu_tenant() and fin_admin());
create policy fin_categorias_muda on fin_categorias for update
  using (tenant_id = meu_tenant() and fin_admin()) with check (tenant_id = meu_tenant() and fin_admin());

create policy fin_contas_le on fin_contas for select using (tenant_id = meu_tenant() and fin_ve());
create policy fin_contas_cria on fin_contas for insert with check (tenant_id = meu_tenant() and fin_ve());
create policy fin_contas_muda on fin_contas for update
  using (tenant_id = meu_tenant() and fin_ve()) with check (tenant_id = meu_tenant() and fin_ve());

create policy fin_fechamentos_le on fin_fechamentos for select using (tenant_id = meu_tenant() and fin_ve());
create policy fin_fechamentos_cria on fin_fechamentos for insert with check (tenant_id = meu_tenant() and fin_admin());
create policy fin_fechamentos_muda on fin_fechamentos for update
  using (tenant_id = meu_tenant() and fin_admin()) with check (tenant_id = meu_tenant() and fin_admin());

-- A cota conta os lançamentos criados no mês (horário de Brasília) na empresa inteira.
create or replace function public.fin_uso() returns table (n bigint)
language sql stable security definer set search_path = '' as $$
  select count(*) from public.fin_contas where tenant_id = public.meu_tenant()
    and criado_em >= extract(epoch from date_trunc('month', now() at time zone 'America/Sao_Paulo') at time zone 'America/Sao_Paulo') $$;
revoke all on function public.fin_uso() from public, anon;
grant execute on function public.fin_uso() to authenticated;

revoke all on fin_config, fin_categorias, fin_contas, fin_fechamentos from anon, authenticated;
grant select, insert, update on fin_config, fin_categorias, fin_contas, fin_fechamentos to authenticated;
grant usage on all sequences in schema public to authenticated;

-- Indicadores prontos do Financeiro (origem 'financeiro'): têm fonte (o instantâneo do Financeiro), não análise.
alter table indicadores drop constraint if exists indicadores_origem_check;
alter table indicadores add constraint indicadores_origem_check check (origem in ('analise', 'modelo', 'livre', 'crm', 'financeiro'));
alter table indicadores drop constraint if exists indicadores_tem_origem;
alter table indicadores add constraint indicadores_tem_origem
  check ((origem in ('livre', 'crm', 'financeiro') and fonte_id is not null) or (origem not in ('livre', 'crm', 'financeiro') and demanda_id is not null));
