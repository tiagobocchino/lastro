-- Lastro · 0017: resumo e alertas por e-mail (card LST-66).
-- A preferência é de cada usuário: a RLS só deixa ele ler e mudar a própria linha. Sem linha, vale o padrão
-- (admin e gestor: semanal e alertas; o resto desligado, em lastro/emails.py). O agendador e o link de descadastro
-- usam a conexão do dono. O registro de envios é interno: contador global da cota da Brevo e trava contra repetição.
create table if not exists preferencias_email (
  tenant_id text not null references tenants (id),
  email text not null,
  resumo text not null check (resumo in ('nenhum', 'diario', 'semanal')),
  alertas boolean not null,
  atualizado_em timestamptz not null default now(),
  primary key (tenant_id, email)
);
alter table preferencias_email enable row level security;
create policy preferencias_email_le on preferencias_email for select
  using (tenant_id = meu_tenant() and email = meu_email());
create policy preferencias_email_cria on preferencias_email for insert
  with check (tenant_id = meu_tenant() and email = meu_email());
create policy preferencias_email_muda on preferencias_email for update
  using (tenant_id = meu_tenant() and email = meu_email()) with check (tenant_id = meu_tenant() and email = meu_email());
revoke all on preferencias_email from anon, authenticated;
grant select, insert, update on preferencias_email to authenticated;

create table if not exists interno.envios_email (
  id bigint generated always as identity primary key,
  envio text not null,
  dia date not null,
  em timestamptz not null default now(),
  tenant_id text not null,
  email text not null,
  tipo text not null check (tipo in ('resumo', 'alerta')),
  chave text not null,
  status text not null check (status in ('enviado', 'cota', 'falhou'))
);
create index if not exists envios_email_dia on interno.envios_email (dia, status);
create index if not exists envios_email_chave on interno.envios_email (tenant_id, email, chave);
revoke all on interno.envios_email from anon, authenticated;
