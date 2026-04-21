# 顶尖办公空间 AI 设计师 · Office Design Studio

> 上传**原始办公平面图**（含柱网、门洞、窗户）与 **PDF 格式设计需求**，由"世界顶尖办公空间设计师" AI 输出在原建筑结构上的**高清平面设计方案**。
>
> 技术栈：**FastAPI + PostgreSQL + Nginx + 原生 JS**，基于 **Gemini 2.5 Pro**（需求解读 + 专业设计师提示词）+ **Nano Banana 2（`gemini-3-pro-image-preview`）**（高清图像生成）。
>
> 架构已打包为 `docker-compose.yml`，可在 **1Panel** 的「容器 → Compose 项目」中一键上线。

---

## 一、功能概览

### 前台（用户端）

- 注册 / 登录（JWT）
- 拖拽上传：**原始平面图（PNG/JPG）** + **PDF 设计需求**
- 填写项目标题、风格倾向、补充说明
- 实时轮询生成进度（排队 → 解读需求 → 生成图像 → 完成）
- 查看原图 / AI 设计图对比、需求摘要、生成指令
- 下载 4K 平面设计图
- 失败可一键重试

### 管理后台（`/admin.html`）

- 独立管理员登录
- 统计面板（用户数 / 项目数 / 进行中 / 完成 / 失败）
- 用户管理（禁用、设为管理员、删除）
- 项目管理（查看详情、重试、删除）

### 数据库

- PostgreSQL 16（生产推荐）
- 若未配置 `DATABASE_URL`，后端会回落到 SQLite，方便本地开发

---

## 二、一键在 1Panel 上线

### 1. 准备 Gemini API Key

1. 打开 https://aistudio.google.com
2. 创建 API Key（需有 `gemini-3-pro-image-preview` / Nano Banana 2 的访问权限）
3. 复制备用

### 2. 上传代码到服务器

```bash
# 克隆或上传整个仓库到服务器，例如放到 /opt/office-design-studio
git clone <your-repo-url> /opt/office-design-studio
cd /opt/office-design-studio
cp .env.example .env
vim .env   # 按提示修改密码、密钥、API Key
```

`.env` 至少要改：
- `POSTGRES_PASSWORD`
- `SECRET_KEY`（长随机串）
- `ADMIN_EMAIL` / `ADMIN_PASSWORD`
- `GEMINI_API_KEY`

### 3. 在 1Panel 中导入 Compose 项目

1. 登录 1Panel 面板
2. 进入 **容器 → Compose**，点击「创建 Compose」
3. 选择 **路径**：`/opt/office-design-studio`（即 `docker-compose.yml` 所在目录）
4. 直接保存并启动；1Panel 会自动读取 `.env`
5. 启动完成后：
   - 前台：`http://<服务器IP>:8080`
   - 后台：`http://<服务器IP>:8080/admin.html`
6. （推荐）在 1Panel **网站 → 反向代理** 绑定您的域名 + HTTPS，代理到 `127.0.0.1:8080`

> 端口可通过 `.env` 里的 `HTTP_PORT` 修改。

### 4. 首次登录管理员

使用 `.env` 中的 `ADMIN_EMAIL` / `ADMIN_PASSWORD` 登录 `/admin.html`，**立即修改密码**（先删除旧账号或通过 psql 直接更新）。

---

## 三、本地开发

```bash
# 后端
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY=xxx
export SECRET_KEY=dev-secret
uvicorn app.main:app --reload --port 8000

# 前端（任意静态服务器）
cd frontend
python -m http.server 5173
# 访问 http://127.0.0.1:5173 ，默认 API 走同源（也可在 index.html 顶部设置 window.__API_BASE__）
```

如果前后端跨域，请在浏览器控制台里设置：
```js
localStorage.clear(); window.__API_BASE__ = 'http://127.0.0.1:8000';
```

---

## 四、核心 AI 流程

