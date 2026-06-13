# 收件箱 (Inbox) — 系统设计文档

> 一份"随手扔、能找到、能分类、凭据别裸奔"的个人捕获系统,自建在云服务器上。
> 作者: <你> · 修订: 2026-06-04 · 状态: **已确认,开 M1**

## 0. 修订摘要(v2 相比 v1)
- **M1 收窄**:不再含 LLM 分类,验收: 3秒保存 / 列表可看 / 搜索可找 / 数据不丢
- **新增"先存后分"原则**:保存和分类解耦,LLM 失败不影响入库
- **schema 拆表**:`items` + `item_assets`,留好以后多图/附件的口子
- **vault 文案诚实化**:不写"零知识",明说"加密存储,服务器端解密"
- **M3 砍 Telegram**:只保留飞书
- **M1 加每日 cron 备份**

## 1. 项目概述

把微信文件传输助手"零摩擦扔东西"的工作流搬到一个自建系统里,解决它的三个痛点:难找、没分类、不安全。

**目标**
- 记录和查看都没有负担(打开就写,粘完就关)。
- 多端覆盖:电脑浏览器、手机浏览器、手机系统分享面板、飞书。
- 自动分门别类(**M1 规则先行,LLM 锦上添花放在 M4**)。
- 凭据用主密码加密,服务器磁盘只存密文(诚实版,见 §6)。

**非目标(YAGNI)**
- 不做多用户/分享/协作。
- 不做原生 App(PWA + 飞书覆盖手机场景)。
- 不同步到 Notion/Obsidian(导出 markdown/zip 即可)。
- 不做定时提醒、订阅、自动总结。
- 不做 Telegram 机器人。
- 不做端到端零知识加密(M2 是后端解密折中版,够用)。

## 2. 设计原则

| 原则 | 体现 |
|---|---|
| **摩擦最小** | 首页就是个输入框,回车就存,无 modal、无确认 |
| **先存后分** | 保存和分类解耦,LLM 失败/超时不影响入库,用户可手动改 |
| **默认聪明(规则先行)** | URL→link, 凭据前缀→vault, 长代码块→code,零延迟 |
| **失败可见** | 任何捕获失败都要在飞书/页面上通知到 |
| **数据可迁移** | SQLite + 导出 SQL/zip,搬家就是一份文件 |
| **密钥不存储** | 主密码只在内存里,丢 = 数据没,UI **红色大字** 警告 |

## 3. 系统架构

```
┌──────────── 捕获端 ───────────────┐         ┌─────────── 后端 (Aliyun 2C2G) ───────────┐
│  浏览器 PWA (手机+电脑)  ────────►│         │   FastAPI (uvicorn, systemd)            │
│  PWA 分享目标(iOS/Android)───────►│         │   ├── crypto.py   Argon2id + AES-GCM(M2)│
│  飞书机器人(国内主力, M3) ────────►├────────►│   ├── classifier  规则(M1) + LLM(M4)    │
│  浏览器书签栏按钮(M3)   ────────►│         │   ├── auth.py     站点密码(M1) / 主密码(M2)│
└──────────────────────────────────┘         │   ├── models.py   SQLAlchemy 2.0          │
                                                │   └── api/        REST 端点                │
                                                │                                          │
                                                │   SQLite  /var/lib/inbox/inbox.db        │
                                                │   图片    /var/lib/inbox/uploads/         │
                                                │   备份    /var/lib/inbox/backups/(cron)   │
                                                └───────────────┬──────────────────────────┘
                                                                │
                                                ┌───────────────▼──────────────────────────┐
                                                │  Cloudflare Tunnel (无 ICP,免开端口)     │
                                                │  → *.your-domain.com → 127.0.0.1:8000   │
                                                └──────────────────────────────────────────┘
```

## 4. 技术选型

| 层 | 选型 | 理由 |
|---|---|---|
| 后端 | Python 3.11 + FastAPI | 异步、生态好、LLM SDK 完善 |
| ORM | SQLAlchemy 2.0 + Alembic | 后续可平滑迁到 Postgres |
| DB | SQLite(WAL 模式) | 单用户够用,备份就是一份文件 |
| 密码学(M2) | `argon2-cffi` + `cryptography` (AES-GCM) | Argon2id 是 OWASP 推荐 KDF |
| LLM(M4) | OpenAI Python SDK 直连 `https://api.minimaxi.com/v1` | 协议兼容,模型名 `MiniMax-M3` |
| 图片 | Pillow(缩略图)+ 原图直存 | 简单,够用 |
| 前端 | 原生 HTML + CSS + JS(无框架)| 单页交互,不上 React |
| 状态 | Alpine.js(轻量,5KB) | 列表响应式,避免手撸 DOM |
| 飞书(M3) | `lark-oapi` | 官方 SDK,支持事件回调 |
| 部署 | systemd + nginx + cloudflared | 标准三件套,Aliyun Linux 通吃 |
| HTTPS | Cloudflare 代理自动签 | 不需要自己跑 certbot |
| 备份 | systemd timer,每日 03:00 | 7 天滚动,可选 OSS |

