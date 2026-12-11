"""骨架占位接口：让前端页面在数据为空时也能正常渲染。

**这不是业务实现**，只是把「接口形状」先钉住：
- 返回**真空数据**（空数组 / 零值聚合），不是伪造数据；
- 每个响应带 `X-KB-Scaffold: empty` 头，浏览器 Network 里一眼可辨；
- 仅在 `app_env != 'prod'` 时挂载 —— 生产环境这些路径仍是 404，直到真正实现。

替换计划：I2（文档/知识检索）、I3（案例/岗位标准/知识任务）、I5（审核任务）、
I6（统计与预警）、I7（点检）—— 实现时把对应路由从本文件删除即可。
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentUser

router = APIRouter(tags=["scaffold"])

SCAFFOLD_HEADER = {"X-KB-Scaffold": "empty"}


def _mark(response: Response) -> None:
    for key, value in SCAFFOLD_HEADER.items():
        response.headers[key] = value


@router.get("/cases", summary="[占位] 案例列表（I3 实现）")
def list_cases(
    response: Response,
    user: CurrentUser,
    query: str | None = None,
    status: str | None = None,
    fault_type: str | None = None,
) -> list[dict]:
    _mark(response)
    return []


@router.get("/knowledge/documents", summary="[占位] 知识文档列表（I2 实现）")
def list_knowledge_documents(
    response: Response,
    user: CurrentUser,
    library_type: str = Query(default="TEST_CASE"),
    query: str | None = None,
    status: str | None = None,
) -> list[dict]:
    _mark(response)
    return []


@router.get("/knowledge/search", summary="[占位] 知识检索（I2 实现）")
def search_knowledge(
    response: Response,
    user: CurrentUser,
    query: str = Query(default=""),
    library_type: str | None = None,
) -> list[dict]:
    _mark(response)
    return []


@router.get("/analytics/faults", summary="[占位] 故障统计（I6 实现）")
def fault_analytics(response: Response, user: CurrentUser) -> dict:
    _mark(response)
    return {
        "total_events": 0,
        "resolved_events": 0,
        "resolution_rate": 0.0,
        "by_fault_type": [],
        "by_device": [],
        "by_process": [],
        "monthly": [],
        "top_faults": [],
    }


@router.get("/alerts", summary="[占位] 预警列表（I6 实现）")
def list_alerts(response: Response, user: CurrentUser) -> list[dict]:
    _mark(response)
    return []


@router.get("/review-tasks", summary="[占位] 审核/辅助任务（I5 实现）")
def list_review_tasks(response: Response, user: CurrentUser) -> list[dict]:
    _mark(response)
    return []


@router.get("/job-standards", summary="[占位] 岗位标准列表（I3 实现）")
def list_job_standards(
    response: Response, user: CurrentUser, query: str | None = None
) -> list[dict]:
    _mark(response)
    return []


@router.get("/knowledge-tasks", summary="[占位] 知识任务列表（I3 实现）")
def list_knowledge_tasks(
    response: Response, user: CurrentUser, status: str = Query(default="PENDING")
) -> list[dict]:
    _mark(response)
    return []


@router.get("/inspection/sessions", summary="[占位] 点检会话列表（I7 实现）")
def list_inspection_sessions(response: Response, user: CurrentUser) -> list[dict]:
    _mark(response)
    return []
