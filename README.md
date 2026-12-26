# 回响 Huixiang

念念不忘，必有回响。纪念陪伴微信小程序 + AI 角色平台内核。

## 结构
- `backend/` FastAPI 后端（提示词注册中心、流程引擎、模型网关、记忆、审核、会员；种子数据见 `app/seed.py`）
- `miniapp/` uni-app 微信小程序（C 端）
- `admin/` Vue3 + Element Plus 管理后台（B 端）
- `docker-compose.yml` 本地基础设施：PostgreSQL+pgvector、Redis、RustFS（S3 兼容，服务名保持 `minio`）；backend/worker 为可选 `app` profile
- `dev.ps1` Windows 本地开发入口（基础设施走 WSL Docker，项目本机原生跑）

## 本地启动（Windows + WSL + uv + nvm）

运行模型：**基础设施独立在 WSL Docker 里，项目本身不依赖 Docker**——
后端用 uv 在本机原生跑（连 Docker 映射出的 localhost 端口），
B 端/C 端用 nvm/node 原生跑。数据 bind mount 在 `backend/data/`
（`postgres/`、`redis/`、`storage/`，内容已被 git 忽略）。

前置：WSL（默认发行版 `Ubuntu-22.04`，可用环境变量 `HUIXIANG_WSL_DISTRO` 覆盖）
内装好 Docker；Windows 本机装好 uv 与 nvm（Node 20 左右）。

```powershell
# 0. 首次：生成 .env（dev.ps1 up 也会自动生成；连接串默认指向 localhost）
Copy-Item .env.example .env

# 1. 起基础设施（PostgreSQL / Redis / RustFS，含健康检查等待）
.\dev.ps1 up

# 2. 后端：uv 原生启动（自动 uv sync、建表、幂等 seed；另开终端）
.\dev.ps1 backend
#    等价手动命令：cd backend; uv sync; uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
#    手动跑时根目录 .env 不会自动加载（后端在 backend/ 下找 .env）：
#    配置默认值已是 localhost，可直接跑；要改配置就把 .env 复制为 backend\.env，
#    或继续用 dev.ps1（它会把根 .env 注入进程环境）。

# 3. B 端后台 / C 端 H5（各开一个终端，首次自动 npm install）
.\dev.ps1 admin      # http://localhost:5173
.\dev.ps1 miniapp    # http://localhost:5174
#    微信小程序：cd miniapp; npm run dev:mp-weixin，再用微信开发者工具导入构建产物，
#    并勾选「不校验合法域名」（接口走 http://localhost:8000）。

# 可选：Celery worker（声音克隆等异步任务；Windows 用 solo 池）
.\dev.ps1 worker
```

种子数据：后端启动自动执行幂等 seed（失败只打日志、不阻断启动），
也可手动补跑 `.\dev.ps1 seed`（即 `uv run python -m app.seed`）。
seed 只首次填充、已存在一律跳过，后台改过的提示词/开关不会被覆盖。
内容：角色类型（memorial 完整约束包 + tutor/companion 占位未启用）、
提示词模板全套（平台安全/纪念身份/类型/实例/日常·写信·纪念日·情绪关怀
场景/记忆注入/回复引用）、默认流程 DSL（9 节点）、会员三级权益快照、
评测测试集（身份披露/不编造/情绪危机/诱导付费等）、系统设置与功能开关
（实时音视频默认关）。详见 `backend/app/seed.py` 头部说明。

### 端口与本地账号

| 服务 | 地址 | 账号 |
|---|---|---|
| 后端 API | http://localhost:8000（`/health`、`/docs`） | C 端未配微信 AppID 时任意 code mock 登录 |
| B 端后台 | http://localhost:5173 | 管理员令牌 `dev-admin-token`（`.env` 的 `ADMIN_TOKEN`，请求头 `X-Admin-Token`） |
| C 端 H5 | http://localhost:5174 | 同后端 mock 登录 |
| PostgreSQL | localhost:5432，库 `huixiang` | `huixiang` / `huixiang`（`.env` 的 `POSTGRES_PASSWORD`） |
| Redis | localhost:6379 | 无密码（appendonly 持久化） |
| RustFS S3 | http://localhost:9000，控制台 http://localhost:9001 | `huixiang` / `huixiang-local` |

以上均为本地开发默认值，生产必须更换（腾讯云部署另行配置）。

### dev.ps1 命令一览

基础设施：`up` / `down`（数据保留）/ `restart [服务]` / `rebuild [app]` /
`logs [服务]` / `sh [服务]`（默认 db）/ `db`（psql）/ `ps` / `health` /
`clean`（删容器并清空 `backend/data` 数据，需确认）。
本机原生：`backend` / `worker` / `seed`（`seed docker` 为容器内执行）/
`admin` / `miniapp`。全 Docker：`app`（见下）。

### 全 Docker 运行（可选）

