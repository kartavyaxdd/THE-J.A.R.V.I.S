"""
API Connector Framework - Connector Registry
============================================
Central registry for managing all API connectors.
Provides unified access, health monitoring, and tool exposure.
"""

import logging
from typing import Any, Dict, List, Optional, Type
from dataclasses import dataclass, field

from app.connectors.base import BaseConnector, ConnectorResponse

logger = logging.getLogger("J.A.R.V.I.S")


@dataclass
class RegistryStats:
    """Statistics for the connector registry."""
    total_connectors: int = 0
    healthy_connectors: int = 0
    total_actions: int = 0
    total_requests: int = 0
    failed_requests: int = 0


class ConnectorRegistry:
    """
    Central registry for all API connectors.
    
    Features:
    - Register/unregister connectors
    - Execute actions by name
    - Health monitoring
    - Tool exposure for Jarvis
    - Metrics aggregation
    
    Example:
        registry = ConnectorRegistry()
        
        # Register connectors
        registry.register(GmailConnector())
        registry.register(CalendarConnector())
        
        # Execute action
        result = registry.execute("gmail_list_emails", max_results=10)
        
        # Get all tools
        tools = registry.get_all_tools()
    """
    
    _instance = None
    
    def __new__(cls):
        """Singleton pattern for global registry access."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self._connectors: Dict[str, BaseConnector] = {}
        self._initialized = True
        logger.info("ConnectorRegistry initialized")
    
    def register(self, connector: BaseConnector) -> None:
        """
        Register a connector in the registry.
        
        Args:
            connector: BaseConnector instance to register
        """
        name = connector.name
        
        if name in self._connectors:
            logger.warning(f"Connector '{name}' already registered, replacing")
            self.unregister(name)
        
        self._connectors[name] = connector
        action_count = len(connector.get_actions())
        
        logger.info(f"Registered connector: {name} ({action_count} actions)")
    
    def unregister(self, name: str) -> bool:
        """
        Unregister a connector.
        
        Args:
            name: Connector name
            
        Returns:
            True if unregistered, False if not found
        """
        if name not in self._connectors:
            return False
        
        connector = self._connectors[name]
        connector.close()
        del self._connectors[name]
        
        logger.info(f"Unregistered connector: {name}")
        return True
    
    def get(self, name: str) -> Optional[BaseConnector]:
        """
        Get a connector by name.
        
        Args:
            name: Connector name
            
        Returns:
            BaseConnector instance or None
        """
        return self._connectors.get(name)
    
    def list_connectors(self) -> List[str]:
        """Get list of all registered connector names."""
        return list(self._connectors.keys())
    
    def execute(self, action_name: str, **params) -> ConnectorResponse:
        """
        Execute an action by name.
        
        Action name format: "connector_name_action_name" or just "action_name"
        
        Args:
            action_name: Full action name (e.g., "gmail_list_emails")
            **params: Action parameters
            
        Returns:
            ConnectorResponse
        """
        # Try to find connector from action name
        parts = action_name.split('_', 1)
        
        if len(parts) == 2:
            connector_name, short_action_name = parts
            connector = self.get(connector_name)
            
            if connector:
                return connector.execute_action(short_action_name, **params)
        
        # Try all connectors
        for connector in self._connectors.values():
            if connector.get_action(action_name):
                return connector.execute_action(action_name, **params)
        
        return ConnectorResponse(
            success=False,
            status_code=404,
            error=f"Action '{action_name}' not found in any connector"
        )
    
    def health_check_all(self) -> Dict[str, ConnectorResponse]:
        """
        Perform health check on all connectors.
        
        Returns:
            Dict mapping connector names to health check responses
        """
        results = {}
        
        for name, connector in self._connectors.items():
            try:
                results[name] = connector.health_check()
            except Exception as e:
                logger.error(f"Health check failed for {name}: {e}")
                results[name] = ConnectorResponse(
                    success=False,
                    status_code=0,
                    error=f"Health check exception: {str(e)}"
                )
        
        return results
    
    def get_all_tools(self) -> List[Dict[str, Any]]:
        """
        Get all tools from all connectors.
        
        Returns:
            List of tool schemas for Jarvis
        """
        tools = []
        
        for connector in self._connectors.values():
            try:
                connector_tools = connector.to_tools()
                tools.extend(connector_tools)
            except Exception as e:
                logger.error(f"Failed to get tools from {connector.name}: {e}")
        
        return tools
    
    def get_all_metrics(self) -> Dict[str, Any]:
        """
        Get aggregated metrics from all connectors.
        
        Returns:
            Dict with metrics per connector and totals
        """
        all_metrics = {}
        totals = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
        }
        
        for name, connector in self._connectors.items():
            try:
                metrics = connector.get_metrics()
                all_metrics[name] = metrics
                
                # Aggregate totals
                totals["total_requests"] += metrics.get("total_requests", 0)
                totals["successful_requests"] += metrics.get("successful_requests", 0)
                totals["failed_requests"] += metrics.get("failed_requests", 0)
            except Exception as e:
                logger.error(f"Failed to get metrics from {name}: {e}")
                all_metrics[name] = {"error": str(e)}
        
        # Calculate overall success rate
        if totals["total_requests"] > 0:
            totals["success_rate"] = (
                totals["successful_requests"] / totals["total_requests"] * 100
            )
        else:
            totals["success_rate"] = 0
        
        return {
            "connectors": all_metrics,
            "totals": totals,
            "connector_count": len(self._connectors),
        }
    
    def get_stats(self) -> RegistryStats:
        """Get registry statistics."""
        stats = RegistryStats()
        stats.total_connectors = len(self._connectors)
        
        for connector in self._connectors.values():
            stats.total_actions += len(connector.get_actions())
            
            try:
                metrics = connector.get_metrics()
                stats.total_requests += metrics.get("total_requests", 0)
                stats.failed_requests += metrics.get("failed_requests", 0)
            except:
                pass
        
        # Count healthy connectors
        health_results = self.health_check_all()
        stats.healthy_connectors = sum(
            1 for r in health_results.values() if r.success
        )
        
        return stats
    
    def close_all(self):
        """Close all registered connectors."""
        for name, connector in list(self._connectors.items()):
            try:
                connector.close()
                logger.info(f"Closed connector: {name}")
            except Exception as e:
                logger.error(f"Error closing connector {name}: {e}")
        
        self._connectors.clear()
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close_all()


# Global registry instance
_registry: Optional[ConnectorRegistry] = None


def get_registry() -> ConnectorRegistry:
    """Get the global connector registry instance."""
    global _registry
    if _registry is None:
        _registry = ConnectorRegistry()
    return _registry


def register_connector(connector: BaseConnector) -> None:
    """Register a connector in the global registry."""
    get_registry().register(connector)


def execute_action(action_name: str, **params) -> ConnectorResponse:
    """Execute an action in the global registry."""
    return get_registry().execute(action_name, **params)
