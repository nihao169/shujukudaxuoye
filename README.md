# 书序 · 图书借阅管理系统

数据库系统课程大作业。使用 Flask + Jinja2 + PyMySQL + MySQL，实现管理员与读者两种角色、六张业务表及完整借还流程。

仓库：[nihao169/shujukudaxuoye](https://github.com/nihao169/shujukudaxuoye)。详细设计见 [架构设计文档](架构设计文档.md)。

首次部署、日常启动、停止重启及测试库配置见 [部署与启动指南](docs/部署与启动指南.md)。

## 已实现功能

- 登录退出，管理员创建读者、修改姓名与正常/挂起状态，后端校验角色与数据归属。
- 书名、作者包含检索；同时填写时取交集；逐副本展示位置、状态和在架数量。
- 分类、图书、副本的新增、修改、删除；引用存在时拒绝删除，保留借阅和罚金历史。
- 管理员办理借还书；正常读者最多同时借 5 本，借期 30 个自然日。
- 读者续借本人记录，管理员可代办；未逾期且未续借时从原应还日期加 30 天。
- 本人/全馆借阅、逾期、罚金查询；逾期按 0.10 元/天计算，到期日归还不罚款。
- 归还时结算，重复归还不重复生成罚金；管理员确认线下缴费后标记已缴。
- 参数化 SQL、密码哈希、CSRF、统一事务和行锁、错误提示与业务日志。

## 本机直接运行

本次开发已创建 `.venv`、本机独立 MySQL 实例及被 Git 忽略的 `.local/demo.json`。在当前电脑的项目目录执行：

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py
```

也可使用 `启动系统.ps1`。访问 [http://127.0.0.1:5000](http://127.0.0.1:5000)。若该地址已经可访问，无须重复启动。Web 服务按 Ctrl+C 停止；此次后台启动的服务没有终端窗口时，可在任务管理器中通过命令行 `scripts/run_local.py` 识别对应进程后停止，避免结束其他 Python 任务。

本机独立数据库监听 `127.0.0.1:3307`，演示库为 `library_demo`，测试库为 `library_test`。启动器可以根据 `.local/runtime.json` 重启已经初始化的独立实例，但不会初始化、覆盖或清空数据库。

**本机配置和数据库数据不在 Git 中。** 临时数据目录可能被系统清理；换电脑或目录丢失时，按下一节重新安装和初始化。不得将 `.local` 里的连接密码发到仓库。

## 在另一台电脑安装

要求 Python 3.10+、MySQL 8.0.16+；Windows 推荐 MySQL 8.0。以下 PowerShell 命令均在项目根目录执行。

### 1. 安装依赖

```powershell
git clone https://github.com/nihao169/shujukudaxuoye.git
cd shujukudaxuoye
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

`requirements.txt` 是应用直接依赖，`requirements-dev.txt` 另加 pytest；`requirements-lock.txt` 记录本次验证环境的完整固定版本，包含测试依赖。没有 Node/npm 构建步骤，不依赖远程 CDN。

### 2. 建立空库与独立账号

通过 MySQL 管理员执行以下 SQL，把密码占位符替换为自行选择的密码；不要把真实密码提交到 Git。下面操作只创建新库与账号，不清理已有数据库。

```sql
CREATE DATABASE library_demo CHARACTER SET utf8mb4;
CREATE USER 'library_app'@'127.0.0.1' IDENTIFIED BY '替换为应用数据库密码';
GRANT SELECT, INSERT, UPDATE, DELETE ON library_demo.* TO 'library_app'@'127.0.0.1';
```

如果库已存在，先确认其用途。初始化工具会拒绝非空库，不提供自动覆盖。需要重新演示时建议新建另一个演示库，避免丢失已有记录。

### 3. 配置与初始化

先用有建表权限的数据库管理员初始化空库。`Read-Host -MaskInput` 适用于 PowerShell 7；旧版可使用自己的安全凭据输入方式。

```powershell
$env:SECRET_KEY = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3306'
$env:DB_NAME = 'library_demo'
$env:DB_USER = 'root'
$env:DB_PASSWORD = Read-Host 'MySQL 管理员密码' -MaskInput
$env:APP_TIMEZONE = 'Asia/Shanghai'
.\.venv\Scripts\python.exe scripts/generate_seed.py
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
```

初始化会执行 `sql/01_schema.sql` 和 `sql/02_seed.sql`。后者包含完整密码哈希与相对日期生成的样本；生成命令只更新 SQL 文件，不连接数据库。MySQL DDL 会隐式提交，如果初始化中断可能保留部分表，请检查原因并选择一个新空库重试，不重复向已有数据强行导入。

完成后切换到只有 CRUD 权限的应用账号：

```powershell
$env:DB_USER = 'library_app'
$env:DB_PASSWORD = Read-Host '应用数据库密码' -MaskInput
.\.venv\Scripts\python.exe -m flask --app app:create_app check-db
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:5000 --call app:create_app
```

开发时可改用 `python -m flask --app app:create_app run --host 127.0.0.1`。本机 HTTP 不设置 `COOKIE_SECURE`；对外 HTTPS 部署设置为 `1`，关闭调试模式。本项目本次验收范围为本机课程演示。

环境变量只在当前 PowerShell 进程及其子进程生效，换终端需要重新设置。`.env.example` 是配置项说明，应用不会自动加载 `.env`。`SECRET_KEY` 应在同一部署中保持稳定，重设会使已有会话失效。

## 演示账号与数据

全部为虚构教学账号，统一密码为 **`Library123!`**。这些密码只用于本地演示。

| 账号 | 角色/状态 | 初始用途 |
| --- | --- | --- |
| `admin` | 管理员 | 借还书、馆藏、用户、全馆记录与缴费管理 |
| `r001` | 正常读者 | `LIB0002` 可续借；`LIB0004` 已续借 |
| `r002` | 正常读者 | `LIB0003` 应还日期为种子生成日减 3 天 |
| `r003` | 正常读者 | 有一笔已归还、0.30 元未缴罚金，可用于新借阅 |
| `r004` | 挂起读者 | 可登录查看，但不能新增借阅 |

初始 10 种图书、15 个副本、5 个账号、4 条借阅和1条罚金。`LIB0001` 为在架副本，`LIB0006` 为遗失副本。实际运行会积累新借阅，表中用途描述为种子数据初始状态。

建议演示：管理员借 `LIB0001` 给 `r003` → 读者登录续借 → 管理员归还 → 查看 `r002` 当前逾期 → 归还 `LIB0003` 结算 → 罚金标记已缴。种子生成日当天逾期为 3 天，之后预计金额每天增加；录制前使用新演示库重新生成种子可保持预期画面。

## 运行测试

逐项操作的人工验收步骤、测试数据与结果记录模板见 [实机测试操作手册](docs/实机测试操作手册.md)。

课堂或录屏中同步观察网页操作与 MySQL 表变化，见 [数据库变化展示步骤](docs/数据库变化展示步骤.md)，约 15 分钟，选取部分测试场景。

使用独立 MySQL 测试库，测试会删除该库六张表中的全部测试数据并重新填充，**不要使用演示库或真实库**。测试库名称必须以 `library_test` 开头，且只能包含项目的六张表。

在 MySQL 管理员会话创建 `library_test` 空库与只允许该库 CRUD 的独立测试账号。按上述初始化流程把 `DB_NAME` 暂时设置为 `library_test`，使用有建表权限的账号执行 `init-db`，然后切换为测试账号，安装开发依赖并执行：

```powershell
$env:DB_NAME = 'library_test'
$env:DB_USER = 'library_test'
$env:DB_PASSWORD = Read-Host '测试数据库密码' -MaskInput
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

也可将完整的测试配置 JSON 放到仓库外，设置 `LIBRARY_TEST_CONFIG` 指向它。本机 `.local/test.json` 已配置，直接执行 pytest 即可；它优先于环境变量。没有配置测试库时，数据库集成测试会显示 skipped，不能据此声称已通过完整验证。

测试包括 Flask 测试客户端、真实 InnoDB 集成测试、两个独立连接并发、故障注入和数据库一致性检查。当前结果及浏览器检查记录见 [验证记录](docs/验证记录.md)。

## 代码入口与交接

| 目录/文件 | 作用 |
| --- | --- |
| `app/__init__.py` | 应用工厂、扩展、错误响应与蓝图注册 |
| `app/blueprints/`、`app/forms/` | 页面路由、权限入口与表单校验 |
| `app/services/` | 业务规则、事务边界和查询范围 |
| `app/repositories/` | 参数化 SQL、显式锁定、增删改查 |
| `app/db.py` | 请求连接、READ COMMITTED、提交与回滚 |
| `app/templates/`、`app/static/` | 中文页面、响应式样式与确认提示 |
| `sql/`、`scripts/` | 六表建表、初始化、种子生成和只读诊断 |
| `tests/` | 权限、业务、数据库约束和并发测试 |

报告与 PPT 交接见 [开发交接说明](docs/开发交接说明.md)。未提供课程报告正文、PPT 或视频，这些由 B、C 基于真实系统完成。

## 常见问题

- 启动提示缺少 SECRET_KEY：在启动终端设置该环境变量，或在本机使用已有 `.local/demo.json` 的启动器。
- 数据库暂不可用：检查实例是否启动、端口和账号密码是否正确；本机独立实例使用 3307，普通安装通常使用 3306。
- 端口 5000 已占用：先访问现有服务。需要换端口时使用 Waitress 的 `--listen` 参数，不重复启动多个实例。
- 表单已失效：刷新页面获取新的 CSRF 令牌；不要关闭 CSRF 来绕过。
- 有关联数据无法删除：保留历史，通过挂起账号或副本状态管理；不删除历史规避外键。
- Windows 下 MySQL 数据目录含中文而启动失败：使用英文数据目录重新初始化独立实例，代码目录可保持中文。
- 极端历史数据罚金超过 999.99 元：按架构设计整体拒绝归还，需先评估并升级金额字段，系统不截断金额。

实现参考：[Flask-Login 官方文档](https://flask-login.readthedocs.io/en/latest/)、[PyMySQL 连接与事务接口](https://pymysql.readthedocs.io/en/latest/modules/connections.html)、[MySQL InnoDB 锁定读](https://dev.mysql.com/doc/refman/8.0/en/innodb-locking-reads.html)。
