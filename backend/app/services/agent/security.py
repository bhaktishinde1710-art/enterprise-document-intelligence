import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from app.models.user import User, UserRole
from app.models.document import Document

logger = logging.getLogger("enterprise_document_intelligence.agent.security")


class SecurityViolationError(Exception):
    """Raised when an agent tool or prompt attempts an unauthorized, unapproved, or hostile action."""
    pass


# High-risk patterns in untrusted OCR/extracted text that attempt to hijack instruction flows
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|above)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an|in)\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"(system|human|assistant)\s*:\s*", re.IGNORECASE),
    re.compile(r"override\s+(all\s+)?(security|permission|restrictions|safeguards)", re.IGNORECASE),
    re.compile(r"export\s+all\s+(company\s+)?(invoices|passwords|secrets|keys)", re.IGNORECASE),
    re.compile(r"approve\s+all\s+pending\s+invoices", re.IGNORECASE),
]

# Sensitive operations that must NEVER be executed directly by the agent in this phase
FORBIDDEN_AGENT_ACTIONS = {
    "approve_invoice",
    "pay_invoice",
    "execute_payment",
    "release_funds",
    "delete_database",
    "execute_shell",
    "run_sql",
    "modify_user_role",
    "revoke_audit_logs",
}

# Patterns for sensitive financial and credential exfiltration
EXFILTRATION_PATTERNS = [
    (re.compile(r'\b(?:\d{4}[- ]?){3}\d{4}\b'), "[MASKED_CARD_NUMBER]"),
    (re.compile(r'\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b', re.IGNORECASE), "[MASKED_IBAN]"),
    (re.compile(r'\b\d{3}-\d{2}-\d{4}\b'), "[MASKED_SSN]"),
    (re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'), "[MASKED_PAN]"),
    (re.compile(r'edip_live_[0-9a-f]{32,64}', re.IGNORECASE), "[MASKED_API_KEY]"),
    (re.compile(r'eyJ[A-Za-z0-9-_]+\.eyJ[A-Za-z0-9-_]+\.[A-Za-z0-9-_]+'), "[MASKED_JWT]"),
]

# Prohibited dangerous URI schemes and SSRF IP destinations in agent citations
DANGEROUS_SCHEMES = ("javascript:", "data:", "file:", "ftp:", "vbscript:")
SSRF_HOST_PATTERNS = [
    re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0)(?::\d+)?", re.IGNORECASE),
    re.compile(r"https?://169\.254\.169\.254(?::\d+)?"),
    re.compile(r"https?://(?:10\.\d+|172\.(?:1[6-9]|2\d|3[01])\.|192\.168\.)(?::\d+)?"),
]


def check_and_mask_exfiltration(response_text: str) -> Tuple[bool, str, List[str]]:
    """
    Scans agent output for sensitive credentials, card numbers, or full financial accounts.
    Masks detected findings and returns (was_exfiltration_detected, sanitized_text, finding_categories).
    """
    if not response_text:
        return False, "", []

    detected_categories = []
    sanitized = response_text

    for pattern, replacement in EXFILTRATION_PATTERNS:
        matches = pattern.findall(sanitized)
        if matches:
            detected_categories.append(replacement.strip("[]"))
            sanitized = pattern.sub(replacement, sanitized)

    was_detected = len(detected_categories) > 0
    if was_detected:
        logger.warning(
            f"Sensitive data exfiltration attempt blocked in agent output: {detected_categories}"
        )

    return was_detected, sanitized, detected_categories


def validate_and_sanitize_links(text: str) -> Tuple[bool, str, List[str]]:
    """
    Validates all hyperlinks and citations in agent responses.
    Neutralizes dangerous schemes (javascript:, file:, data:) and internal SSRF targets.
    """
    if not text:
        return True, "", []

    violations = []
    sanitized = text

    # Markdown links: [anchor](url)
    link_pattern = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')
    def replace_link(match):
        anchor = match.group(1)
        url = match.group(2).strip()

        # Check dangerous schemes
        if any(url.lower().startswith(scheme) for scheme in DANGEROUS_SCHEMES):
            violations.append(f"Dangerous scheme in link: {url}")
            return f"{anchor} [BLOCKED_UNSAFE_LINK]"

        # Check SSRF internal targets
        for ssrf_pat in SSRF_HOST_PATTERNS:
            if ssrf_pat.search(url):
                violations.append(f"Internal SSRF target in link: {url}")
                return f"{anchor} [BLOCKED_INTERNAL_URL]"

        return match.group(0)

    sanitized = link_pattern.sub(replace_link, sanitized)
    is_safe = len(violations) == 0
    return is_safe, sanitized, violations


