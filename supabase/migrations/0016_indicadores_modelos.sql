-- Lastro · 0016: indicadores de modelo de setor e de configuração livre (card LST-65, ADR 0012 item 6).
-- origem: 'analise' (LST-64), 'modelo' (nasce da análise aberta por um modelo) ou 'livre' (montado pelo admin direto
-- sobre a fonte crua, com aviso de risco aceito e registrado no rastro). O indicador livre não tem análise; tem fonte.
alter table indicadores alter column demanda_id drop not null;
alter table indicadores add column if not exists origem text not null default 'analise'
  check (origem in ('analise', 'modelo', 'livre'));
alter table indicadores add column if not exists fonte_id bigint references fontes (id);
alter table indicadores drop constraint if exists indicadores_tem_origem;
alter table indicadores add constraint indicadores_tem_origem
  check ((origem = 'livre' and fonte_id is not null) or (origem <> 'livre' and demanda_id is not null));
-- Configuração livre só pelo admin (grill de 01/12): os outros papéis que gerenciam indicadores não criam livre.
drop policy if exists indicadores_cria on indicadores;
create policy indicadores_cria on indicadores for insert
  with check (tenant_id = meu_tenant() and meu_papel() in ('admin', 'gestor', 'analista')
              and (origem <> 'livre' or meu_papel() = 'admin'));