## 5. 数据模型(revised)

```sql
-- 文本主体
CREATE TABLE items (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  content_type    TEXT NOT NULL,        -- 'text' | 'image' | 'mixed' | 'asset'
  text_content    TEXT,                 -- 明文
  text_encrypted  BLOB,                 -- 密文(vault)
  category        TEXT NOT NULL,        -- 默认 'misc'
  tags            TEXT,                 -- JSON 数组
  confidence      REAL,                 -- 分类置信度 0-1
  is_vault        INTEGER NOT NULL DEFAULT 0,
  source          TEXT NOT NULL,        -- 'pwa' | 'share' | 'feishu' | 'bookmarklet' | 'import'
  source_meta     TEXT,                 -- JSON
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_items_category  ON items(category);
CREATE INDEX idx_items_created   ON items(created_at DESC);
CREATE INDEX idx_items_vault     ON items(is_vault);

-- 资产:图片/文件,一条 item 可有 0..N 个
CREATE TABLE item_assets (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id         INTEGER NOT NULL,
  kind            TEXT NOT NULL,        -- 'image' | 'file'
  file_path       TEXT NOT NULL,        -- 相对路径
  thumb_path      TEXT,
  mime_type       TEXT,
  size_bytes      INTEGER,
  width           INTEGER,
  height          INTEGER,
  role            TEXT,                 -- 'main' | 'attachment' | 'thumbnail'
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);
CREATE INDEX idx_item_assets_item ON item_assets(item_id);

-- 全文检索
CREATE VIRTUAL TABLE items_fts USING fts5(
  text_content, tags, category,
  content='items', content_rowid='id', tokenize='unicode61'
);

-- 分类表
CREATE TABLE categories (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL UNIQUE,
  label       TEXT NOT NULL,
  description TEXT,
  color       TEXT,
  is_vault    INTEGER NOT NULL DEFAULT 0,
  sort_order  INTEGER DEFAULT 0
);

-- 会话表
CREATE TABLE sessions (
  id          TEXT PRIMARY KEY,
  has_vault   INTEGER NOT NULL DEFAULT 0,
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at  TIMESTAMP NOT NULL,
  user_agent  TEXT,
  ip          TEXT
);

-- 配置
CREATE TABLE settings (
  key         TEXT PRIMARY KEY,
  value       BLOB NOT NULL,
  updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- 关键 key:
--   'site_password_hash'   M1
--   'vault_salt'           M2
--   'vault_verifier'       M2
--   'vault_encrypted_dek'  M2
--   'vault_kdf_params'     M2
```

## 6. 凭据加密方案(诚实版,M2)

**威胁模型**

| 场景 | 防御? |
|---|---|
| 数据库文件/备份泄漏 | ✅ 防:磁盘只有密文 |
| 服务器进程被入侵、解锁期间被抓包 | ❌ **不防**:DEK 在内存,明文经过后端 |
| 浏览器/中间人网络攻击 | ✅ 防:HTTPS + 短 session |
| 物理接触拿到解锁中的服务器 | ❌ 不防 |

> **诚实表述**:M2 实施的是 "加密存储 + 服务器端解密",**不是端到端零知识**。
> 端到端零知识需要在浏览器里做加解密,复杂度上一个台阶,本期不做。
> 产品文案就写: "凭据采用主密码加密,服务器磁盘只保存密文;主密码不存储,忘记无法恢复。"

### 6.1 首次设置
```
用户输入主密码 P
  → 后端生成: 盐 S(16B), 数据密钥 DEK(32B 随机)
  → MK = Argon2id(P, S, time=3, memory=64MB, parallelism=2)
  → Verifier = HMAC-SHA256(MK, "inbox-vault-v1")
  → EncryptedDEK = AES-256-GCM-Encrypt(MK, DEK)  // 随机 IV
存储:settings 表里存 S / Verifier / EncryptedDEK / KDF 参数
```

