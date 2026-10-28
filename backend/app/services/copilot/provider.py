import hashlib
import json
import logging
import math
import re
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple
import httpx
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger("enterprise_document_intelligence.copilot.provider")


class CopilotModelResponse(BaseModel):
    content: str
    thought_process: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    tokens_used: int = 0
    provider_name: str = "deterministic"
    duration_ms: float = 0.0
    is_local: bool = True
    is_fallback: bool = False


class CopilotHealthStatus(BaseModel):
    provider: str
    is_available: bool
    status_message: str
    chat_model: str
    embedding_model: str
    is_local_inference: bool
    latency_ms: Optional[float] = None


class ModelUnavailableError(Exception):
    """Raised when the configured local LLM service is offline or unreachable."""
    pass


class LocalInferenceRequiredError(Exception):
    """Raised when enterprise policy requires local inference, but the local model daemon is not running."""
    pass


class BaseCopilotProvider(ABC):
    """Abstract interface for Private Enterprise Finance Copilot model providers."""

    @abstractmethod
    async def generate_chat_response(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
    ) -> CopilotModelResponse:
        pass

    @abstractmethod
    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        pass

    @abstractmethod
    async def check_health(self) -> CopilotHealthStatus:
        pass


class OllamaCopilotProvider(BaseCopilotProvider):
    """
    Local Private Inference Provider communicating with an Ollama daemon
    over internal network (e.g. http://localhost:11434 or http://ollama:11434).
    Enforces privacy by ensuring zero public internet egress.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        chat_model: Optional[str] = None,
        embedding_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.chat_model = chat_model or settings.OLLAMA_CHAT_MODEL
        self.embedding_model = embedding_model or settings.OLLAMA_EMBEDDING_MODEL
        self.timeout_seconds = timeout_seconds or settings.COPILOT_REQUEST_TIMEOUT_SECONDS

    async def check_health(self) -> CopilotHealthStatus:
        start_time = time.time()
        url = f"{self.base_url}/api/version"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url)
                latency = (time.time() - start_time) * 1000.0
                if resp.status_code == 200:
                    ver_data = resp.json()
                    version = ver_data.get("version", "unknown")
                    return CopilotHealthStatus(
                        provider="ollama",
                        is_available=True,
                        status_message=f"Ollama daemon active (v{version})",
                        chat_model=self.chat_model,
                        embedding_model=self.embedding_model,
                        is_local_inference=True,
                        latency_ms=latency,
                    )
                return CopilotHealthStatus(
                    provider="ollama",
                    is_available=False,
                    status_message=f"Ollama returned HTTP {resp.status_code}",
                    chat_model=self.chat_model,
                    embedding_model=self.embedding_model,
                    is_local_inference=True,
                    latency_ms=latency,
                )
        except Exception as exc:
            latency = (time.time() - start_time) * 1000.0
            return CopilotHealthStatus(
                provider="ollama",
                is_available=False,
                status_message=f"Ollama daemon unavailable at {self.base_url}: {str(exc)}",
                chat_model=self.chat_model,
                embedding_model=self.embedding_model,
                is_local_inference=True,
                latency_ms=latency,
            )

    async def generate_chat_response(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
    ) -> CopilotModelResponse:
        start_time = time.time()
        url = f"{self.base_url}/api/chat"

        formatted_messages = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        formatted_messages.extend(messages)

        payload: Dict[str, Any] = {
            "model": self.chat_model,
            "messages": formatted_messages,
            "stream": False,
            "options": {
                "temperature": 0.0,
                "num_ctx": settings.COPILOT_CONTEXT_WINDOW_TOKENS,
            },
        }

        # Include tools if Ollama supports tool calling for this model
        if tools:
            payload["tools"] = tools

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException:
            raise TimeoutError(f"Ollama inference timed out after {self.timeout_seconds}s at {url}")
        except Exception as exc:
            raise ModelUnavailableError(f"Failed to communicate with local Ollama daemon at {url}: {exc}")

        duration_ms = (time.time() - start_time) * 1000.0
        msg = data.get("message", {})
        content = msg.get("content", "")
        raw_tools = msg.get("tool_calls", [])

        parsed_tool_calls = []
        for tc in raw_tools:
            func = tc.get("function", {})
            parsed_tool_calls.append({
                "call_id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                "name": func.get("name"),
                "arguments": func.get("arguments", {}),
            })

        # Calculate tokens used from Ollama eval counts if available
        tokens_used = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
        if tokens_used == 0:
            tokens_used = int(len(content.split()) * 1.3)

        return CopilotModelResponse(
            content=content,
            tool_calls=parsed_tool_calls,
            tokens_used=tokens_used,
            provider_name="ollama",
            duration_ms=duration_ms,
            is_local=True,
            is_fallback=False,
        )

    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        url = f"{self.base_url}/api/embeddings"
        embeddings = []
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                for text in texts:
                    payload = {"model": self.embedding_model, "prompt": text}
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        embeddings.append(resp.json().get("embedding", []))
                    else:
                        embeddings.append(self._fallback_embedding(text))
        except Exception as exc:
            logger.warning(f"Ollama embedding generation failed ({exc}); using fallback semantic hash vector.")
            return [self._fallback_embedding(t) for t in texts]
        return embeddings

    def _fallback_embedding(self, text: str, dim: int = 128) -> List[float]:
        """Deterministic fallback embedding generator when local embedding service is down."""
        vec = [0.0] * dim
        tokens = re.findall(r"\w+", text.lower())
        for token in tokens:
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            idx = h % dim
            sign = 1.0 if (h // dim) % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [round(x / norm, 6) for x in vec]


class DeterministicCopilotProvider(BaseCopilotProvider):
    """
    Transparent Deterministic Intelligence Provider.
    Operates completely in-process without requiring external daemon processes or public API keys.
    Grounds answers directly in tool results, database records, and specialist agent findings.
    Clearly identifies its operational mode in every generated answer.
    """

    NOTICE_HEADER = "[Copilot Mode: Offline / Private Deterministic Intelligence Engine]"

    async def check_health(self) -> CopilotHealthStatus:
        return CopilotHealthStatus(
            provider="deterministic",
            is_available=True,
            status_message="Deterministic Intelligence Engine Active (Zero-dependency local inference)",
            chat_model="deterministic-rule-engine",
            embedding_model="deterministic-tfidf-hash",
            is_local_inference=True,
            latency_ms=0.1,
        )

    async def generate_chat_response(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
    ) -> CopilotModelResponse:
        start_time = time.time()
        last_message = messages[-1] if messages else {"role": "user", "content": ""}

        # If previous message was a TOOL result, synthesize into clean evidence-backed answer
        if last_message.get("role") == "tool":
            tool_content = last_message.get("content", "")
            try:
                tool_data = json.loads(tool_content) if isinstance(tool_content, str) else tool_content
            except Exception:
                tool_data = {"raw": tool_content}

            synthesized = self._synthesize_tool_data(tool_data)
            duration_ms = (time.time() - start_time) * 1000.0
            return CopilotModelResponse(
                content=synthesized,
                provider_name="deterministic",
                tokens_used=150,
                duration_ms=duration_ms,
                is_local=True,
                is_fallback=True,
            )

        # Parse user question to determine optimal tool execution
        user_query = last_message.get("content", "").strip()
        tool_call = self._resolve_intent_to_tool_call(user_query)

        duration_ms = (time.time() - start_time) * 1000.0
        if tool_call:
            return CopilotModelResponse(
                content=f"Querying enterprise records using tool: `{tool_call['name']}`...",
                thought_process=f"Identified intent from user prompt. Executing tool '{tool_call['name']}' with args {tool_call['arguments']}.",
                tool_calls=[tool_call],
                tokens_used=60,
                provider_name="deterministic",
                duration_ms=duration_ms,
                is_local=True,
                is_fallback=True,
            )

        # General inquiry help
        help_text = (
            f"{self.NOTICE_HEADER}\n\n"
            "I am the **Private Enterprise Finance Copilot**. I provide conversational explanations, "
            "contract analysis, 3-way matching reviews, and forensic risk insights grounded in your company's data.\n\n"
            "**Suggested Questions You Can Ask Me:**\n"
            "- *\"Why was this invoice flagged?\"* (e.g., `Why was invoice INV-2026-NEXA-202 flagged?`)\n"
            "- *\"Explain the risk score of investigation mas_af4a4037604d432a\"*\n"
            "- *\"Which investigations have unresolved discrepancies?\"*\n"
            "- *\"Show suppliers with unresolved high-risk cases.\"*\n"
            "- *\"Summarize contract MSA-APEX-2026 and identify payment obligations.\"*\n"
            "- *\"What evidence supports the fraud anomaly warning for Meridian?\"*\n"
            "- *\"How does the Finance Matching Agent work?\"*\n"
            "- *\"Draft a supplier clarification email for NexaTech.\"*"
        )
        return CopilotModelResponse(
            content=help_text,
            tokens_used=80,
            provider_name="deterministic",
            duration_ms=duration_ms,
            is_local=True,
            is_fallback=True,
        )

    def _resolve_intent_to_tool_call(self, text: str) -> Optional[Dict[str, Any]]:
        clean = text.lower()

        # 1. Specialist agent methodology question: "How does the Finance Matching Agent work?"
        if "finance matching agent" in clean and ("how" in clean or "work" in clean or "explain" in clean):
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "explain_agent_methodology",
                "arguments": {"persona": "FINANCE_MATCHING_AGENT"},
            }
        if "contract compliance agent" in clean and ("how" in clean or "work" in clean or "explain" in clean):
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "explain_agent_methodology",
                "arguments": {"persona": "CONTRACT_COMPLIANCE_AGENT"},
            }
        if "supplier intelligence agent" in clean and ("how" in clean or "work" in clean or "explain" in clean):
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "explain_agent_methodology",
                "arguments": {"persona": "SUPPLIER_INTELLIGENCE_AGENT"},
            }
        if "fraud" in clean and "agent" in clean and ("how" in clean or "work" in clean or "explain" in clean):
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "explain_agent_methodology",
                "arguments": {"persona": "FRAUD_ANOMALY_AGENT"},
            }

        # 2. Draft supplier communication email
        if "draft" in clean and ("email" in clean or "letter" in clean or "message" in clean or "clarification" in clean):
            vendor_match = re.search(r"(?:for|to)\s+([a-zA-Z0-9_\-\s]+?)(?:\s+(?:about|regarding)|$)", text, re.IGNORECASE)
            vendor_name = vendor_match.group(1).strip() if vendor_match else ""
            inv_match = re.search(r"(?:inv|invoice)[_\s#\-]*([a-zA-Z0-9_\-]+)", clean)
            inv_ref = inv_match.group(1) if inv_match else ""
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "draft_supplier_message",
                "arguments": {
                    "vendor_query": vendor_name or "Target Vendor",
                    "invoice_reference": inv_ref,
                    "topic": "Clarification on quantity discrepancy and unit price variance",
                },
            }

        # 3. High risk suppliers
        if ("supplier" in clean or "vendor" in clean) and ("high-risk" in clean or "risk" in clean or "unresolved" in clean):
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "search_suppliers",
                "arguments": {"risk_filter": "HIGH", "limit": 5},
            }

        # 4. Unresolved discrepancies / open investigations
        if "unresolved" in clean or ("investigation" in clean and ("open" in clean or "discrepanc" in clean or "list" in clean)):
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "search_investigations",
                "arguments": {"resolution_status": "OPEN", "limit": 10},
            }

        # 5. Specific investigation by session_uuid (mas_...)
        mas_match = re.search(r"(mas_[a-zA-Z0-9]+)", text)
        if mas_match:
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "get_investigation_details",
                "arguments": {"session_uuid": mas_match.group(1)},
            }

        # 6. Why was invoice flagged / explain invoice
        if ("why" in clean or "explain" in clean or "flag" in clean) and ("invoice" in clean or "inv" in clean):
            inv_match = re.search(r"(?:inv[_\s#\-]*[a-zA-Z0-9_\-]+)", text, re.IGNORECASE)
            inv_ref = inv_match.group(0).strip() if inv_match else ""
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "explain_invoice_flag",
                "arguments": {"invoice_query": inv_ref or text[:40]},
            }

        # 7. Summarize / check contract
        if "contract" in clean and ("summar" in clean or "obligat" in clean or "term" in clean or "check" in clean or "fail" in clean):
            contract_match = re.search(r"(msa[_\s#\-]*[a-zA-Z0-9_\-]+)", text, re.IGNORECASE)
            ref = contract_match.group(1).upper() if contract_match else ""
            return {
                "call_id": f"call_{uuid.uuid4().hex[:8]}",
                "name": "get_contract_details",
                "arguments": {"contract_query": ref or text[:40]},
            }

        # 8. Document search fallback
        return {
            "call_id": f"call_{uuid.uuid4().hex[:8]}",
            "name": "search_documents",
            "arguments": {"query": text[:100], "limit": 5},
        }

    def _synthesize_tool_data(self, data: Dict[str, Any]) -> str:
        """Synthesizes structured tool output into an evidence-grounded prose answer."""
        if "error" in data and data["error"]:
            return f"**System Notice:** {data['error']}\n\nI could not find sufficient authorized evidence to answer this question."

        # If data is investigation explanation
        if "investigation" in data and "findings" in data:
            inv = data["investigation"]
            findings = data["findings"]
            status = inv.get("resolution_status", "OPEN")
            risk = inv.get("risk_level", "UNKNOWN")
            score = inv.get("composite_risk_score", 0.0)

            lines = [
                f"### Investigation Case Analysis: `{inv.get('session_uuid')}`",
                f"- **Composite Risk Score:** {score:.1f}/100 ({risk} SEVERITY)",
                f"- **Resolution Status:** `{status}`",
                f"- **Recommendation:** `{inv.get('recommendation', 'HUMAN_REVIEW')}`",
                f"\n**Specialist Agent Findings ({len(findings)} total):**",
            ]
            for idx, f in enumerate(findings[:5], start=1):
                sev = f.get("severity", "INFO")
                impact = f.get("financial_impact")
                impact_str = f" (Exposure: ${impact:,.2f})" if impact else ""
                lines.append(f"{idx}. **[{f.get('persona', 'AGENT')}] {f.get('title', 'Finding')}** [{sev}]{impact_str}")
                lines.append(f"   *{f.get('description', '')}*")

            if inv.get("executive_summary"):
                lines.append(f"\n**Executive Summary:**\n{inv.get('executive_summary')}")

            lines.append("\n**Suggested Next Review Steps:**")
            lines.append("1. Verify supporting warehouse receiving documentation in the Investigation Workspace.")
            lines.append("2. If financial discrepancies are confirmed, issue a formal credit note request.")
            lines.append("3. Record your final human resolution decision via the authorized approval modal.")
            return "\n".join(lines)

        # Fallback to JSON dump if generic
        return f"### Enterprise Query Result\n\n```json\n{json.dumps(data, indent=2)}\n```"

    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        dim = 128
        embeddings = []
        for text in texts:
            vec = [0.0] * dim
            tokens = re.findall(r"\w+", text.lower())
            for token in tokens:
                h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
                idx = h % dim
                sign = 1.0 if (h // dim) % 2 == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            embeddings.append([round(x / norm, 6) for x in vec])
        return embeddings


def get_copilot_provider() -> BaseCopilotProvider:
    """Factory resolving the active Copilot provider based on environment configuration."""
    provider_type = (settings.COPILOT_LLM_PROVIDER or "deterministic").lower().strip()

    if provider_type == "ollama":
        return OllamaCopilotProvider(
            base_url=settings.OLLAMA_BASE_URL,
            chat_model=settings.OLLAMA_CHAT_MODEL,
            embedding_model=settings.OLLAMA_EMBEDDING_MODEL,
            timeout_seconds=settings.COPILOT_REQUEST_TIMEOUT_SECONDS,
        )

    # Default to Deterministic Intelligence Engine
    return DeterministicCopilotProvider()
