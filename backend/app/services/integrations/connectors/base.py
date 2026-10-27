from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


class ERPConnectorError(Exception):
    """Base exception for ERP connector integration operations."""
    pass


class ERPTimeoutError(ERPConnectorError):
    """Raised when an external ERP connection times out."""
    pass


class ERPRateLimitError(ERPConnectorError):
    """Raised when an external ERP provider signals rate limit exhaustion."""
    pass


class BaseERPConnector(ABC):
    """
    Vendor-agnostic adapter interface for external enterprise accounting,
    ERP, and cloud storage systems (SAP S/4HANA, NetSuite, Dynamics 365, etc.).
    """

    @property
    @abstractmethod
    def connector_id(self) -> str:
        """Unique identifier for this connector implementation."""
        pass

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Human-readable display name for enterprise dashboards."""
        pass

    @property
    @abstractmethod
    def is_mock(self) -> bool:
        """Indicates whether this connector runs mock simulation data or live production protocols."""
        pass

    @abstractmethod
    def ping(self) -> bool:
        """Probes the external ERP endpoint to confirm health and valid credentials."""
        pass

    @abstractmethod
    def sync_vendors(self, tenant_id: str) -> List[Dict[str, Any]]:
        """Synchronizes vendor master data records for the given tenant."""
        pass

    @abstractmethod
    def sync_purchase_orders(
        self,
        tenant_id: str,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Synchronizes purchase orders and line items from the ERP."""
        pass

    @abstractmethod
    def post_invoice(
        self,
        tenant_id: str,
        invoice_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Posts an approved invoice into the external ERP general ledger / accounts payable ledger."""
        pass

    @abstractmethod
    def post_payment_voucher(
        self,
        tenant_id: str,
        voucher_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generates or releases a payment voucher for disbursement."""
        pass

    @abstractmethod
    def get_sync_status(self, sync_id: str) -> Dict[str, Any]:
        """Retrieves asynchronous ingestion/sync progress from the ERP system."""
        pass
