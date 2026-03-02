"""
API Connector Framework for Jarvis
===================================
Unified interface for external API integrations.
Provides authentication, retry logic, rate limiting, and tool exposure.
"""

from app.connectors.base import (
    BaseConnector,
    ConnectorConfig,
    AuthType,
    RequestMethod,
    ConnectorResponse,
    ConnectorAction,
)
from app.connectors.auth import (
    AuthHandler,
    APIKeyAuth,
    BearerTokenAuth,
    OAuth2Auth,
    BasicAuth,
)
from app.connectors.registry import ConnectorRegistry
from app.connectors.examples.google_connectors import GmailConnector, GoogleCalendarConnector

__all__ = [
    # Base classes
    "BaseConnector",
    "ConnectorConfig",
    "AuthType",
    "RequestMethod",
    "ConnectorResponse",
    "ConnectorAction",
    # Auth handlers
    "AuthHandler",
    "APIKeyAuth",
    "BearerTokenAuth",
    "OAuth2Auth",
    "BasicAuth",
    # Registry
    "ConnectorRegistry",
    # Concrete connectors
    "GmailConnector",
    "GoogleCalendarConnector",
]