### 6.2 解锁流程(每次会话一次)
```
用户输入 P
  → 拉 S / Verifier / EncryptedDEK
  → 重算 MK = Argon2id(P, S, ...)
  → 校验 HMAC(MK, "v1") == Verifier
  → 通过:DEK = AES-GCM-Decrypt(MK, EncryptedDEK)
  → DEK 存进当前会话的 server-side 内存,关联 session id
  → 返回新 session token
```

### 6.3 读/写
- 读:用 DEK 解 `text_encrypted` → 明文回客户端
- 写:用 DEK 加密明文 → 写回 `text_encrypted`
- 退出/过期:从内存字典里清掉 DEK

### 6.4 不加密的部分
- **图片文件**:存磁盘,文件级不加密(若截图含敏感信息,M4 加客户端 canvas 蒙版)
- **元数据**:创建时间、分类、来源、tag 都是明文

### 6.5 主密码策略
- 至少 12 位,UI 实时强度条
- 5 次错就锁定 1 分钟,逐次指数退避
- 永远不在日志/响应里出现主密码或 DEK

## 7. LLM 分类(M4 引入,M1 不上)

**M1 用规则分类**,**不调 LLM**:
- 文本含 URL → `link`
- 含 `sk-` / `ghp_` / `AKIA` / 长 base64 等凭据特征 → `vault`
- 含三行以上 `代码特征字符` → `code`
- 都不是 → `misc`(M4 LLM 上线后自动细化)

**M4 引入 LLM,走"先存后分"**:
```
用户提交 ──► 立即入库 ──► 返回已保存
              │
              └─► 异步任务(后台)
                    ├─► 调 M3 LLM
                    ├─► 成功:更新 category/tags/confidence
                    └─► 失败:留 uncategorized,前端小灰点,用户可手动改或重试
```

LLM 调用和保存完全解耦,主链路永远 < 1s。

## 8. 多端捕获

### 8.1 PWA 主页(`/`)
打开就是输入框,回车保存。下面是按时间倒序的卡片流。无需登录(M1 站点密码)。

### 8.2 系统分享面板(M3)
任何 app 选"分享" → 列表里出现"收件箱" → 点开快速录入页 → 回车。
实现:`manifest.json` 注册 `share_target`。

### 8.3 飞书机器人(M3 主力)
和 Feishu 自建应用对接,用户 DM 机器人:
- 文本消息:走 `/api/capture` 内部接口入库
- 图片消息:下载 → 走同一个接口
- `/v 文本`:前缀 `/v` 强制存为 vault
- 机器人回复:`已存: 金句 #写作 #海明威`

### 8.4 书签栏按钮(M3)
JS 书签:`javascript:window.open('https://你的域名/?url='+encodeURIComponent(location.href)+'&title='+encodeURIComponent(document.title),'_blank')`

## 9. 域名与 HTTPS(无 ICP)

**结论**:没 ICP 完全可用,走 Cloudflare 一条路,服务器**不需要开任何端口**。

### 9.1 推荐方案
1. Cloudflare Registrar 买 `.com`/`.me`(年费 5-12 美元),或申请免费 `eu.org` 子域。
2. 域名托管在 Cloudflare,开代理(橙色云朵)。
3. 阿里云上跑 `cloudflared tunnel` 建隧道,域名指到 `http://localhost:8000`。
4. `cloudflared` 自动签/续证书,浏览器看到绿锁。

### 9.2 临时测试
`cloudflared tunnel --url http://localhost:8000` 得 `*.trycloudflare.com` 临时地址,够试 PWA。

### 9.3 不推荐
IP + 自签证书:PWA Share Target 强依赖可信 HTTPS,手机每次手动信任,体验崩。

## 10. 飞书机器人配置流程(M3)
1. 打开 https://open.feishu.cn,创建"企业自建应用"。
2. 开启"机器人"能力,权限:接收消息(im:message)、发送消息(im:message:send)。
3. 事件订阅 URL:`https://你的域名/api/feishu/webhook`。
4. 订阅事件:`im.message.receive_v1`。
5. App ID / App Secret 填到服务器 `.env`。
6. 把机器人拉进群或 DM。

## 11. 界面

手机端:
```
┌─────────────────────┐
│ 收件箱           ⚙  │  ← 顶栏
├─────────────────────┤
│ ┌─────────────────┐ │
│ │ 想到什么就写…    │ │  ← 输入框(自动长高)
│ └─────────────────┘ │
│              [ 存 ]  │  ← 按钮
├─────────────────────┤
│ [全部][凭据🔒][灵感] │  ← 分类 tab
│ [攻略][链接][金句]   │
├─────────────────────┤
│ ┌─────────────────┐ │
│ │ 金句 · #写作     │ │
│ │ 我们在冬天砍下…  │ │
│ │ 2 分钟前         │ │
│ └─────────────────┘ │
│ ┌─────────────────┐ │
│ │ 凭据 🔒          │ │
│ │ sk-…            │ │  ← 折叠态(M2)
│ │ 1 小时前         │ │
│ └─────────────────┘ │
└─────────────────────┘
```

