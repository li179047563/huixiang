# 回响 · 管理后台（Vue3 + Element Plus）

B 端常规组件库风格，不做品牌色。鉴权：请求头 `X-Admin-Token`，登录页输入后存 localStorage。

## 页面
工作台（统计卡 + ECharts 趋势 + 待办）/ 提示词注册中心（CRUD·发布·版本回滚）/
流程画布（LogicFlow 专业画布：节点库拖入/连线/小地图/配置抽屉/校验定位/试运行模拟/导入导出）/
对话观测（列表筛选 + 消息抽屉）/ 内容监管（报告处理 + 规则管理）/
角色类型（约束包配置表单 + JSON 同步）/ 会员与订单（订单退款 + 订阅）/
评测中心（评测集 + 运行记录）/ 系统设置（模型/额度/功能开关，含实时语音·视频预留开关）

## 目录
```
index.html / vite.config.js（/api 代理到 localhost:8000）
src/main.js            Element Plus + 图标全局注册
src/router/index.js    路由 + Token 守卫（菜单由路由 meta 生成）
src/layout/            AdminLayout（侧边栏 + 顶栏）
src/api/request.js     axios 封装：X-Admin-Token、401 跳登录、列表归一
src/api/admin.js       /api/admin/* 接口清单（后端定稿只改这里）
src/views/             9 个业务页面 + Login
src/views/flow/        流程画布模块（节点定义/DSL 互转/模拟执行/模板编辑器/自定义节点）
```

## 启动
```bash
# 先起后端（仓库根目录 docker compose up -d）
npm install
npm run dev       # http://localhost:5173，/api 代理到 localhost:8000
npm run build     # 产物 dist/，部署到腾讯云静态托管或 Nginx
```
登录 Token 与后端 `ADMIN_TOKEN` 环境变量一致（本地默认 `dev-admin-token`，生产必须改）；
接口异常时各页面以空状态 + 警告条降级展示。

## API 对接（已按后端 admin.py 实际实现对齐，见 src/api/admin.js）
- 列表接口后端用 `limit/offset`，前端 api 层接受 page/page_size 并转换
- `GET /api/admin/dashboard` 统计 + 会员分布
- 提示词 `/api/admin/prompts`：新建（可带首版内容）、`/{id}/versions` 建新版、
  `/{id}/versions/{vid}/publish` 发布、`/{id}/rollback` 回滚（无删除接口）
- 流程 `/api/admin/workflows` CRUD + `/workflows/validate`（DSL: `{version,nodes,edges:[[a,b]]}`）
- 对话观测 `/api/admin/conversations`、`/{id}`（脱敏：轮次/模型/耗时/traces，无消息全文）
- 内容监管 `/api/admin/moderation/events` + `/{id}/action`（approve/block/escalate）
- 角色类型 `/api/admin/role-types`（config_json；无删除，停用走 is_active）
- 会员 `/api/admin/orders`（只读）、`/api/admin/subscriptions`（可 PATCH 调档位）
- 评测 `/api/admin/eval/suites|runs` + `/eval/suites/seed-builtin` 导入内置用例
- 设置 `GET/PUT /api/admin/settings`（含 realtime_voice/realtime_video 预留开关）
