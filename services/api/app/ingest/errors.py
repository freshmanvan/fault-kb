"""入库错误类型。

解析/切片失败必须给出**人能看懂的原因**（进 `document.parse_error`），
因为这是管理员唯一能看到的线索：是文件坏了、加密了、还是格式不支持。
"""

from __future__ import annotations


class IngestError(RuntimeError):
    """解析/切片阶段的业务异常（对前端呈现为 `code=PARSE_FAILED`）。"""

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def as_text(self) -> str:
        return f"{self.message}（{self.hint}）" if self.hint else self.message