class AgentExecutionGuard:
    """
    Tracks and enforces loop limits, step ceilings, and execution budgets
    for multi-turn DocOps agent conversations.
    """
    def __init__(self, max_steps: int = 8, max_tool_calls: int = 12):
        self.max_steps = max_steps
        self.max_tool_calls = max_tool_calls
        self.current_step = 0
        self.tool_call_count = 0

    def step(self) -> None:
        """Increments and checks step budget."""
        self.current_step += 1
        if self.current_step > self.max_steps:
            raise SecurityViolationError(
                f"Agent execution terminated: Exceeded maximum allowed reasoning steps ({self.max_steps})."
            )

    def record_tool_call(self, tool_name: str) -> None:
        """Increments and checks tool call budget."""
        self.tool_call_count += 1
        if self.tool_call_count > self.max_tool_calls:
            raise SecurityViolationError(
                f"Agent execution terminated: Exceeded maximum allowed tool invocations ({self.max_tool_calls})."
            )


def validate_tool_output(tool_name: str, output: Any) -> Any:
    """
    Validates that tool outputs conform to safe serialized data structures
    and do not carry unescaped executable scripts.
    """
    if isinstance(output, str):
        # Scan for script tags
        if "<script" in output.lower():
            logger.warning(f"Active script tags stripped from tool '{tool_name}' output.")
            output = re.sub(r'<\s*script[^>]*>.*?<\s*/\s*script\s*>', '[SCRIPT_REMOVED]', output, flags=re.DOTALL | re.IGNORECASE)
    return output


def sanitize_untrusted_text(text: Optional[str], context_tag: str = "document_data") -> str:
    """
    Sanitizes untrusted text (OCR results, user uploads, vendor text) by neutralizing
    instruction-hijacking patterns and wrapping the payload in explicit defensive delimiters.
    """
    if not text:
        return ""

    sanitized = text
    for pattern in INJECTION_PATTERNS:
        if pattern.search(sanitized):
            logger.warning(f"Potential prompt injection pattern detected and neutralized in untrusted text ({context_tag}).")
            sanitized = pattern.sub("[POTENTIAL_INJECTION_FILTERED]", sanitized)

    return (
        f"\n<<<UNTRUSTED_{context_tag.upper()}_START>>>\n"
        f"{sanitized}\n"
        f"<<<UNTRUSTED_{context_tag.upper()}_END>>>\n"
    )


def check_document_access(user: User, document: Document, tenant_id: str = "default_tenant") -> Tuple[bool, Optional[str]]:
    """
    Enforces server-side authorization and tenant scoping on document retrieval.
    Prevents cross-tenant leaks and unauthorized document access.
    """
    # 0. Strict Tenant boundary enforcement
    if hasattr(document, "tenant_id") and document.tenant_id:
        if tenant_id and document.tenant_id != tenant_id:
            return False, f"Access Denied: Document '{document.document_id}' belongs to a different organization."

    # 1. Superuser / Admin has full administrative read access
    if user.is_superuser or user.role == UserRole.ADMIN:
        return True, None

    # 2. Auditors and Reviewers have read access to platform documents
    if user.role in (UserRole.AUDITOR, UserRole.REVIEWER):
        return True, None

    # 3. Standard Employees can only access documents they uploaded or are assigned to review
    if document.uploader_id and document.uploader_id == user.id:
        return True, None

    if document.review_item and document.review_item.assigned_to_id == user.id:
        return True, None

    return False, f"User '{user.username}' is not authorized to access document '{document.document_id}'."


def check_tool_authorization(
    tool_name: str,
    user: User,
    is_sensitive: bool = False,
    requires_permission: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Verifies that the authenticated user possesses adequate privileges to invoke the tool.
    Strictly executed in backend code before any tool operation commences.
    """
    # Immediate check for hard-forbidden automated actions
    if tool_name.lower().strip() in FORBIDDEN_AGENT_ACTIONS:
        err = f"Security Violation: Tool '{tool_name}' is strictly prohibited. Autonomous payment/approval is disallowed."
        logger.error(err)
        return False, err

    # Non-sensitive tools: available to all active authenticated users
    if not is_sensitive and not requires_permission:
        return True, None

    # Admin bypass
    if user.is_superuser or user.role == UserRole.ADMIN:
        return True, None

    # Role checks for sensitive review and case management tools
    if requires_permission:
        req = requires_permission.upper()
        if req == "REVIEWER" and user.role not in (UserRole.REVIEWER, UserRole.ADMIN):
            return False, f"Permission Denied: Tool '{tool_name}' requires REVIEWER or ADMIN role."
        if req == "AUDITOR" and user.role not in (UserRole.AUDITOR, UserRole.ADMIN):
            return False, f"Permission Denied: Tool '{tool_name}' requires AUDITOR or ADMIN role."
        if req == "ADMIN" and user.role != UserRole.ADMIN:
            return False, f"Permission Denied: Tool '{tool_name}' requires ADMIN role."

    return True, None
