// 接口地址配置。
// - 小程序真机/上线：改成已备案的 https 域名，并在微信公众平台配置 request/uploadFile 合法域名。
// - 本地开发：微信开发者工具勾选「不校验合法域名」后可用 http://localhost:8000。
// - H5 调试：走 vite proxy（见 vite.config.js），baseURL 置空即可。
export const BASE_URL =
  // #ifdef H5
  ''
  // #endif
  // #ifndef H5
  'http://localhost:8000'
  // #endif

// 对话是否优先走 SSE 流式（/messages/stream）。连接失败且未收到任何片段时
// api 层自动回退非流式请求。
export const CHAT_STREAM = true
