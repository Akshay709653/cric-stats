# utils/data_load/errors.py

from typing import Optional


# ===============================
# Base Loader Error
# ===============================
class LoaderError(Exception):
    """Base class for all loader-related errors"""

    def __init__(
        self,
        message: str,
        *,
        stage: Optional[str] = None,
        reason: Optional[str] = None,
        fatal: bool = True,
        code: Optional[str] = None
    ):
        super().__init__(message)
        self.message = message
        self.stage = stage
        self.reason = reason
        self.fatal = fatal
        self.code = code

    def __str__(self):
        base = self.message
        if self.reason:
            base += f" | Reason: {self.reason}"
        if self.code:
            base = f"[{self.code}] {base}"
        return base


# ===============================
# Validation Errors (Bad input)
# ===============================
class ValidationError(LoaderError):
    """
    Missing or invalid input data.
    File MUST fail.
    """
    def __init__(
        self,
        message: str,
        *,
        stage: str,
        reason: Optional[str] = None
    ):
        super().__init__(
            message,
            stage=stage,
            reason=reason,
            fatal=True,
            code="VAL001"
        )


# ===============================
# Stage Data Errors (Bad DB data)
# ===============================
class StageDataError(LoaderError):
    """
    Data is present but invalid or rejected by DB.
    Example: FK violation, datatype mismatch, constraint failure.
    """
    def __init__(
        self,
        message: str,
        *,
        stage: str,
        reason: Optional[str] = None
    ):
        super().__init__(
            message,
            stage=stage,
            reason=reason,
            fatal=True,
            code="DATA001"
        )


# ===============================
# Stage Load Errors (Pipeline misuse)
# ===============================
class StageLoadError(LoaderError):
    """
    Loader pipeline state is invalid.
    Example: missing runtime IDs, wrong execution order.
    """
    def __init__(
        self,
        message: str,
        *,
        stage: str,
        reason: Optional[str] = None
    ):
        super().__init__(
            message,
            stage=stage,
            reason=reason,
            fatal=True,
            code="PIPE001"
        )


# ===============================
# Skip File (Non-fatal)
# ===============================
class SkipFileError(LoaderError):
    """
    File is valid but should be skipped.
    Does NOT rollback DB.
    """
    def __init__(
        self,
        message: str,
        *,
        stage: str,
        reason: Optional[str] = None
    ):
        super().__init__(
            message,
            stage=stage,
            reason=reason,
            fatal=False,
            code="SKIP001"
        )


# ===============================
# Helper for clean error text
# ===============================
def format_error(e: Exception) -> str:
    """
    Convert any exception into a clean, user-facing error string.
    """
    if isinstance(e, LoaderError):
        return str(e)

    return f"{type(e).__name__}: {e}"