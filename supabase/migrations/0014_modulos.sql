-- Lastro · 0014: plataforma modular (ADR 0012, card LST-61).
-- Papéis novos (gestor, analista, operador), análises abertas também por gestor e analista,
-- e os módulos ligados por empresa. Sem linha em tenant_modulos, vale o padrão do catálogo (lastro/modulos.py).

alter table usuarios drop constraint if exists usuarios_papel_check;
alter table usuarios add constraint usuarios_papel_check
  check (papel in ('admin', 'gestor', 'analista', 'revisor', 'demandante', 'operador', 'leitor'));

drop policy if exists demandas_abre on demandas;
create policy demandas_abre on demandas for insert
  with check (tenant_id = meu_tenant() and meu_papel() in ('admin', 'gestor', 'analista', 'demandante') and autor = meu_email());

drop policy if exists demandas_atualiza on demandas;
create policy demandas_atualiza on demandas for update
  using (tenant_id = meu_tenant() and meu_papel() in ('admin', 'gestor', 'analista', 'demandante', 'revisor'))
  with check (tenant_id = meu_tenant());

create table if not exists tenant_modulos (
  tenant_id text not null references tenants (id),
  modulo text not null,
  ligado boolean not null,
  atualizado_em timestamptz not null default now(),
  atualizado_por text not null,
  primary key (tenant_id, modulo)
);
alter table tenant_modulos enable row level security;
create policy tenant_modulos_le on tenant_modulos for select using (tenant_id = meu_tenant());
create policy tenant_modulos_admin_cria on tenant_modulos for insert
  with check (tenant_id = meu_tenant() and meu_papel() = 'admin');
create policy tenant_modulos_admin_muda on tenant_modulos for update
  using (tenant_id = meu_tenant() and meu_papel() = 'admin') with check (tenant_id = meu_tenant());
revoke all on tenant_modulos from anon, authenticated;
grant select, insert, update on tenant_modulos to authenticated;
