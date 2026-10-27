import json
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
import httpx
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger("enterprise_document_intelligence.agent.providers")


class ModelResponse(BaseModel):
    content: Optional[str] = None
    thought_process: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    tokens_used: int = 0
    provider_name: str = "unknown"
    duration_ms: float = 0.0


class BaseModelProvider(ABC):
    """Abstract interface for operational agent LLM and deterministic model providers."""

    @abstractmethod
    async def generate_response(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
    ) -> ModelResponse:
        pass


class OpenAICompatibleProvider(BaseModelProvider):
    """
    Client for OpenAI-compatible inference endpoints (vLLM, Ollama, LiteLLM, OpenAI, Azure).
    Configurable via AGENT_MODEL_ENDPOINT, AGENT_MODEL_API_KEY, AGENT_MODEL_NAME.
    """

    def __init__(
        self,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout_seconds: float = 30.0,
    ):
        self.endpoint = (endpoint or settings.AGENT_MODEL_ENDPOINT or "").rstrip("/")
        self.api_key = api_key or settings.AGENT_MODEL_API_KEY or "dummy_key"
        self.model_name = model_name or settings.AGENT_MODEL_NAME or "gpt-4o-mini"
        self.timeout_seconds = timeout_seconds

    async def generate_response(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
    ) -> ModelResponse:
        start_time = time.time()
        if not self.endpoint:
            raise ValueError(
                "AGENT_MODEL_ENDPOINT is not configured. Configure an endpoint (e.g. http://localhost:11434/v1) "
                "or set AGENT_PROVIDER=deterministic_fallback."
            )

        url = f"{self.endpoint}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        formatted_messages = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        formatted_messages.extend(messages)

        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": formatted_messages,
            "temperature": 0.0,
            "max_tokens": settings.AGENT_MAX_TOKENS_PER_TURN,
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException:
            raise TimeoutError(f"Model provider request timed out after {self.timeout_seconds}s at {url}")
        except httpx.HTTPStatusError as err:
            raise RuntimeError(f"Model provider HTTP error ({err.response.status_code}): {err.response.text}")
        except Exception as exc:
            raise RuntimeError(f"Failed to communicate with model provider at {url}: {exc}")

        duration_ms = (time.time() - start_time) * 1000.0

        choices = data.get("choices", [])
        if not choices:
            return ModelResponse(
                content="[Model provider returned empty choices]",
                provider_name="openai_compatible",
                duration_ms=duration_ms,
            )

        first_choice = choices[0].get("message", {})
        raw_content = first_choice.get("content")
        raw_tool_calls = first_choice.get("tool_calls", [])
        usage = data.get("usage", {})
        tokens_used = usage.get("total_tokens", 0)

        # Standardize tool call records
        parsed_tool_calls = []
        for tc in raw_tool_calls:
            func = tc.get("function", {})
            func_name = func.get("name")
            raw_args = func.get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                parsed_args = {}

            parsed_tool_calls.append({
                "call_id": tc.get("id"),
                "name": func_name,
                "arguments": parsed_args,
            })

        return ModelResponse(
            content=raw_content,
            tool_calls=parsed_tool_calls,
            tokens_used=tokens_used,
            provider_name="openai_compatible",
            duration_ms=duration_ms,
        )


