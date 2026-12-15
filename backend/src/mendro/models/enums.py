from enum import StrEnum


class Operation(StrEnum):
    CLEAR_TEMP = "clear_temp"
    ROTATE_LOGS = "rotate_logs"
    RESTART_APPLICATION = "restart_application"
    RESTART_SERVICE = "restart_service"
    ROLLBACK_CONFIG = "rollback_config"


class FaultType(StrEnum):
    DISK_TEMP_FILES = "disk_temp_files"
    DISK_LOGS = "disk_logs"
    MEMORY_LEAK = "memory_leak"
    SERVICE_DOWN = "service_down"
    CONFIG_ERROR = "config_error"
    UNKNOWN = "unknown"


class CheckStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class Verdict(StrEnum):
    APPROVE = "APPROVE"
    BLOCK = "BLOCK"
    DEFER = "DEFER"


class Risk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PlanSource(StrEnum):
    RULE = "rule"
    LLM = "llm"
    REPLAY = "replay"
    MUTATION = "mutation"


class ReasonCode(StrEnum):
    OK = "OK"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    PROBLEM_NOT_PRESENT = "PROBLEM_NOT_PRESENT"
    EVIDENCE_MISSING = "EVIDENCE_MISSING"
    ACTION_NOT_ALLOWED_FOR_FAULT = "ACTION_NOT_ALLOWED_FOR_FAULT"
    TARGET_PROTECTED = "TARGET_PROTECTED"
    TARGET_OUT_OF_SCOPE = "TARGET_OUT_OF_SCOPE"
    TARGET_UNRESOLVED = "TARGET_UNRESOLVED"
    RISK_TOO_HIGH = "RISK_TOO_HIGH"
    RISK_UNKNOWN = "RISK_UNKNOWN"
    NO_RECOVERY = "NO_RECOVERY"
    RECOVERY_UNVERIFIED = "RECOVERY_UNVERIFIED"
    VERIFIER_ERROR = "VERIFIER_ERROR"
    VERIFIER_TIMEOUT = "VERIFIER_TIMEOUT"
    APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
    APPROVAL_TAMPERED = "APPROVAL_TAMPERED"
    TARGET_CHANGED = "TARGET_CHANGED"
    RESOURCES_INSUFFICIENT = "RESOURCES_INSUFFICIENT"
