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
utils/          request.js（token/401/错误统一处理）、config.js（baseURL）
store/          Pinia：user（登录态）、character（角色列表缓存）
```

## 启动
```bash
# 1) 先起后端（仓库根目录 docker compose up -d，或 backend 本地 uvicorn）
# 2) 安装依赖并编译到微信小程序
npm install
npm run dev:mp-weixin      # 产物在 dist/dev/mp-weixin
# 3) 微信开发者工具导入 dist/dev/mp-weixin，勾选「不校验合法域名」联调本地后端
npm run build:mp-weixin    # 生产构建 dist/build/mp-weixin
npm run dev:h5             # H5 调试（/api 走 vite proxy 到 localhost:8000）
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
