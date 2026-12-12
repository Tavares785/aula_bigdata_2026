# Evidências — Aula 14 (Visualização e Conclusão) — RA 4023575

Sessão AWS Academy Learner Lab de 2026-12-12 (conta 208024680037, função
`assumed-role/voclabs`). Evidências em texto capturadas do terminal.

| # | Item | Arquivo | Status |
|---|---|---|---|
| 1 | Identidade AWS ativa | `01-identidade-aws.txt` | OK |
| 2 | `terraform apply` concluído (8 recursos + outputs) | `02-terraform-apply.txt` | OK |
| 3 | Consulta/views gold no Athena | `03-athena-views.txt` | preencher após rodar os CREATE VIEW |
| 4 | Dashboard Superset com filtro nativo | print a anexar nesta pasta | pendente |
| 5 | `terraform destroy` concluído | `05-terraform-destroy.txt` | preencher ao encerrar |

Ambiente: bucket `aula14-4023575-emilly-0212`, workgroup
`wg-aula14-4023575-emilly-0212`, banco Glue `mercadofacil_aula14`, Superset em
`http://3.91.6.45:8088` (usuário `admin`). Views criadas conforme
`aws-lab/sql/03_views_atividade.sql` (6 exigidas + bônus `vw_segmento_ticket`).