## 12. 分期交付(revised)

| 期 | 主题 | 内容 | 验收标准 |
|---|---|---|---|
| **M1** | 能用 | FastAPI + SQLite + 文字/图片存取(items+item_assets) + 规则分类 + 列表/搜索/手动编辑 + 简单 PWA + 部署脚本 + 每日 cron 备份 | **3秒保存 / 列表可看 / 搜索可找 / 数据不丢** |
| **M2** | 变安全 | 主密码 + vault 加密 + 凭据默认折叠 + 错误锁定 + 退出清 DEK | 凭据入库后 DB 只有密文,丢主密码 = 没 |
| **M3** | 变顺手 | PWA 桌面化 + share_target + **飞书机器人** + 书签栏 + 失败通知 | 手机任意 app 分享 → 直接进收件箱,DM 飞书也能存 |
| **M4** | 变聪明 | **LLM 分类(异步)** + 图片理解 + 截图识别 + 重试队列 + 导出 | 截图含 API key 自动转 vault,周报自动生成 |

**关键**:M1 验收**完全本地可验证,不依赖 LLM**。M1 跑通 = 项目活了。

## 13. 部署清单

阿里云 2C2G,系统脚本里自动探测 dnf/yum。

```bash
# deploy/install.sh 会做这些
(dnf|yum) install -y python3.11 python3.11-pip nginx cloudflared
useradd -r -m inbox
mkdir -p /var/lib/inbox/{uploads,backups}
chown -R inbox:inbox /var/lib/inbox
# 拉代码、建 venv、装依赖
# 写 .env(你来填密钥)
# 注册 cloudflared tunnel
systemctl enable --now inbox nginx cloudflared inbox-backup.timer
```

`.env` 模板(部署时填):
```
INBOX_SECRET_KEY=         # 32 字节随机
INBOX_SITE_PASSWORD=      # M1 站点登录用
INBOX_BASE_URL=
MINIMAX_API_KEY=          # M4
MINIMAX_BASE_URL=https://api.minimaxi.com/v1
MINIMAX_MODEL=MiniMax-M3
FEISHU_APP_ID=            # M3
FEISHU_APP_SECRET=
INBOX_DOMAIN=
```

`inbox-backup.timer` 每日 03:00 触发:
- `sqlite3 .backup` 一致性快照
- 打包 `inbox.db` + `uploads/` 到 `backups/inbox-YYYYMMDD.zip`
- 保留最近 7 天,旧的自动删
- 可选:同步到 OSS

## 14. 风险与假设

1. **M1 不依赖 LLM**:没有 LLM 延迟、成本、限流问题
2. **Aliyun Linux 探测**:部署脚本先 `cat /etc/os-release` 自动选 dnf/yum
3. **Cloudflare 国内速度**:M1/M2 接受波动,高频用后再考虑备案
4. **主密码不恢复**:UI 大红字提示
5. **iOS PWA Share Target**:iOS 16.4+
6. **飞书自建应用**:个人用无需企业审核

## 15. 范围之外
- 多用户 / 团队共享
- 端到端加密图片
- 自动 digest 邮件
- 双向同步 Obsidian/Notion
- AI 总结、关联相似条目
- iOS / Android 原生 App
- Telegram 机器人

## 16. 默认分类(M1 直接 seed)

| name (id) | label | 描述(给 LLM) | vault |
|---|---|---|---|
| `vault` | 凭据 🔒 | API key、token、密码、密钥 | ✅ |
| `idea` | 灵感 | 原创想法、灵感、todo、待办 | ❌ |
| `quote` | 金句 | 看到的喜欢句子、引用 | ❌ |
| `guide` | 攻略 | 教程、攻略、菜谱、步骤说明 | ❌ |
| `link` | 链接 | URL,带或不带注释都行 | ❌ |
| `code` | 代码 | 代码片段、命令、配置 | ❌ |
| `misc` | 杂项 | 都不像的就来这里 | ❌ |

设置页可改名/加类/改色,改完下一次分类就生效。

## 17. 修订记录

- **2026-06-04 v1**:第一版草案
- **2026-06-04 v2**:M1 收窄(去 LLM),items+item_assets 拆表,vault 文案诚实化,新增"先存后分"原则,Telegram 砍,加每日备份,确认开 M1
