# 科研论文原始数据汇交管理平台

面向科研团队与研究所的论文原始数据汇交系统。以“汇交批次”为核心，把论文稿、代码、原始数据、配置、日志、结果等材料固化为不可篡改的快照，经全部作者确认、研究所审核后归档；归档材料可通过“申请—审批—限时/限次授权”受控共享。

> [GitHub Pages 登录平台](https://laoshan-song.github.io/database-work/) 和[演示手册](https://laoshan-song.github.io/database-work/guide.html)可查看两轮审核、实验曲线、历史版本和模拟附件。
> Pages 首页直接提供登录表单。课程账号通过 HTTPS 提交到华为云，验证通过后进入工作台。GitHub 不保存登录数据。[归档案例](https://laoshan-song.github.io/database-work/archive.html)可免登录浏览。所有访客共享演示数据，请勿上传真实资料。香港实例只租用一个月，Pages 将于北京时间 2027 年 1 月 14 日零点停用本期登录链接。每次推送 master 时，Actions 在临时 PostgreSQL 17 实例中执行 scripts/build_pages.py，生成并校验 public 下的页面，再发布到 gh-pages。手动构建时需额外安装 beautifulsoup4。部署完整服务后，将 GitHub Actions 仓库变量 `PLATFORM_URL` 设为服务的 HTTPS 根地址，重新运行 Pages 构建即可显示登录入口。

- 数据库：PostgreSQL 17
- 后端：Python 3.11+ / Flask 3.1 / psycopg 3
- 前端：Bootstrap 5（本地静态资源）
- 测试：pytest，40 项

完整设计说明、E-R 图、数据字典、执行计划实测数据见 **[docs/项目报告.md](docs/项目报告.md)**。

---

## 课堂演示

[分屏演示](https://laoshan-song.github.io/database-work/demo.html)左侧提供六步操作与讲稿，右侧加载可交互的只读样例。点“下一步”自动定位页面，点“收起讲解”展示全宽平台。最后一步可展开下载次数测试查看 PostgreSQL 返回值。本机运行 `python scripts/demo.py` 后打开 <http://127.0.0.1:5068/demo> 进行真实操作，数据会保存到课堂库。页面在发布时从临时样例库生成，测试在事务中回滚。

## 两分钟演示

准备 PostgreSQL 17 和依赖后，执行 `python scripts/demo.py`，打开 <http://127.0.0.1:5068/>。用户名 `lina`，密码 `Demo@2026`。工作台 → 查看修订记录 → 追溯图3 · R2 → 切换 R1、R2 → 查看运行日志。

脚本使用本机专用库 `srdp_classroom_1214` 和 `instance/classroom`，保留上次操作。仅在需要清空课堂库时使用 `python scripts/demo.py --reset`。其他已有数据库需要先备份并迁移 SQL 变更，启动脚本不会自动升级旧结构。

[现场演示与验收记录](docs/验收与演示.md) · [数据字典](docs/数据字典.md) · [执行计划原文](docs/explain.txt)

## 快速开始

### 1. 准备 PostgreSQL

要求本机已安装 PostgreSQL 17，并能用 `postgres` 用户连接。默认连接串：

```
postgresql://postgres@localhost:5432/srdp
```

如需要密码，请在 `pgpass.conf` 中保存，或复制 `.env.example` 为 `.env` 并修改 `DATABASE_URL`。

### 2. 安装依赖

```powershell
cd D:\数据库系统概论\2026年资料\大作业
pip install -r requirements.txt
```

### 3. 初始化数据库

```powershell
python scripts/init_db.py
```

脚本会自动：

1. 创建数据库 `srdp`（不存在时）；
2. 依次执行 `db/01_schema.sql` ~ `db/06_seed.sql`；
3. 在 `uploads/` 下生成演示文件，并校验 SHA-256。

> `01_schema.sql` 会 `DROP SCHEMA srdp CASCADE`，该命令用于重置演示环境，请勿指向生产库。

### 4. 启动

```powershell
python run.py
```

浏览器访问 <http://127.0.0.1:5000>。

---

## 云端部署（Render）

仓库已内置 `render.yaml`，点击下面的按钮即可创建 Web 服务与 PostgreSQL：

[Deploy to Render](https://render.com/deploy?repo=https://github.com/laoshan-song/database-work)

部署行为：

1. 构建时安装 `requirements-prod.txt`（含 gunicorn）；
2. 启动时执行 `scripts/bootstrap_db.py`：
   - 空库自动执行 `db/01_schema.sql` ~ `db/06_seed.sql`；
   - 已有 schema 则跳过建表，**不会清空业务数据**；
   - 免费实例重启后，根据 `file_object` 记录自动重建演示文件。
3. `/healthz` 同时检查应用与数据库，供平台做健康探测。

> 免费实例的文件系统是临时的，用户自行上传的文件在重启后会丢失；生产环境请挂载持久磁盘或改用对象存储。演示数据文件会自动重建，不受影响。

Railway / Heroku 等平台可直接使用根目录的 `Procfile`。

---

## 演示账号

统一密码：`Demo@2026`

| 账号 | 姓名 | 身份 | 建议演示内容 |
| --- | --- | --- | --- |
| `admin` | 张伟 | INST-01 研究所管理员 | 受理/审核批次、审批材料申请 |
| `lina` | 李娜 | 论文 A 负责人 | 创建批次、发起确认、提交 |
| `wangqiang` | 王强 | 论文 A 作者 | 作者确认 |
| `chenjing` | 陈静 | 作者 + 实验维护成员 | 确认、登记实验 |
| `zhaolei` | 赵磊 | 外部作者 | 外部作者确认 |
| `sunhao` | 孙浩 | 数据使用者 | 浏览共享目录、申请、下载 |
| `ops` | 周运维 | 系统管理员 | 全局审计、邮件队列 |
| `liumin` | 刘敏 | INST-02 论文负责人 | 对照项目 |
| `zhengkai` | 郑凯 | INST-02 管理员 | 验证跨所越权被拒 |

演示数据：

- 论文 A《面向科研数据汇交的多版本溯源方法研究》：4 位作者（3 内部 + 1 外部）
  - 批次 1：已退回（意见：补充 CUDA 版本）
  - 批次 2：已归档（含环境说明 v2、结果指标 v2）
- 论文 B：INST-02 对照项目（跨所隔离）
- 论文 C：草稿批次
- 孙浩对“实验原始数据 v1”有 7 天 / 5 次授权（已下载 1 次），对“图3 对比曲线 v1”有一条待审批申请

---

## 功能概览

- **论文与作者**：论文元数据、作者顺序、内部/外部作者、维护成员授权
- **材料版本**：8 类材料（代码/原始数据/配置/日志/结果/图表/说明/数据字典），版本只增不改，SHA-256 校验
- **实验追溯**：结果 → 运行 → 代码/数据/配置/日志版本全链路
- **汇交批次**：草稿、冻结、作者确认、提交、受理、审核、退回、归档、撤回
- **两轮汇交**：退回后新建下一轮，历史版本与审核意见完整保留
- **受控共享**：访问申请、管理员审批、限时/限次授权、下载登记、撤销
- **组织与权限**：研究所、人员、任职有效期、账号、角色授予/撤销
- **审计与通知**：关键动作审计日志、站内通知、邮件发件箱
- **管理员视图**：待审核批次、访问申请、全局审计、邮件队列

---

## 项目结构

```
.
├─ app/                     Flask 应用
│  ├─ blueprints/           auth / main / papers / batches / experiments /
│  │                        access / org / admin
│  ├─ templates/            Jinja2 模板
│  ├─ static/               Bootstrap 与自定义样式
│  ├─ config.py             配置（环境变量）
│  ├─ db.py                 连接、查询、事务
│  ├─ security.py           登录态与权限判断
│  └─ utils.py              上传、格式化、提示
├─ db/
│  ├─ 01_schema.sql         28 张表与约束
│  ├─ 02_views.sql          8 个视图
│  ├─ 03_functions.sql      26 个业务函数、1 个存储过程+ 21 个触发器函数
│  ├─ 04_triggers.sql       26 个触发器
│  ├─ 05_indexes.sql        31 个查询索引
│  ├─ 06_seed.sql           演示数据
│  ├─ 07_queries.sql        Q1–Q10 代表性查询
│  └─ 08_explain.sql        E1–E7 执行计划
├─ scripts/
│  ├─ init_db.py            建库 / 重置 / 生成演示文件
│  └─ gen_bench.py          生成压测库 srdp_bench
├─ tests/                   pytest 测试
├─ docs/项目报告.md          课程报告
├─ run.py                   开发启动入口
├─ requirements.txt
└─ .env.example
```

---

## 数据库设计要点

- **28 张表**：组织人员、论文作者、文件、材料版本、实验、批次、确认、审核、访问授权、审计、通知、邮件。
- **8 个视图**：批次进度、汇交总览、确认明细、作者待办、未完成论文、结果追溯、材料版本、授权状态。
- **1 个存储过程与 16 个业务写函数**：所有写业务统一返回 `op_result(ok, code, message)`。
- **26 个触发器**：
  - 批次状态机、冻结保护、草稿删除限制；
  - 作者/材料/实验快照回填与跨论文校验；
  - 材料版本、论文版本、审核记录、审计日志只增不改；
  - 授权必须来自已批准申请；
  - 关键动作自动审计。
- **31 个查询索引**：含多个部分索引（`WHERE is_current`、`WHERE revoked_at IS NULL`、`WHERE NOT is_read`）。

应用负责会话、操作范围和文件传输。数据库负责约束、快照、状态流转和审计。数据库直连账户应限制为受信人员使用。

---

## 测试

测试使用独立数据库 `srdp_test`，不会污染演示库。

```powershell
python -m pytest -q
```

预期输出：

```
39 passed
```

覆盖：

- 完整流程：草稿 → 4 作者确认 → 提交 → 跨所越权 → 受理 → 退回校验 → 归档
- 约束兜底：冻结快照、非法状态流转、不可变历史、快照回填、跨论文材料、授权来源
- 权限边界：维护成员无确认权、跨所管理员不能审批、无关用户 403
- 并发：并发提交、并发建批次、并发下载限额

可通过环境变量 `SRDP_TEST_DATABASE_URL` 指向其他测试库。

---

## 性能验证

演示库数据量小，优化器会偏向全表扫描。为验证索引效果，项目提供独立压测库：

```powershell
python scripts/gen_bench.py
psql -d srdp_bench -f db/08_explain.sql
```

压测库规模（约 16 秒生成）：

| 对象 | 行数 |
| --- | --- |
| 论文 | 3,003 |
| 材料版本 | 24,019 |
| 汇交批次 | 3,003 |
| 实验结果 | 9,003 |
| 审计日志 | 231,250 |

实测（默认计划 vs 关闭索引扫描）：

| 用例 | 命中索引 | 无索引 | 提升 |
| --- | --- | --- | --- |
| 论文列表 | 0.037 ms | 0.549 ms | ~15× |
| 作者待办（部分索引） | 0.344 ms | 2.393 ms | ~7× |
| 审计日志按对象查询 | 0.086 ms | 152.057 ms | ~1768× |
| 材料最新版本 | 0.050 ms | — | — |
| 实验追溯 | 0.398 ms | 16.564 ms | ~42× |

详细计划与索引说明见 `db/08_explain.sql` 和报告第 8 章。

---

## 常用命令

```powershell
# 重建演示库（会清空 srdp schema）
python scripts/init_db.py

# 只建库执行 SQL，不生成演示文件
python scripts/init_db.py --no-files

# 库已存在，仅重建 schema
python scripts/init_db.py --skip-create

# 跑测试
python -m pytest -q

# 重建压测库
python scripts/gen_bench.py

# 执行代表性查询（示例参数）
psql -d srdp -v batch_id=2 -v paper_id=1 -v person_id=5 -f db/07_queries.sql
```

---

## 配置

复制 `.env.example` 为 `.env`（可选）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql://postgres@localhost:5432/srdp` | 数据库连接串 |
| `SECRET_KEY` | `srdp-dev-secret-change-me` | Flask 会话密钥，部署时务必更换 |
| `SRDP_SEARCH_PATH` | `srdp,public` | 连接时 `search_path` |
| `SRDP_UPLOAD_DIR` | `./uploads` | 上传文件目录 |
| `SRDP_MAX_UPLOAD_MB` | `200` | 单次上传大小上限 |
| `SRDP_TEST_DATABASE_URL` | `postgresql://postgres@localhost:5432/srdp_test` | 测试库 |
| `SRDP_BENCH_DATABASE_URL` | `postgresql://postgres@localhost:5432/srdp_bench` | 压测库 |

---

## 常见问题

**1. 提示找不到 `libpq` 或 `psycopg` 连接失败**

`app/pglib.py` 会自动尝试常见安装路径。若 PostgreSQL 装在非默认目录，请设置：

```powershell
$env:PATH = "C:\Program Files\PostgreSQL\17\bin;$env:PATH"
```

**2. `psql` 输出中文乱码**

```powershell
chcp 65001
$env:PGCLIENTENCODING = "UTF8"
$env:PYTHONIOENCODING = "utf-8"
```

**3. 登录后页面 500 / 数据库不存在**

重新执行 `python scripts/init_db.py`。该脚本会创建 `srdp` 库并重建 schema。

**4. 端口 5000 被占用**

修改 `run.py` 中的 `port`，或设置环境变量后自行启动。

**5. 测试连到了演示库**

测试夹具会显式覆盖 `DATABASE_URL` 为 `srdp_test`。若自行编写脚本，请确认在导入 `app.config` 前设置环境变量，或直接覆盖 `app.config["DATABASE_URL"]`。

---

## 许可与说明

本项目为数据库系统概论课程大作业，演示数据均为虚构。生产部署前请更换 `SECRET_KEY`、限制数据库权限、启用 HTTPS，并将上传目录替换为对象存储。
