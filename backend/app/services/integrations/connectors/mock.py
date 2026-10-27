import time
import uuid
from typing import Dict, Any, List, Optional
from app.services.integrations.connectors.base import (
    BaseERPConnector,
    ERPConnectorError,
    ERPTimeoutError,
    ERPRateLimitError,
)
import logging

logger = logging.getLogger(__name__)


class MockERPConnector(BaseERPConnector):
    """
    Mock enterprise ERP connector used for isolated testing, demonstrations,
    and validation without external dependencies.
    Clearly designated with is_mock = True.
    """

    def __init__(
        self,
        simulate_timeout: bool = False,
        simulate_error: bool = False,
        simulate_rate_limit: bool = False,
    ):
        self._simulate_timeout = simulate_timeout
        self._simulate_error = simulate_error
        self._simulate_rate_limit = simulate_rate_limit
        self._sync_records: Dict[str, Dict[str, Any]] = {}

    @property
    def connector_id(self) -> str:
        return "mock_erp"

    @property
    def display_name(self) -> str:
        return "Simulated Enterprise ERP Connector (Mock Mode)"

    @property
    def is_mock(self) -> bool:
        return True

    def configure_simulation(
        self,
        simulate_timeout: Optional[bool] = None,
        simulate_error: Optional[bool] = None,
        simulate_rate_limit: Optional[bool] = None,
    ) -> None:
        """Configures test error modes."""
        if simulate_timeout is not None:
            self._simulate_timeout = simulate_timeout
        if simulate_error is not None:
            self._simulate_error = simulate_error
        if simulate_rate_limit is not None:
            self._simulate_rate_limit = simulate_rate_limit

    def _check_fault_injection(self) -> None:
        if self._simulate_timeout:
            raise ERPTimeoutError("Simulated ERP gateway connection timed out after 10000ms.")
        if self._simulate_rate_limit:
            raise ERPRateLimitError("Simulated ERP API quota exceeded: 429 Too Many Requests.")
        if self._simulate_error:
            raise ERPConnectorError("Simulated ERP internal server error: 500 General Ledger Lock Failed.")

    def ping(self) -> bool:
        self._check_fault_injection()
        return True

    def sync_vendors(self, tenant_id: str) -> List[Dict[str, Any]]:
        self._check_fault_injection()
        return [
            {
                "external_vendor_id": "VEND-ERP-101",
                "name": "Global Office Solutions Ltd",
                "tax_id": "GB123456789",
                "payment_terms": "NET30",
                "currency": "USD",
                "is_verified": True,
            },
            {
                "external_vendor_id": "VEND-ERP-102",
                "name": "Acme Industrial Supplies",
                "tax_id": "US987654321",
                "payment_terms": "NET60",
                "currency": "USD",
                "is_verified": True,
            },
            {
                "external_vendor_id": "VEND-ERP-103",
                "name": "Northstar Technology",
                "tax_id": "27AABCN1234F1Z5",
                "payment_terms": "NET30",
                "currency": "INR",
                "is_verified": True,
            },
        ]

    def sync_purchase_orders(
        self,
        tenant_id: str,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        self._check_fault_injection()
        return [
            {
                "external_po_id": "PO-ERP-9001",
                "po_number": "PO-9001",
                "vendor_name": "Global Office Solutions Ltd",
                "status": "APPROVED",
                "currency": "USD",
                "total_amount": 15400.00,
                "lines": [
                    {
                        "line_number": 1,
                        "item_sku": "SKU-DESK-01",
                        "description": "Ergonomic Standing Desk",
                        "quantity": 10.0,
                        "unit_price": 850.00,
                        "total_amount": 8500.00,
                    },
                    {
                        "line_number": 2,
                        "item_sku": "SKU-CHAIR-04",
                        "description": "Executive Task Chair",
                        "quantity": 20.0,
                        "unit_price": 345.00,
                        "total_amount": 6900.00,
                    },
                ],
            }
        ]

    def post_invoice(
        self,
        tenant_id: str,
        invoice_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._check_fault_injection()
        sync_id = f"sync_inv_{uuid.uuid4().hex[:12]}"
        erp_ref = f"ERP-INV-{uuid.uuid4().hex[:8].upper()}"

        result = {
            "sync_id": sync_id,
            "status": "POSTED",
            "erp_reference": erp_ref,
            "tenant_id": tenant_id,
            "invoice_number": invoice_payload.get("invoice_number", "UNKNOWN"),
            "posted_amount": invoice_payload.get("total_amount", 0.0),
            "currency": invoice_payload.get("currency", "USD"),
            "timestamp": time.time(),
        }
        self._sync_records[sync_id] = result
        return result

    def post_payment_voucher(
        self,
        tenant_id: str,
        voucher_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._check_fault_injection()
        sync_id = f"sync_vch_{uuid.uuid4().hex[:12]}"
        voucher_no = f"VCHR-{uuid.uuid4().hex[:8].upper()}"

        result = {
            "sync_id": sync_id,
            "status": "APPROVED",
            "voucher_number": voucher_no,
            "tenant_id": tenant_id,
            "amount": voucher_payload.get("amount", 0.0),
            "beneficiary": voucher_payload.get("beneficiary", "Vendor"),
            "currency": voucher_payload.get("currency", "USD"),
            "timestamp": time.time(),
        }
        self._sync_records[sync_id] = result
        return result

    def get_sync_status(self, sync_id: str) -> Dict[str, Any]:
        self._check_fault_injection()
        if sync_id in self._sync_records:
            return self._sync_records[sync_id]
        return {
            "sync_id": sync_id,
            "status": "COMPLETED",
            "progress_percentage": 100.0,
            "message": "Transaction synchronized with ERP general ledger.",
        }
