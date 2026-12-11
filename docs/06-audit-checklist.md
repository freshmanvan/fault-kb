# 06 · 审计埋点清单（I1-5）

> 审计是本系统**不可裁剪**的一部分（方案 11）：出了事故要能回答"谁、什么时候、改了什么、从哪来"。
> 这里规定动作命名、事务语义、以及每类操作的埋点要求。

## 1. 三条纪律

| 纪律 | 具体做法 | 违反后果 |
|---|---|---|
| 动作名唯一登记 | 全部动作写在 `app/core/audit.py::AUDIT_ACTIONS`，未登记的动作 `build_audit_row` 直接抛 `KeyError` | 拼错的埋点等于没埋，事后查不到 |
| 失败也要留痕 | 登录失败 / 越权 / 敏感操作失败用 `audit_isolated()`（独立事务立即提交） | 用同事务 `audit()` 时，异常一回滚审计就没了 |
| 快照只留变化 | `diff_snapshot(before, after)` 只留变化字段，单值 >200 字符截断 | 一条审计塞进整篇 Word 正文，表迅速膨胀 |

数据库层再加一道：`audit_log` 上有 `trg_audit_log_append_only` 触发器（迁移 `0002`），
`UPDATE` / `DELETE` / `TRUNCATE` 一律报错 —— **写错了也改不了**，所以入口只留一个。

## 2. 两种写入方式

```python
from app.core.audit import audit, audit_isolated, diff_snapshot

# ① 同事务：业务提交才留痕（大多数成功路径用它）
before, after = diff_snapshot(old_doc, new_doc)
audit(db, "case.publish", actor=user, target_type="case", target_id=case.id,
      before=before, after=after)

# ② 独立事务：业务回滚也要留痕（失败路径、安全事件用它）
audit_isolated("auth.login_failed", actor=user, target_type="sys_user",
               target_id=user.id, after={"failed_count": n})

# ③ 越权：db 传 None 即为独立事务，自动带上当前请求的 path/method
audit_denied(None, user, "需要角色 ('manager',)，实际 employee")
```

`trace_id` / `ip` / `ua` 由中间件写入请求上下文，**不用逐层传参**；
经 Caddy 反代时自动取 `X-Forwarded-For` 第一跳。

## 3. 动作清单与埋点要求

图例：**事务** `同` = 跟业务同事务；`独` = 独立事务（失败也留痕）。

| 动作 | 说明 | 事务 | 快照 | 触发点 | 状态 |
|---|---|---|---|---|---|
| `auth.login` | 登录成功 | 同 | — | `POST /auth/login` | ✅ |
| `auth.login_failed` | 密码错误 | 独 | — | 同上（含失败计数与锁定标记） | ✅ |
| `auth.login_blocked` | 账号禁用/锁定后尝试登录 | 独 | — | 同上 | ✅ |
| `auth.denied` | 越权被拒 | 独 | — | `require_role()` 统一拦截 | ✅ |
| `auth.logout` | 退出登录 | 同 | — | 会话接口（若前端提供） | ⬜ 无接口 |
| `user.create` / `user.update` / `user.disable` / `user.change_role` | 账号与角色变更 | 同 | ✅ | 管理员用户管理 | ⬜ I3 |
| `user.reset_password` | 重置密码（**不记密码本身**） | 同 | — | 管理员操作 | ⬜ I3 |
| `doc.upload` | 上传文档 | 同 | — | `POST /files`、`POST /imports/word` | ⬜ I2 |
| `doc.parse` / `doc.parse_failed` | 解析成功 / 失败 | 同 / 独 | — | 解析任务 | ⬜ I2 |
| `doc.delete` | 删除文档（软删） | 同 | ✅ | `DELETE /knowledge/documents/{id}` | ⬜ I2 |
| `doc.reindex` | 重建索引 | 同 | ✅ | 运维操作 | ⬜ I2 |
| `case.create` / `case.update` / `case.submit` / `case.publish` / `case.reject` / `case.archive` | 案例全生命周期 | 同 | ✅（发布/驳回/归档必填） | `/cases/*` | ⬜ I3 |
| `feedback.submit` | 一线对三方案的反馈 | 同 | — | `POST /sessions/{id}/feedback` | ⬜ I4 |
| `knowledge_task.close` | 知识任务办结 | 同 | ✅ | 管理员闭环 | ⬜ I5 |
| `job_standard.update` | 岗位标准变更 | 同 | ✅ | 管理端 | ⬜ I3 |
| `config.update` / `threshold.update` | 系统配置 / 预警阈值 | 同 | ✅ | 管理端 | ⬜ I6 |
| `inspection.submit` | 点检提交 | 同 | — | `/inspection/*` | ⬜ I7 |

## 4. 新增一个埋点的标准动作（四步）

1. 在 `AUDIT_ACTIONS` 登记：`"case.publish": AuditAction("发布案例", need_snapshot=True)`；
   失败路径记得 `tx="isolated"`；
2. 在业务写操作处调用 `audit()` 或 `audit_isolated()`；
3. 改动前先取旧值，用 `diff_snapshot()` 只留变化字段；
4. 跑 `python -m pytest tests/test_audit.py` —— 会**扫描 `app/` 下所有审计调用**，
   动作名没登记就直接失败（这条测试是埋点不失效的保证）。

## 5. 敏感操作清单（必须有审计，缺一即验收不过）

| 敏感操作 | 为什么敏感 | 必填字段 |
|---|---|---|
| 登录 / 登录失败 / 锁定 | 账号被盗用的第一现场 | 账号、IP、UA、trace_id |
| 越权访问被拒 | 内部人员试探权限边界 | 账号、角色、path、method |
| 角色变更、禁用账号 | 权限本身被改动 | before/after 角色与状态 |
| 重置密码 | 可能被用来接管账号 | 操作者、目标账号（**不记密码**） |
| 案例发布 / 驳回 / 归档 | 直接影响一线操作依据 | before/after 状态、审核人 |
| 知识文档删除 / 重建索引 | 会让知识消失或检索结果突变 | before 快照、影响条数 |
| 预警阈值 / 系统配置变更 | 影响全员可见的判断口径 | before/after 键值 |

## 6. 怎么验证

```powershell
cd services\api
# 单元（含动作名扫描）：不需要数据库
..\..\.venv\Scripts\python.exe -m pytest tests\test_audit.py -q

# 连库（含 append-only 触发器验证）
$env:KB_TEST_WITH_DB='1'; ..\..\.venv\Scripts\python.exe -m pytest tests\test_audit.py tests\test_auth_api.py -q

# 手工看一眼最近的登录审计
..\..\.venv\Scripts\python.exe -c "from app.db import session_scope; from sqlalchemy import text; s=session_scope(); db=s.__enter__(); print(db.execute(text(\"select action, actor_id, ip, trace_id, created_at from audit_log order by id desc limit 10\")).all()); s.__exit__(None,None,None)"
```
