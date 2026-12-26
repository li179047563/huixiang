# 回响 · 微信小程序（uni-app + Vue3）

念念不忘，必有回响。C 端纪念陪伴小程序。

## 页面
登录 / 首页（角色卡：头像·名字·已陪伴 X 天）/ 对话（文字 SSE 流式 + 双方语音）/
绳结（签到日历）/ 会员（免费·会员·高级会员）/ 创建角色（简易·详细切换，无照片上传、无导入聊天记录）/
声音克隆 / 角色信息 / 我的 / 写信 / 数据与隐私
tabBar：回响 / 绳结 / 我的

UI 基准：白底、浅灰卡（#F5F3F1）、陶土橙 #C96F4A + 鼠尾草绿 #7D9B76 克制点缀（见 `uni.scss`）。
角色记忆与知识库不对 C 端展示，页面只呈现用户自己填写的角色信息。

## 目录
```
pages.json / manifest.json / App.vue / main.js   工程入口（平铺结构，UNI_INPUT_DIR=.）
pages/          11 个页面（.vue 单文件组件，<script setup>）
components/     CharacterCard（角色卡）、EmptyState（空状态）
api/index.js    API 对接层（防御式归一，后端定稿只改这里）
utils/          request.js（token/401/错误统一处理）、config.js（baseURL）、platform.js（H5/小程序平台判断与微信专有 API 降级）
store/          Pinia：user（登录态）、character（角色列表缓存）
```

## 启动（Web / H5，当前优先）
C 端先跑 Web 版本（uni-app H5），浏览器访问，不需要微信开发者工具：
```bash
# 1) 先起后端，监听 8000（仓库根目录 docker compose up -d，或 backend 本地 uvicorn）
# 2) 在 miniapp/ 目录切 Node 版本并装依赖（.nvmrc 为 Node 24；未装先 nvm install）
nvm use
npm install
# 3) 启动 H5 开发服务（vite 端口 5174，/api 代理到 http://localhost:8000，见 vite.config.js）
npm run dev:h5
# 4) 浏览器打开 http://localhost:5174
npm run build:h5           # 生产构建 dist/build/h5
```
H5 说明：
- 登录：浏览器无微信环境，按钮为「进入回响（本地开发）」。首次进入生成随机
  `dev-h5-<uuid>` 并持久化在 localStorage（key `hx_h5_dev_code`），同一浏览器
  每次登录是同一账号（后端未配 AppID 时按 `dev-{code}` 派生 openid）；
  清浏览器站点数据或换浏览器会变成新账号。
- 降级：录音（`getRecorderManager`）与微信支付（`requestPayment`）为微信专有，
  H5 下点击只提示暂不支持、不崩溃；声音克隆的选文件改用浏览器本地选文件
  （`uni.chooseFile`）；会员本地联调走后端 mock 支付。
- 接口：H5 下 `utils/config.js` 的 `BASE_URL` 置空，请求走同源 `/api` 再由
  vite proxy 转到后端 8000，所以后端必须先起、且在 8000 端口。

## 启动（微信小程序，后续）
```bash
# 1) 先起后端（同上）
nvm use
npm install
npm run dev:mp-weixin      # 产物在 dist/dev/mp-weixin
# 2) 微信开发者工具导入 dist/dev/mp-weixin，勾选「不校验合法域名」联调本地后端
npm run build:mp-weixin    # 生产构建 dist/build/mp-weixin
```

上线前必改：
- `manifest.json` 的 `mp-weixin.appid` 填小程序 AppID
- `utils/config.js` 的 `BASE_URL` 改为已备案 https 域名，并在微信公众平台配置
  request / uploadFile 合法域名
- tabBar 目前为纯文字（无图标文件），需要图标时把 png 放 `static/` 并在 pages.json 补 iconPath

## API 对接说明
已与后端对齐：
- `POST /api/auth/wechat-login {code}` → `{token, user}`（未配 AppID 时后端走 dev 模式）
- 角色 CRUD `/api/characters`（name/relation/call_me/description_mode/simple_description/
  life_timeline/personality，返回 accompanied_days）

已按后端实际实现对齐（细节见 `api/index.js` 注释）：
- 对话 `POST/GET /api/chat/conversations`（复用最近会话）、
  `GET/POST /api/chat/conversations/{id}/messages`、
  `POST .../messages/stream` SSE（event: meta/delta/done），失败回退非流式；
  语音消息先 `POST /api/voice/asr` 转写再以 content_type=voice 发送
- 绳结 `GET/POST /api/rope`（同日幂等，返回 stats/milestone）、`GET /api/rope/stats`
- 会员 `GET /api/membership/tiers|me`、`POST /api/membership/orders {tier,period}`；
  无商户号时 pay_params.mock=true，走 `POST /api/membership/mock-pay/{id}` 联调落账
- 声音 `upload-url → samples → authorizations → clones` 克隆流程（须勾授权声明）、
  `GET /api/voice/clones` 轮询状态、`POST /api/voice/tts` + `GET /api/voice/playback/{id}` 播放
  （mock 模式无真实音频；COS 直传待联调，接入点已留注释）
- 写信 `/api/letters`、隐私 `/api/privacy/*` 后端尚无接口：约定路径 + 本地降级（草稿/开关存本机）
