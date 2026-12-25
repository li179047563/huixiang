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
