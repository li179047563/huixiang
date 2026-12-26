# 回响本地开发入口（Windows PowerShell）
#
# 运行模型：基础设施（PostgreSQL/Redis/RustFS）在 WSL Docker 里，
# 项目本身不依赖 Docker——后端 uv 本机原生跑，B 端/C 端 nvm/node 原生跑。
#
# 常用流程（每个长驻命令开一个终端）：
#   .\dev.ps1 up        # 起基础设施（WSL: docker compose up -d）
#   .\dev.ps1 seed      # 首次/补跑种子（uv run python -m app.seed，后端启动也会自动 seed）
#   .\dev.ps1 backend   # 后端 uv 原生启动 -> http://localhost:8000
#   .\dev.ps1 admin     # B 端后台 -> http://localhost:5173
#   .\dev.ps1 miniapp   # C 端 H5 调试 -> http://localhost:5174
#
# 基础设施命令：up / down / restart / rebuild / logs / sh / db / ps / health / clean
# 原生命令：    backend / worker / seed / admin / miniapp
# 全 Docker：   app（docker compose --profile app up -d --build）
#
# WSL 发行版默认 Ubuntu-22.04，可用环境变量 HUIXIANG_WSL_DISTRO 覆盖。
# 项目路径自动取本脚本所在目录（如 D:\project\AI\HuiXiang\huixiang
# -> WSL /mnt/d/project/AI/HuiXiang/huixiang），换目录克隆也能用。

[CmdletBinding()]
param(
    [Parameter(Position = 0)][string]$Command = "help",
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
if (-not $Root) { $Root = (Get-Location).Path }
if (-not $Rest) { $Rest = @() }
$Distro = if ($env:HUIXIANG_WSL_DISTRO) { $env:HUIXIANG_WSL_DISTRO } else { "Ubuntu-22.04" }

function ConvertTo-WslPath([string]$Path) {
    if ($Path -match '^([A-Za-z]):\\(.*)$') {
        $drive = $Matches[1].ToLower()
        $rest = $Matches[2] -replace '\\', '/'
        return "/mnt/$drive/$rest"
    }
    return ($Path -replace '\\', '/')
}
$WslRoot = ConvertTo-WslPath $Root

function Invoke-Compose {
    param([string]$ArgsLine, [switch]$AllowFail)
    $cmd = "cd '$WslRoot' && docker compose $ArgsLine"
    & wsl.exe -d $Distro -- bash -lc $cmd
    $script:ComposeExit = $LASTEXITCODE
    if ($script:ComposeExit -ne 0 -and -not $AllowFail) {
        throw "docker compose $ArgsLine 执行失败（exit $script:ComposeExit），请确认 WSL($Distro) 内 Docker 已启动"
    }
}

function Ensure-LocalFiles {
    # 首次运行：.env 不存在则从示例复制；数据目录提前建好，
    # 避免 Docker 以 root 身份创建 bind mount 目录带来权限问题。
    $envFile = Join-Path $Root ".env"
    $envExample = Join-Path $Root ".env.example"
    if (-not (Test-Path $envFile) -and (Test-Path $envExample)) {
        Copy-Item $envExample $envFile
        Write-Host "已从 .env.example 生成 .env（本地默认值，可按需修改）" -ForegroundColor Yellow
    }
    foreach ($d in @("backend\data\postgres", "backend\data\redis", "backend\data\storage")) {
        $p = Join-Path $Root $d
        if (-not (Test-Path $p)) { New-Item -ItemType Directory -Path $p -Force | Out-Null }
    }
}

function Import-DotEnv {
    # 把仓库根 .env 载入当前进程环境，供 uv 原生后端/seed/worker 使用
    # （后端在 backend/ 下运行，读不到根目录 .env，故在此显式注入）。
    $envFile = Join-Path $Root ".env"
    if (-not (Test-Path $envFile)) { return }
    foreach ($line in Get-Content $envFile -Encoding UTF8) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith("#")) { continue }
        $idx = $t.IndexOf("=")
        if ($idx -lt 1) { continue }
        $k = $t.Substring(0, $idx).Trim()
        $v = $t.Substring($idx + 1).Trim().Trim('"').Trim("'")
        [Environment]::SetEnvironmentVariable($k, $v, "Process")
    }
}

