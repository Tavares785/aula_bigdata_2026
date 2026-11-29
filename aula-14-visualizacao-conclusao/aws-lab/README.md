# aws-lab - Aula 14

Infra (Terraform), dados e SQL da atividade. O roteiro completo está no
[README da aula](../README.md).

```
infra/     Terraform pronto: S3 + Glue Catalog + Athena + (opcional) EC2 com Superset
data/      pedidos_mercadofacil_tratado.csv (10.000 linhas), chuva_diaria.csv, feriados.csv e gerar_dados.py (professor)
sql/       01 validar, 02 views prontas, 03 views que o grupo cria
scripts/   buscar_apis.py (Open-Meteo e BrasilAPI), dashboard_local.py (Plano B, sem AWS)
```

## Painel local

O [HTML da entrega](../evidencias/mercadofacil.html) abre diretamente no
navegador e funciona offline. Para regenerá-lo a partir dos CSVs e das views,
execute `python aws-lab/scripts/dashboard_local.py --abrir` na pasta da Aula 14.
O gerador usa apenas a biblioteca padrão do Python. Os filtros **Região** e
**Canal** atualizam todos os gráficos, e **Período da série** amplia novembro
ou dezembro na linha diária.

## Publicação na AWS

No Windows, com Terraform, AWS CLI, Git Bash e a sessão do Learner Lab
configurados, execute da pasta `aws-lab`:

```powershell
.\scripts\publicar_aws.ps1
```

O script aceita `-TerraformExe caminho\terraform.exe` e `-PerfilAws nome`.
Ele autentica no STS antes de criar recursos. Na primeira execução, se não
houver `infra/terraform.tfvars`, ele salva os parâmetros em
`infra/aula14.auto.tfvars.json`, incluindo a senha do usuário `admin`.
Esse arquivo é ignorado pelo Git. O acesso à EC2 fica restrito ao IPv4
público detectado na configuração inicial.

O Terraform envia os CSVs ao **S3**, registra as tabelas no **Glue**, cria
o workgroup do **Athena** e inicia uma **EC2** com o Superset. O bootstrap
da EC2 executa os arquivos SQL de views, confere os 10.000 itens pelo Athena
e publica o dashboard com sete gráficos, quatro indicadores e filtros de
região e canal. As métricas são calculadas no Athena sobre o recorte
selecionado. O SQL `04_painel_superset.sql` mantém uma linha por item para
permitir a filtragem antes da agregação.

Use a URL impressa pelo script ou obtenha-a com
`terraform -chdir=infra output -raw superset_dashboard_url`. Se o
dashboard ainda estiver indisponível, consulte
`/var/log/superset-setup.log` na EC2. A mensagem `SUPERSET PRONTO`
confirma que a carga e a publicação terminaram. Após a apresentação, siga
a missão de encerramento do [roteiro](../README.md).

Nota para o professor: `data/gerar_dados.py` regera o CSV de forma
determinística (semente fixa). O atraso nele depende da chuva real do destino e de feriados (efeito planejado: atraso médio de ~0,5 dia sem chuva a ~1,9 dia com chuva acima de 40 mm; o Norte soma chuva e região, então vale discutir causa x correlação). O gabarito das views está em
`lab-professor/aula-14-visualizacao-conclusao/gabarito/atividade/`.