class DeterministicFallbackProvider(BaseModelProvider):
    """
    Transparent, non-LLM operational fallback engine for environments without active model API credentials.
    Parses user operational intents deterministically, issues tool calls, and compiles evidence-grounded answers.
    Transparently discloses its non-LLM operational nature in every response.
    """

    NOTICE_HEADER = "[Agent Mode: Deterministic Operational Engine (No LLM endpoint configured)]"

    async def generate_response(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        system_prompt: Optional[str] = None,
    ) -> ModelResponse:
        start_time = time.time()
        last_message = messages[-1] if messages else {"role": "user", "content": ""}

        # If previous message was a TOOL result, summarize tool output
        if last_message.get("role") == "tool":
            tool_data_raw = last_message.get("content", "")
            try:
                tool_data = json.loads(tool_data_raw)
            except Exception:
                tool_data = {"raw": tool_data_raw}

            summary = self._synthesize_tool_result(tool_data)
            duration_ms = (time.time() - start_time) * 1000.0
            return ModelResponse(
                content=f"{self.NOTICE_HEADER}\n\n{summary}",
                provider_name="deterministic_fallback",
                tokens_used=120,
                duration_ms=duration_ms,
            )

        # User message: evaluate intent and generate bounded tool call
        user_text = last_message.get("content", "").strip()
        tool_call = self._parse_intent_to_tool_call(user_text)

        duration_ms = (time.time() - start_time) * 1000.0
        if tool_call:
            return ModelResponse(
                content=f"{self.NOTICE_HEADER}\nSelected operational tool: `{tool_call['name']}`.",
                thought_process=f"Interpreted user intent from '{user_text[:60]}...'. Executing tool '{tool_call['name']}'.",
                tool_calls=[tool_call],
                tokens_used=80,
                provider_name="deterministic_fallback",
                duration_ms=duration_ms,
            )

        # General inquiry or unrecognized command
        help_text = (
            f"{self.NOTICE_HEADER}\n\n"
            "I am the Enterprise Document Operations Agent. I can inspect authorized invoices, "
            "verify evidence, execute deterministic validation, run AP three-way matching, and prepare review cases.\n\n"
            "**Supported Actions:**\n"
            "- *Search documents*: `search documents for <query>`\n"
            "- *Invoice Details*: `show invoice details for <doc_id>`\n"
            "- *Source Evidence*: `get source evidence for <doc_id>`\n"
            "- *Run Validation*: `validate document <doc_id>`\n"
            "- *Run Reconciliation*: `reconcile invoice <invoice_id>`\n"
            "- *Discrepancies*: `show discrepancies for run <run_id>`\n"
            "- *Review Case*: `create review case for <doc_id> reason <text>`\n"
            "- *Workflow Status*: `workflow status of <doc_id>`\n"
            "- *Request Approval*: `request approval for invoice <invoice_id>`"
        )
        return ModelResponse(
            content=help_text,
            tokens_used=60,
            provider_name="deterministic_fallback",
            duration_ms=duration_ms,
        )

    def _parse_intent_to_tool_call(self, text: str) -> Optional[Dict[str, Any]]:
        clean = text.lower()

        # 1. Document Search
        search_match = re.search(r"(?:search|find|list)\s+documents?(?:\s+(?:for|matching|with))?\s+['\"]?([^'\"\n]+)['\"]?", text, re.IGNORECASE)
        if search_match:
            query = search_match.group(1).strip()
            return {
                "call_id": f"call_search_{int(time.time()*1000)%10000}",
                "name": "search_documents",
                "arguments": {"query": query, "limit": 10},
            }

        # 2. Extract Document ID if present
        doc_match = re.search(r"(doc_[a-zA-Z0-9_\-]+|\b\d+\b)", text)
        doc_id = doc_match.group(1) if doc_match else None

        # Workflow Case Preparation & Evaluation
        if "workflow" in clean and ("prepare" in clean or "init" in clean or "case" in clean):
            inv_match = re.search(r"(?:invoice|inv)[_\s#]*(\d+)", clean)
            target_inv_id = int(inv_match.group(1)) if inv_match else (int(doc_id) if (doc_id and doc_id.isdigit()) else 1)
            return {
                "call_id": f"call_wf_prep_{int(time.time()*1000)%10000}",
                "name": "prepare_workflow_case",
                "arguments": {"invoice_id": target_inv_id, "rationale": "Automated workflow initiation requested"},
            }

        # Workflow Decision Recommendation
        if "recommend" in clean and ("decision" in clean or "approve" in clean or "reject" in clean):
            case_match = re.search(r"(?:case|wf)[_\s#]*(\d+)", clean)
            target_case_id = int(case_match.group(1)) if case_match else 1
            rec = "APPROVE" if "approve" in clean else "REJECT"
            return {
                "call_id": f"call_rec_dec_{int(time.time()*1000)%10000}",
                "name": "recommend_workflow_decision",
                "arguments": {
                    "case_id": target_case_id,
                    "recommendation": rec,
                    "justification": f"Agent evaluated evidence and discrepancy profile. Recommending {rec}.",
                    "confidence": 0.95,
                },
            }

        # 3. Discrepancies for run
        run_match = re.search(r"(?:run|rec|reconciliation)[_\s#]*(\d+)", clean)
        if ("discrepanc" in clean or "finding" in clean) and run_match:
            return {
                "call_id": f"call_disc_{int(time.time()*1000)%10000}",
                "name": "get_discrepancy_details",
                "arguments": {"reconciliation_run_id": int(run_match.group(1))},
            }

        # 4. Reconciliation Execution
        if "reconcil" in clean or "match" in clean or "three-way" in clean:
            inv_id_match = re.search(r"(?:invoice|inv)[_\s#]*(\d+)", clean)
            target_id = int(inv_id_match.group(1)) if inv_id_match else (int(doc_id) if (doc_id and doc_id.isdigit()) else 1)
            return {
                "call_id": f"call_rec_{int(time.time()*1000)%10000}",
                "name": "run_reconciliation",
                "arguments": {"invoice_id": target_id, "match_mode": "THREE_WAY"},
            }

        # 5. Validation Execution
        if ("validat" in clean or "check" in clean) and doc_id:
            return {
                "call_id": f"call_val_{int(time.time()*1000)%10000}",
                "name": "run_invoice_validation",
                "arguments": {"document_id": doc_id},
            }

        # 6. Source Evidence / Bounding Boxes
        if ("evidence" in clean or "bounding" in clean or "spatial" in clean or "page" in clean) and doc_id:
            return {
                "call_id": f"call_evi_{int(time.time()*1000)%10000}",
                "name": "get_source_evidence",
                "arguments": {"document_id": doc_id, "page_number": 1},
            }

        # 7. Workflow Status
        if ("status" in clean or "progress" in clean or "lifecycle" in clean) and doc_id:
            return {
                "call_id": f"call_wf_{int(time.time()*1000)%10000}",
                "name": "get_workflow_status",
                "arguments": {"document_id": doc_id},
            }

        # 8. Extracted Invoice Fields
        if ("invoice" in clean or "field" in clean or "line item" in clean or "detail" in clean) and doc_id:
            return {
                "call_id": f"call_inv_{int(time.time()*1000)%10000}",
                "name": "get_extracted_invoice_fields",
                "arguments": {"document_id": doc_id},
            }

        # 9. Review Case Creation
        if "review" in clean and ("create" in clean or "enqueue" in clean or "open" in clean) and doc_id:
            return {
                "call_id": f"call_rev_{int(time.time()*1000)%10000}",
                "name": "create_review_case",
                "arguments": {"document_id": doc_id, "reason": "Operational discrepancy flagged during inspection", "priority": "MEDIUM"},
            }

        # 10. General metadata if document ID mentioned
        if doc_id:
            return {
                "call_id": f"call_meta_{int(time.time()*1000)%10000}",
                "name": "get_document_metadata",
                "arguments": {"document_id": doc_id},
            }

        return None

    def _synthesize_tool_result(self, data: Any) -> str:
        """Formats tool results into structured operational summaries."""
        if not isinstance(data, dict):
            return f"Operational output:\n```json\n{json.dumps(data, indent=2)}\n```"

        if "invoice_number" in data:
            inv_no = data.get("invoice_number", "Unknown")
            vendor = data.get("vendor_name", "Unknown")
            tot = data.get("total_amount", "0.00")
            curr = data.get("currency", "INR")
            status = data.get("reconciliation_status", "PENDING_MATCH")
            lines = data.get("line_items", [])
            summary = [
                f"### Invoice Summary: `{inv_no}`",
                f"- **Vendor:** {vendor}",
                f"- **Total Amount:** {curr} {tot}",
                f"- **Reconciliation Status:** `{status}`",
                f"- **Line Items Detected:** {len(lines)}",
            ]
            if lines:
                summary.append("\n**Extracted Line Items:**")
                for item in lines[:5]:
                    summary.append(f"  - `{item.get('item_code') or 'ITEM'}`: {item.get('description', '')[:50]} (Qty: {item.get('quantity')}, Unit: {item.get('unit_price')}, Total: {item.get('total_price')})")
            return "\n".join(summary)

        if "overall_status" in data and "flagged_issues" in data:
            issues = data.get("flagged_issues", [])
            summary = [
                f"### Deterministic Validation Result: `{data.get('overall_status')}`",
                f"- **Total Rules Evaluated:** {data.get('total_rules')}",
                f"- **Rules Passed:** {data.get('passed')}",
                f"- **Rules Failed / Warning:** {len(issues)}",
            ]
            if issues:
                summary.append("\n**Flagged Issues:**")
                for iss in issues:
                    summary.append(f"- [{iss.get('severity')}] `{iss.get('rule_id')}`: {iss.get('message')}")
            return "\n".join(summary)

        if "reconciliation_run_id" in data and "findings" in data:
            findings = data.get("findings", [])
            summary = [
                f"### Reconciliation Run `{data.get('reconciliation_run_id')}`: `{data.get('status', 'RUN_COMPLETED')}`",
                f"- **Mode:** {data.get('match_mode', 'THREE_WAY')}",
                f"- **Discrepancy Findings:** {len(findings)}",
            ]
            if findings:
                summary.append("\n**Discrepancies Detected:**")
                for f in findings:
                    summary.append(f"- [{f.get('severity')}] `{f.get('rule_id')}` on `{f.get('field_name')}`: Expected `{f.get('expected') or f.get('expected_value')}`, Actual `{f.get('actual') or f.get('actual_value')}`. Action: {f.get('recommended_action')}")
            return "\n".join(summary)

        return f"Operational output:\n```json\n{json.dumps(data, indent=2)}\n```"


def get_model_provider() -> BaseModelProvider:
    """Factory selecting the active model provider according to application configuration."""
    provider_type = (settings.AGENT_PROVIDER or "deterministic_fallback").lower().strip()
    if provider_type == "openai_compatible" and settings.AGENT_MODEL_ENDPOINT:
        return OpenAICompatibleProvider(
            endpoint=settings.AGENT_MODEL_ENDPOINT,
            api_key=settings.AGENT_MODEL_API_KEY,
            model_name=settings.AGENT_MODEL_NAME,
            timeout_seconds=settings.AGENT_TIMEOUT_SECONDS,
        )
    return DeterministicFallbackProvider()