function Invoke-UvBackend {
    param([string[]]$UvArgs, [switch]$SkipSync)
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "未找到 uv，请先安装：winget install astral-sh.uv（或见 https://docs.astral.sh/uv/）"
    }
    Ensure-LocalFiles
    Import-DotEnv
    Push-Location (Join-Path $Root "backend")
    try {
        if (-not $SkipSync) {
            & uv sync
            if ($LASTEXITCODE -ne 0) { throw "uv sync 失败（exit $LASTEXITCODE）" }
        }
        & uv @UvArgs
        if ($LASTEXITCODE -ne 0) { throw "uv $($UvArgs -join ' ') 失败（exit $LASTEXITCODE）" }
    }
    finally { Pop-Location }
}

function Invoke-NpmApp {
    param([string]$Dir, [string]$Script)
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw "未找到 npm，请先用 nvm 安装 Node（如 nvm install 20; nvm use 20）"
    }
    Push-Location (Join-Path $Root $Dir)
    try {
        if (-not (Test-Path "node_modules")) {
            Write-Host "首次运行，安装 $Dir 依赖（npm install）..." -ForegroundColor Yellow
            & npm install
            if ($LASTEXITCODE -ne 0) { throw "npm install 失败（exit $LASTEXITCODE）" }
        }
        & npm run $Script
    }
    finally { Pop-Location }
}

function Show-NextSteps {
    Write-Host ""
    Write-Host "基础设施已启动：PostgreSQL localhost:5432 / Redis localhost:6379 / RustFS localhost:9000（控制台 9001）"
    Write-Host "接下来（各开一个终端）："
    Write-Host "  .\dev.ps1 backend    # 后端 http://localhost:8000（启动自动建表+seed）"
    Write-Host "  .\dev.ps1 admin      # B 端 http://localhost:5173"
    Write-Host "  .\dev.ps1 miniapp    # C 端 H5 http://localhost:5174"
}