```
用户提交
   │
   ▼
┌─────────────────────────────────────────────┐
│ Gemini 2.5 Pro（世界顶尖办公空间设计师 AI）   │
│  输入：原始平面图 + PDF 需求 + 用户补充说明  │
│  输出：① 需求摘要 ② 英文生成指令（尊重柱网）│
└─────────────────────────────────────────────┘
   │
   ▼
┌─────────────────────────────────────────────┐
│ Nano Banana 2 · gemini-3-pro-image-preview  │
│  输入：原始平面图 + 上一步生成指令           │
│  输出：高清俯视平面设计图（4K、注释标签）     │
└─────────────────────────────────────────────┘
   │
   ▼
入库 + 前端渲染 + 下载
```

### 硬约束（提示词里反复强调）

- **绝不**移动、删除、新增柱子、承重墙、外墙、门洞、窗洞
- 家具符合人体工学（主通道 ≥ 1.5m，工位 1.4m × 0.7m 起）
- 输出必须为 **俯视 2D 正投影**平面设计图（非透视/立面）
- 遵循《办公建筑设计标准》GB 50033 与 LEED / WELL 建议

---

## 五、目录结构

```
.
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── main.py          # 入口 + 启动时自动建表 + 建管理员
│   │   ├── config.py        # 全部从环境变量读取
│   │   ├── database.py
│   │   ├── models.py        # User / Project
│   │   ├── schemas.py
│   │   ├── security.py      # JWT + 密码哈希
│   │   ├── routers/
│   │   │   ├── auth.py
│   │   │   ├── projects.py  # 提交、查询、重试、下载
│   │   │   └── admin.py
│   │   └── services/
│   │       ├── designer_ai.py  # Gemini + Nano Banana 2 核心
│   │       ├── pdf_utils.py
│   │       └── tasks.py        # 后台异步生成任务
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                # 纯静态前端
│   ├── index.html           # 用户端
│   ├── admin.html           # 管理后台
│   ├── css/styles.css
│   └── js/{api.js,app.js,admin.js}
├── nginx/
│   ├── Dockerfile
│   └── nginx.conf           # 静态 + /api 反代
├── docker-compose.yml       # 一键部署
├── .env.example
└── README.md
```

---

## 六、API 速览

| 方法   | 路径                               | 说明                     |
|--------|------------------------------------|--------------------------|
| POST   | `/api/auth/register`               | 注册                     |
| POST   | `/api/auth/login`                  | OAuth2 form 登录         |
| POST   | `/api/auth/login-json`             | JSON 登录                |
| GET    | `/api/auth/me`                     | 当前用户                 |
| POST   | `/api/projects`                    | 提交项目（multipart）    |
| GET    | `/api/projects`                    | 我的项目列表             |
| GET    | `/api/projects/{id}`               | 项目详情                 |
| POST   | `/api/projects/{id}/retry`         | 重试                     |
| GET    | `/api/projects/{id}/floorplan`     | 下载原图                 |
| GET    | `/api/projects/{id}/result`        | 下载设计方案             |
| GET    | `/api/admin/stats`                 | 管理统计                 |
| GET    | `/api/admin/users`                 | 所有用户                 |
| PATCH  | `/api/admin/users/{id}`            | 更新用户                 |
| DELETE | `/api/admin/users/{id}`            | 删除用户                 |
| GET    | `/api/admin/projects`              | 所有项目                 |
| POST   | `/api/admin/projects/{id}/retry`   | 管理员强制重试           |
| DELETE | `/api/admin/projects/{id}`         | 删除项目                 |

Swagger: `http://<host>:<port>/docs`（可在生产环境由 nginx 禁用，若需要的话）。

---

## 七、安全与合规建议

1. **务必修改** `SECRET_KEY`、`ADMIN_PASSWORD`、`POSTGRES_PASSWORD`
2. 在 1Panel 上绑定 HTTPS 域名
3. 定期备份 Docker 卷 `db_data` 和 `backend_storage`
4. 将 `GEMINI_API_KEY` 作为 1Panel Secret 配置，不要写进 git
5. 上传大小已限制（默认 20MB/文件），按需在 `.env` 调整并同步修改 `nginx.conf` 的 `client_max_body_size`
