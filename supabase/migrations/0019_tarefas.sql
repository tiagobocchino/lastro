-- Lastro · 0019: tarefas e ações (card LST-68, grill de 02/12).
-- Admin e gestor veem e mexem em todas as tarefas da empresa; os demais só nas que têm o e-mail deles como responsável.
-- Quem cria tarefa (admin, gestor, operador, analista) é conferido na API; a RLS garante que ninguém de fora da
-- equipe grave tarefa no nome de outra pessoa. Ninguém apaga: cancelada fica no histórico.
create or replace function public.tarefas_equipe() returns boolean
language sql stable set search_path = '' as $$ select public.meu_papel() in ('admin', 'gestor') $$;

create table if not exists tarefas (
  id bigint generated always as identity primary key,
  tenant_id text not null references tenants (id),
  titulo text not null,
  descricao text,
  responsavel text not null,
  prazo text not null,
  situacao text not null check (situacao in ('a_fazer', 'fazendo', 'feita', 'cancelada')),
  origem text not null default 'manual' check (origem in ('manual', 'indicador', 'analise', 'crm_cliente', 'crm_oportunidade')),
  origem_id bigint,
  origem_rotulo text,
  recorrencia text check (recorrencia in ('semanal', 'mensal')),
  criado_por text not null,
  criado_em double precision not null,
  concluida_em double precision
);
create index if not exists tarefas_resp on tarefas (tenant_id, responsavel, situacao, prazo);

alter table tarefas enable row level security;
create policy tarefas_le on tarefas for select
  using (tenant_id = meu_tenant() and (tarefas_equipe() or responsavel = meu_email()));
create policy tarefas_cria on tarefas for insert
  with check (tenant_id = meu_tenant() and (tarefas_equipe() or responsavel = meu_email()));
create policy tarefas_muda on tarefas for update
  using (tenant_id = meu_tenant() and (tarefas_equipe() or responsavel = meu_email()))
  with check (tenant_id = meu_tenant() and (tarefas_equipe() or responsavel = meu_email()));

-- A cota conta a empresa inteira, inclusive o que o usuário não vê.
create or replace function public.tarefas_uso() returns table (abertas bigint)
language sql stable security definer set search_path = '' as $$
  select count(*) from public.tarefas where tenant_id = public.meu_tenant() and situacao in ('a_fazer', 'fazendo') $$;
revoke all on function public.tarefas_uso() from public, anon;
grant execute on function public.tarefas_uso() to authenticated;

revoke all on tarefas from anon, authenticated;
grant select, insert, update on tarefas to authenticated;
grant usage on all sequences in schema public to authenticated;
