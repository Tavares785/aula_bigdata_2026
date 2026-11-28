# Evidências — Lab Aula 07 (Machine Learning com Spark MLlib na AWS)

> Prints salvos nesta pasta. O ID da conta AWS e o UserId foram mascarados
> (tarja cinza); nenhuma credencial (Access Key, Secret, Session Token) aparece.

## 1. Identificação

- **Nome:** Eloísa
- **RA:** 2325096
- **Branch:** aula-07-aws-2325096
- **Data:** 2026-11-28

---

## 2. Identidade AWS ativa

**Comando:**
```bash
aws sts get-caller-identity
```

Saída:
```text
{
    "UserId": "[mascarado]",
    "Account": "[mascarado]",
    "Arn": "arn:aws:sts::[mascarado]:assumed-role/voclabs/[mascarado]"
}
```

Print:

![identidade AWS](01-identity.png)

---

## 3. `terraform apply` concluído

**Onde:** `cd aws-lab/infra && terraform apply`

Saída (trecho final):
```text
terraform_data.bucket: Creation complete after 8s [id=0bd42329-2187-8f2a-ff27-5718f5a60ad8]
aws_glue_job.ml_churn: Creating...
aws_glue_job.ml_churn: Creation complete after 1s [id=job-aula07-ml-churn]

Apply complete! Resources: 2 added, 0 changed, 0 destroyed.

Outputs:

bucket_nome = "lab-aula07-glue-2325096-[mascarado]"
glue_job_nome = "job-aula07-ml-churn"
labrole_arn = "arn:aws:iam::[mascarado]:role/LabRole"
```

Print:

![terraform apply](02-apply.png)

---

## 4. Job com estado SUCCEEDED (Glue)

**Onde:** `cd aws-lab/scripts && ./run_job.sh`

Saída:
```text
$ aws glue start-job-run --job-name job-aula07-ml-churn ...
RUN_ID = jr_6d5ea93fdbfeef80aff1a85b5fe2a924235c26e6ba7c26ae322579440600ddff
Aguardando o job terminar (estados: STARTING -> RUNNING -> SUCCEEDED/FAILED)...
estado: RUNNING
estado: RUNNING
estado: RUNNING
estado: RUNNING
estado: RUNNING
estado: RUNNING
estado: SUCCEEDED
Job concluido com SUCESSO.
Veja o resultado com: ./ver_resultado.sh
```

Print:

![job success](03-job-success.png)

---

## 5. Resultado (métricas + amostra de previsões)

**Onde:** `cd aws-lab/scripts && ./ver_resultado.sh`

Métricas:
```text
metrica,valor
accuracy,1.0
areaUnderROC,1.0
```

Amostra de previsões (features, label, prediction):
```text
meses_ativo,gasto_mensal,chamados_suporte,atraso_pagamento,label,prediction
2,41.0,8,1,1,1.0
3,30.0,5,1,1,1.0
3,35.0,6,1,1,1.0
3,39.0,6,0,1,1.0
5,60.0,4,1,1,1.0
5,62.0,5,1,1,1.0
6,70.0,5,1,1,1.0
29,105.0,2,0,0,0.0
32,125.0,2,0,0,0.0
35,140.0,0,0,0,0.0
36,120.0,0,0,0,0.0
41,175.0,1,0,0,0.0
42,180.0,0,0,0,0.0
44,190.0,0,0,0,0.0
46,195.0,0,0,0,0.0
48,210.0,1,0,0,0.0
50,230.0,0,0,0,0.0
60,300.0,1,0,0,0.0
```

Print:

![resultado ML](04-resultado.png)

---

## 6. Interpretação (2–3 frases)

> A `LogisticRegression`, treinada no split 70/30 (`randomSplit` com `seed=42`,
> que é aproximado: dos 40 clientes, 18 caíram no teste), acertou todos os 18
> clientes de teste (`accuracy` = 1,0 e `areaUnderROC` = 1,0): os clientes que deram churn têm poucos meses ativos
> (2–6), gasto mensal baixo, muitos chamados ao suporte (4–8) e, em geral,
> atraso no pagamento, enquanto os que ficaram têm 29–60 meses, gasto alto e
> 0–2 chamados. O desempenho perfeito mostra que, nesta base pequena e
> sintética, as quatro features separam as classes com folga; em dados reais
> isso não seria esperado, e seria preciso validar com mais dados (por exemplo,
> validação cruzada) antes de usar o modelo.

---

## 7. Logs do driver (opcional / bônus)

Log do driver no CloudWatch (grupo `/aws-glue/jobs/output`, stream do
`RUN_ID` acima), lido pela AWS CLI:

```bash
aws logs get-log-events --log-group-name /aws-glue/jobs/output \
  --log-stream-name jr_6d5ea93fdbfeef80aff1a85b5fe2a924235c26e6ba7c26ae322579440600ddff \
  --query 'events[].message' --output text | tr '\t' '\n' | grep -i -A8 "metric"
```

```text
=== Metricas (churn) ===
accuracy,1.0000
areaUnderROC,1.0000

Resultado gravado em: s3://lab-aula07-glue-2325096-[mascarado]/output/metrics e s3://lab-aula07-glue-2325096-[mascarado]/output/predictions
```

Print:

![logs do driver](05-driver-log.png)

---

## 8. Limpeza (`terraform destroy`)

**Onde:** `cd aws-lab/infra && terraform destroy`

Saída (trecho final):
```text
aws_glue_job.ml_churn: Destruction complete after 1s
terraform_data.bucket: Destroying... [id=0bd42329-2187-8f2a-ff27-5718f5a60ad8]
terraform_data.bucket (local-exec): remove_bucket: lab-aula07-glue-2325096-[mascarado]
terraform_data.bucket: Destruction complete after 5s

Destroy complete! Resources: 2 destroyed.
```

Print:

![terraform destroy](06-destroy.png)

---

## Checklist de conferência

- [x] 1. Identificação preenchida (Nome, RA, Branch, Data)
- [x] 2. Identidade AWS ativa (`aws sts get-caller-identity`)
- [x] 3. `terraform apply` concluído ("Apply complete!" + outputs)
- [x] 4. Job com estado `SUCCEEDED` (Glue) (+ `JobRunId`/`RUN_ID`)
- [x] 5. Resultado: métricas (`accuracy`, `areaUnderROC`) + amostra de previsões
- [x] 6. Interpretação das métricas (2–3 frases)
- [x] 7. Logs do driver no CloudWatch (opcional / bônus)
- [x] 8. Limpeza com `terraform destroy` ("Destroy complete!")
