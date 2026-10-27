from typing import Dict, List, Optional, Any
from app.services.integrations.connectors.base import BaseERPConnector
from app.services.integrations.connectors.mock import MockERPConnector
import logging

logger = logging.getLogger(__name__)


class ERPConnectorRegistry:
    """
    Central registry for external ERP and accounting connectors.
    Provides pluggable connector discovery and lifecycle management.
    """

    def __init__(self):
        self._connectors: Dict[str, BaseERPConnector] = {}
        # Register default mock connector
        self.register_connector(MockERPConnector())

    def register_connector(self, connector: BaseERPConnector) -> None:
        """Registers a connector instance."""
        self._connectors[connector.connector_id] = connector
        logger.info(
            f"Registered ERP connector: '{connector.connector_id}' ({connector.display_name}, Mock={connector.is_mock})"
        )

    def get_connector(self, connector_id: str) -> Optional[BaseERPConnector]:
        """Retrieves a registered connector by its unique identifier."""
        return self._connectors.get(connector_id)

    def list_connectors(self) -> List[Dict[str, Any]]:
        """Returns metadata for all registered connectors."""
        return [
            {
                "connector_id": c.connector_id,
                "display_name": c.display_name,
                "is_mock": c.is_mock,
            }
            for c in self._connectors.values()
        ]


# Central singleton instance
connector_registry = ERPConnectorRegistry()