switch ($Command.ToLower()) {
    "up" {
        # 只起基础设施（db/redis/minio），backend/worker 在 app profile 里默认不启动
        Ensure-LocalFiles
        Invoke-Compose "up -d --wait --wait-timeout 120" -AllowFail
        if ($script:ComposeExit -ne 0) {
            Write-Host "等待健康检查超时，先看状态（容器可能仍在启动）：" -ForegroundColor Yellow
            Invoke-Compose "ps" -AllowFail
        }
        Show-NextSteps
    }
    "app" {
        # 全 Docker 运行（含 backend/worker）；与本机 uv 后端二选一，勿同时跑（抢 8000）
        Ensure-LocalFiles
        Invoke-Compose "--profile app up -d --build"
        Write-Host "后端（Docker）http://localhost:8000/health"
    }
    "down" {
        # 带 --profile app，确保全 Docker 模式的 backend/worker 也一并停掉；
        # 数据在 backend/data/ bind mount 里，不受影响
        Invoke-Compose "--profile app down"
    }
    "restart" {
        # 重启基础设施（可指定服务，如 .\dev.ps1 restart db）；原生后端 Ctrl+C 后重跑 backend
        Invoke-Compose "restart $($Rest -join ' ')"
    }
    "rebuild" {
        # 拉取最新基础设施镜像并强制重建容器；.\dev.ps1 rebuild app 额外构建后端镜像
        Ensure-LocalFiles
        Invoke-Compose "pull"
        if ($Rest -contains "app") { Invoke-Compose "--profile app build" }
        Invoke-Compose "up -d --force-recreate --wait --wait-timeout 120" -AllowFail
        Invoke-Compose "ps" -AllowFail
    }
    "logs" {
        # .\dev.ps1 logs [db|redis|minio|backend|worker]
        $profile = if ($Rest -contains "backend" -or $Rest -contains "worker") { "--profile app " } else { "" }
        Invoke-Compose "${profile}logs -f $($Rest -join ' ')" -AllowFail
    }
    "sh" {
        # 进入容器 shell，默认 db；.\dev.ps1 sh redis / sh backend（需 app profile 已启动）
        $svc = if ($Rest.Count -gt 0) { $Rest[0] } else { "db" }
        $profile = if ($svc -eq "backend" -or $svc -eq "worker") { "--profile app " } else { "" }
        Invoke-Compose "${profile}exec $svc bash" -AllowFail
    }
    "db" {
        Invoke-Compose "exec db psql -U huixiang -d huixiang $($Rest -join ' ')" -AllowFail
    }
    "ps" {
        Invoke-Compose "--profile app ps" -AllowFail
    }
    "health" {
        Invoke-Compose "--profile app ps" -AllowFail
        try {
            $h = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 3
            Write-Host "backend  http://localhost:8000/health -> $($h | ConvertTo-Json -Compress)" -ForegroundColor Green
        } catch {
            Write-Host "backend  http://localhost:8000/health 未响应（原生后端未启动？.\dev.ps1 backend）" -ForegroundColor Yellow
        }
        try {
            Invoke-WebRequest -Uri "http://localhost:9000/health" -TimeoutSec 3 -UseBasicParsing | Out-Null
            Write-Host "storage  http://localhost:9000/health -> ok（控制台 http://localhost:9001）" -ForegroundColor Green
        } catch {
            Write-Host "storage  http://localhost:9000/health 未响应（基础设施未启动？.\dev.ps1 up）" -ForegroundColor Yellow
        }
    }
    "clean" {
        # 危险：停容器并删除 backend/data 下的数据库/Redis/存储数据（保留 .gitkeep）
        if ($Rest -notcontains "force" -and $Rest -notcontains "-Force") {
            $answer = Read-Host "将删除 backend/data 全部本地数据（postgres/redis/storage），确认输入 y"
            if ($answer -ne "y") { Write-Host "已取消"; break }
        }
        Invoke-Compose "--profile app down -v --remove-orphans" -AllowFail
        foreach ($d in @("postgres", "redis", "storage")) {
            $p = Join-Path $Root "backend\data\$d"
            if (Test-Path $p) { Remove-Item $p -Recurse -Force }
        }
        Write-Host "已清理。下次 .\dev.ps1 up 将重新初始化空数据目录。" -ForegroundColor Yellow
    }
    "backend" {
        # 本机 uv 原生后端（连 Docker 基础设施的 localhost 端口），启动自动建表+seed
        Write-Host "后端启动中：http://localhost:8000（/health /docs），Ctrl+C 停止"
        Invoke-UvBackend (@("run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload") + $Rest)
    }
    "worker" {
        # 本机 uv 原生 Celery worker；Windows 不支持 prefork 池，用 solo
        Invoke-UvBackend (@("run", "celery", "-A", "app.tasks.celery_app", "worker", "--loglevel=info", "--pool=solo") + $Rest)
    }
    "seed" {
        # 幂等种子：uv 原生执行；.\dev.ps1 seed docker 则在 backend 容器里执行
        if ($Rest -contains "docker") {
            Ensure-LocalFiles
            Invoke-Compose "--profile app run --rm backend python -m app.seed"
        } else {
            Invoke-UvBackend @("run", "python", "-m", "app.seed")
        }
    }
    "admin" {
        Write-Host "B 端后台：http://localhost:5173（管理员令牌见 .env 的 ADMIN_TOKEN）"
        Invoke-NpmApp "admin" "dev"
    }
    "miniapp" {
        Write-Host "C 端 H5 调试：http://localhost:5174（微信小程序用 npm run dev:mp-weixin + 开发者工具）"
        Invoke-NpmApp "miniapp" "dev:h5"
    }
    default {
        Write-Host @"
回响本地开发入口 .\dev.ps1 <命令>

基础设施（WSL Docker）:
  up            起 PostgreSQL/Redis/RustFS（数据在 backend/data/）
  down          停全部容器（数据保留）
  restart [服务] 重启基础设施，如 restart db
  rebuild [app] 拉最新镜像重建；rebuild app 额外构建后端镜像
  logs [服务]    跟随日志，如 logs db
  sh [服务]      进容器 shell（默认 db）
  db            psql 进数据库（huixiang/huixiang）
  ps            容器状态
  health        容器状态 + 后端/存储健康检查
  clean         删容器并清空 backend/data 数据（需确认，clean force 跳过）

本机原生（不依赖 Docker 跑项目）:
  backend       uv 原生后端 http://localhost:8000（自动建表+seed）
  worker        uv 原生 Celery worker
  seed          幂等种子 uv run python -m app.seed（seed docker 为容器内执行）
  admin         B 端后台 http://localhost:5173
  miniapp       C 端 H5 http://localhost:5174

全 Docker:
  app           docker compose --profile app up -d --build（含 backend/worker）
"@
    }
}
