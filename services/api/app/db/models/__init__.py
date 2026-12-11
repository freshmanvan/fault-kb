"""模型汇总：**导入即注册**，Alembic 与测试都通过它拿到完整 metadata。"""

from app.db.models.case import CaseStep, CaseVersion, FaultCase
from app.db.models.diagnosis import (
    DiagnosisCandidate,
    DiagnosisEvidence,
    DiagnosisMessage,
    DiagnosisSession,
    Feedback,
)
from app.db.models.identity import SysSession, SysUser
from app.db.models.inspection import InspectionFile, InspectionMessage, InspectionSession
from app.db.models.knowledge import (
    Document,
    DocumentChunk,
    DocumentSection,
    FileObject,
    ImportItem,
    ImportTask,
)
from app.db.models.workflow import (
    AlertInstance,
    AlertRule,
    AuditLog,
    Device,
    FaultEvent,
    Job,
    JobStandard,
    KnowledgeTask,
    OutboxEvent,
    ReviewTask,
    SysConfig,
)

__all__ = [
    "AlertInstance",
    "AlertRule",
    "AuditLog",
    "CaseStep",
    "CaseVersion",
    "Device",
    "DiagnosisCandidate",
    "DiagnosisEvidence",
    "DiagnosisMessage",
    "DiagnosisSession",
    "Document",
    "DocumentChunk",
    "DocumentSection",
    "FaultCase",
    "FaultEvent",
    "Feedback",
    "FileObject",
    "ImportItem",
    "ImportTask",
    "InspectionFile",
    "InspectionMessage",
    "InspectionSession",
    "Job",
    "JobStandard",
    "KnowledgeTask",
    "OutboxEvent",
    "ReviewTask",
    "SysConfig",
    "SysSession",
    "SysUser",
]