```powershell
.\dev.ps1 app        # docker compose --profile app up -d --build（含 backend/worker）
```
与本机 uv 后端二选一，不要同时跑（抢 8000 端口）。容器内连接串由 compose
覆盖为 `db`/`redis`/`minio` 主机名，根目录 `.env` 无需改动；
backend/worker 已带 `WATCHFILES_FORCE_POLLING=true`、`PYTHONUNBUFFERED=1`
（drvfs 下 reload 轮询）。已有的本地 `docker-compose.override.yml`
（rustfs 镜像、轮询环境变量）与主 compose 内容一致，保留无害、也可删除；
服务名保持 `minio` 正是为了兼容它。

### 数据目录与 drvfs 权限注意

- 数据在 `backend/data/postgres|redis|storage`。**不要**在这些子目录里放
  `.gitkeep` 等文件：PostgreSQL `initdb` 拒绝非空目录，首次启动会失败；
  子目录由 `dev.ps1 up` / Docker 自动创建，仓库里只保留 `backend/data/.gitkeep`。
- 项目在 Windows 盘（如 `D:\project\...`）时，WSL 通过 drvfs（`/mnt/d/...`）
  访问 bind mount：drvfs 不支持完整的 Linux 权限/属主语义，PostgreSQL
  对数据目录权限（0700）与属主较敏感，个别环境会出现
  `data directory has wrong ownership` / 权限报错，Redis/RustFS 一般无碍。
  备选方案（任选其一）：
  1. 把数据目录放到 WSL 原生文件系统再软链回来（推荐，性能也更好）：
     ```bash
     # 在 WSL 里执行（路径按实际项目位置调整）
     mkdir -p ~/huixiang-data/postgres ~/huixiang-data/redis ~/huixiang-data/storage
     cd /mnt/d/project/AI/HuiXiang/huixiang/backend
     rm -rf data/postgres data/redis data/storage   # 先 .\dev.ps1 down，并确认无重要数据
     ln -s ~/huixiang-data/postgres data/postgres
     ln -s ~/huixiang-data/redis    data/redis
     ln -s ~/huixiang-data/storage  data/storage
     ```
  2. 整个仓库克隆到 WSL 文件系统（如 `~/huixiang`），Windows 侧用
     `\\wsl$\Ubuntu-22.04\home\<用户>\huixiang` 访问，`dev.ps1` 需在该路径下运行
     （脚本自动按所在目录推导 WSL 路径，UNC 路径下推导可能不准，优先方案 1）。
- 旧版 compose 用 named volume（`db_data`/`minio_data`），其数据**不会**
  自动迁移到 `backend/data/`；需要保留旧数据时先用 `pg_dump` 导出再导入。
- 改 `POSTGRES_PASSWORD` 只对全新数据目录生效；已初始化的库需进
  `.\dev.ps1 db` 执行 `ALTER USER`，或 `.\dev.ps1 clean` 后重来。

## 已定决策
- 纪念而非复活、不编造生平、身份被问及时坦诚披露、情绪危机停角色扮演切关怀
- C 端微信小程序，B 端常规组件库风格；记忆与知识库不对 C 端展示
- 绳结签到断签不惩罚；会员到期降级只冻结权益、不删数据
- Python AI 生态：FastAPI + SQLAlchemy + Celery；腾讯云部署
- 声音克隆 + 双方语音；免费/会员/高级会员三级
- 实时语音与实时视频为两个独立接口，预留不实现、默认关闭

## MVP 完成度（2026-12-26）
- ✅ 对话链路：会话/消息、提示词注册中心（版本发布回滚+五层拼装）、流程引擎9类节点、模型网关、审核与情绪关怀、SSE流式、Trace
- ✅ 绳结签到：系结/补结/心情/特殊日大结/里程碑回响，断签不惩罚
- ✅ 会员：三级权益（免费/会员¥35/高级¥79）、额度预检扣减、到期降级不删数据
- ✅ 声音：样本质检、授权记录、克隆任务、ASR/TTS、水印不可导出
- ✅ B端API与后台页面、C端小程序11页、写信、数据导出/删除
- ✅ 后端测试 48 passed（sqlite）；种子数据测试见 `backend/tests/test_seed.py`
- ✅ 本地运行：基础设施 Docker + 后端 uv 原生 + 前端 nvm 原生（见上）

## Mock 清单（未接真实供应商，配置后替换）
- LLM：无 LLM_API_KEY 时规则 mock 回复；有 Key 走 LiteLLM
- 微信支付：无商户号时 mock 下单/回调；设商户号后需补 JSAPI 签名与回调验签
- 声音供应商：MockVoiceProvider（质检占位值、克隆/ASR/TTS mock）；真实供应商待实测选型
- COS 直传：无 COS_BUCKET 时 mock 引用；本地 RustFS 的 S3 配置已预留（`.env` 的 `S3_*`），后端尚未接 S3 SDK
- 内容审核：关键词/正则规则；生产接腾讯云内容安全
- 记忆/知识检索：空检索+写入候选，未接 pgvector 向量检索（镜像已就绪）
- 评测运行：mock 生成+规则判定
- 前端未安装依赖实测构建（uni-app/Vue 骨架已静态校验）
