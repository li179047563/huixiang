# 回响 Huixiang

念念不忘，必有回响。纪念陪伴微信小程序 + AI 角色平台内核。

## 结构
- `backend/` FastAPI 后端（提示词注册中心、流程引擎、模型网关、记忆、审核、会员）
- `miniapp/` uni-app 微信小程序（C 端）
- `admin/` Vue3 + Element Plus 管理后台（B 端）
- `docker-compose.yml` 本地开发：PostgreSQL+pgvector、Redis、MinIO、后端、Celery Worker

## 快速开始
```bash
cp .env.example .env
docker compose up -d
curl http://localhost:8000/health
```

## 已定决策
- C 端微信小程序，B 端常规组件库风格
- Python AI 生态：FastAPI + SQLAlchemy + Celery；腾讯云部署
- 声音克隆 + 双方语音；免费/会员/高级会员三级
- 实时语音与实时视频为两个独立接口，预留不实现（参考 Vidu S3 组件模式）
- 角色记忆与知识库不对 C 端展示，用户只编辑自己填写的角色信息

## MVP 完成度（2026-12-26）
- ✅ 对话链路：会话/消息、提示词注册中心（版本发布回滚+五层拼装）、流程引擎9类节点、模型网关、审核与情绪关怀、SSE流式、Trace
- ✅ 绳结签到：系结/补结/心情/特殊日大结/里程碑回响，断签不惩罚
- ✅ 会员：三级权益（免费/会员¥35/高级¥79）、额度预检扣减、到期降级不删数据
- ✅ 声音：样本质检、授权记录、克隆任务、ASR/TTS、水印不可导出
- ✅ B端API与后台页面、C端小程序11页、写信、数据导出/删除
- ✅ 后端测试 48 passed（sqlite）

## Mock 清单（未接真实供应商，配置后替换）
- LLM：无 LLM_API_KEY 时规则 mock 回复；有 Key 走 LiteLLM
- 微信支付：无商户号时 mock 下单/回调；设商户号后需补 JSAPI 签名与回调验签
- 声音供应商：MockVoiceProvider（质检占位值、克隆/ASR/TTS mock）；真实供应商待实测选型
- COS 直传：无 COS_BUCKET 时 mock 引用
- 内容审核：关键词/正则规则；生产接腾讯云内容安全
- 记忆/知识检索：空检索+写入候选，未接 pgvector 向量检索
- 评测运行：mock 生成+规则判定
- 前端未安装依赖实测构建（uni-app/Vue 骨架已静态校验）
