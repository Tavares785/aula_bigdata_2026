param(
    [string]$TerraformExe = 'terraform',
    [string]$PerfilAws
)

$ErrorActionPreference = 'Stop'

function Confirmar-Codigo([string]$Etapa) {
    if ($LASTEXITCODE -ne 0) {
        throw "Falha em ${Etapa} (código $LASTEXITCODE)."
    }
}

$awsCli = Get-Command aws.exe -ErrorAction SilentlyContinue
if ($awsCli) {
    $awsExe = $awsCli.Source
} else {
    $awsExe = Join-Path $env:ProgramFiles 'Amazon/AWSCLIV2/aws.exe'
    if (-not (Test-Path -LiteralPath $awsExe)) {
        throw 'AWS CLI não encontrado.'
    }
}
$bash = Join-Path $env:ProgramFiles 'Git/bin/bash.exe'
if (-not (Test-Path -LiteralPath $bash)) {
    throw 'Git Bash não encontrado. Ele executa os provisionadores do bucket no Windows.'
}

$terraform = (Get-Command $TerraformExe -ErrorAction Stop).Source
$infra = Join-Path $PSScriptRoot '../infra'
$infra = (Resolve-Path -LiteralPath $infra).Path
$env:Path = "$(Split-Path $awsExe);$env:Path"
$env:AWS_PAGER = ''
$env:AWS_EC2_METADATA_DISABLED = 'true'
$env:TF_VAR_local_bash = $bash
$env:MSYS2_ARG_CONV_EXCL = '*'
if ($PerfilAws) {
    $env:AWS_PROFILE = $PerfilAws
}

$regiao = 'us-east-1'
& $awsExe sts get-caller-identity --region $regiao --query Account --output text --no-cli-pager | Out-Null
Confirmar-Codigo 'autenticação no Learner Lab'

$vars = Join-Path $infra 'aula14.auto.tfvars.json'
$varsManual = Join-Path $infra 'terraform.tfvars'
if (-not (Test-Path -LiteralPath $vars) -and -not (Test-Path -LiteralPath $varsManual)) {
    $ip = (Invoke-RestMethod 'https://checkip.amazonaws.com' -TimeoutSec 10).Trim()
    $ipValido = [System.Net.IPAddress]::Parse($ip)
    if ($ipValido.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
        throw 'Não foi possível obter o endereço IPv4 para o acesso ao Superset.'
    }
    $sufixo = [guid]::NewGuid().ToString('N').Substring(0, 16)
    $config = @{
        bucket_nome = "mercadofacil-aula14-$sufixo"
        glue_database = "mercadofacil_aula14_$sufixo"
        meu_ip_cidr = "$ip/32"
        superset_senha = [guid]::NewGuid().ToString('N')
        criar_superset = $true
    }
    [System.IO.File]::WriteAllText($vars, ($config | ConvertTo-Json), [System.Text.UTF8Encoding]::new($false))
}

& $terraform "-chdir=$infra" init -input=false -no-color
Confirmar-Codigo 'terraform init'
$plano = Join-Path $infra 'aula14.tfplan'
& $terraform "-chdir=$infra" plan -input=false -no-color "-out=$plano"
Confirmar-Codigo 'terraform plan'
try {
    $json = & $terraform "-chdir=$infra" show -json $plano
    Confirmar-Codigo 'leitura do plano'
    $mudancas = ($json | ConvertFrom-Json).resource_changes
    if ($mudancas | Where-Object { $_.change.actions -contains 'delete' }) {
        throw 'O plano inclui remoção ou substituição de recursos existentes. Revise o plano antes de aplicar.'
    }
    & $terraform "-chdir=$infra" apply -input=false -no-color $plano
    Confirmar-Codigo 'terraform apply'
} finally {
    if (Test-Path -LiteralPath $plano) {
        Remove-Item -LiteralPath $plano
    }
}

$url = & $terraform "-chdir=$infra" output -raw superset_dashboard_url
Confirmar-Codigo 'leitura da URL do painel'
Write-Output "URL do painel: $url"
Write-Output 'O Superset publica as views e o dashboard durante a inicialização da EC2.'
