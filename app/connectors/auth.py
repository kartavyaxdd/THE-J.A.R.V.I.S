"""
API Connector Framework - Authentication Handlers
=================================================
Authentication handlers for various auth types:
- API Key (header or query param)
- Bearer Token
- OAuth2 (with automatic token refresh)
- Basic Auth
"""

import base64
import json
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Callable
from datetime import datetime, timedelta
import threading
import requests

logger = logging.getLogger("J.A.R.V.I.S")


class AuthHandler(ABC):
    """Abstract base class for authentication handlers."""
    
    @abstractmethod
    def get_headers(self) -> Dict[str, str]:
        """Get authentication headers for requests."""
        pass
    
    @abstractmethod
    def get_params(self) -> Dict[str, str]:
        """Get authentication query parameters."""
        pass
    
    def is_expired(self) -> bool:
        """Check if authentication has expired. Override for token-based auth."""
        return False
    
    def refresh(self) -> bool:
        """Refresh authentication tokens. Override for OAuth2."""
        return True


@dataclass
class APIKeyConfig:
    """Configuration for API Key authentication."""
    api_key: str
    key_name: str = "X-API-Key"  # Header name or query param name
    in_header: bool = True  # True for header, False for query param


class APIKeyAuth(AuthHandler):
    """API Key authentication handler."""
    
    def __init__(self, config: APIKeyConfig):
        self.config = config
    
    def get_headers(self) -> Dict[str, str]:
        """Get API key header."""
        if self.config.in_header:
            return {self.config.key_name: self.config.api_key}
        return {}
    
    def get_params(self) -> Dict[str, str]:
        """Get API key query parameter."""
        if not self.config.in_header:
            return {self.config.key_name: self.config.api_key}
        return {}


@dataclass
class BearerTokenConfig:
    """Configuration for Bearer Token authentication."""
    token: str
    header_name: str = "Authorization"
    prefix: str = "Bearer"


class BearerTokenAuth(AuthHandler):
    """Bearer Token authentication handler."""
    
    def __init__(self, config: BearerTokenConfig):
        self.config = config
    
    def get_headers(self) -> Dict[str, str]:
        """Get Bearer token header."""
        return {
            self.config.header_name: f"{self.config.prefix} {self.config.token}"
        }
    
    def get_params(self) -> Dict[str, str]:
        """No query params for Bearer auth."""
        return {}


@dataclass
class BasicAuthConfig:
    """Configuration for Basic authentication."""
    username: str
    password: str


class BasicAuth(AuthHandler):
    """Basic authentication handler."""
    
    def __init__(self, config: BasicAuthConfig):
        self.config = config
        self._encoded = self._encode_credentials()
    
    def _encode_credentials(self) -> str:
        """Encode username:password in base64."""
        credentials = f"{self.config.username}:{self.config.password}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return encoded
    
    def get_headers(self) -> Dict[str, str]:
        """Get Basic auth header."""
        return {"Authorization": f"Basic {self._encoded}"}
    
    def get_params(self) -> Dict[str, str]:
        """No query params for Basic auth."""
        return {}


@dataclass
class OAuth2Config:
    """Configuration for OAuth2 authentication."""
    client_id: str
    client_secret: str
    token_url: str
    authorization_url: Optional[str] = None  # For authorization code flow
    redirect_uri: Optional[str] = None
    scope: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_expires_at: Optional[float] = None  # Unix timestamp
    # Additional token endpoint parameters
    additional_params: Dict[str, Any] = field(default_factory=dict)
    # Path to save tokens for persistence
    token_file_path: Optional[str] = None


class OAuth2Auth(AuthHandler):
    """
    OAuth2 authentication handler with automatic token refresh.
    
    Supports:
    - Client Credentials flow (for server-to-server)
    - Authorization Code flow (for user authorization)
    - Refresh Token flow (automatic)
    """
    
    def __init__(self, config: OAuth2Config):
        self.config = config
        self._access_token: Optional[str] = config.access_token
        self._refresh_token: Optional[str] = config.refresh_token
        self._expires_at: Optional[float] = config.token_expires_at
        self._lock = threading.RLock()
        
        # Load tokens from file if they exist and no tokens in config
        if not self._access_token and not self._refresh_token and config.token_file_path:
            self._load_tokens_from_file()
        
        # Only auto-fetch token if we have NO refresh token (client credentials flow)
        # For user OAuth, we should have a refresh token, so don't auto-fetch
        if not self._access_token and not self._refresh_token and config.client_id and config.client_secret:
            self._fetch_token()
    
    def get_headers(self) -> Dict[str, str]:
        """Get OAuth2 Bearer header."""
        # Check if token needs refresh.
        if self.is_expired():
            if self._refresh_token:
                self.refresh()
            elif self.config.token_file_path:
                # Callback flow may have written fresh tokens to disk.
                self.reload_tokens_from_file()
                if self._refresh_token:
                    self.refresh()

        # Never send known-expired tokens.
        if self.is_expired():
            with self._lock:
                self._access_token = None
                self.config.access_token = None
            if not self._refresh_token:
                logger.warning("OAuth2 access token expired and no refresh token is available. Re-authentication required.")

        if self._access_token:
            return {"Authorization": f"Bearer {self._access_token}"}
        return {}
    
    def get_params(self) -> Dict[str, str]:
        """No query params for OAuth2."""
        return {}
    
    def is_expired(self) -> bool:
        """Check if access token has expired."""
        if self._expires_at is None:
            return False
        # Add 60 second buffer
        return time.time() >= (self._expires_at - 60)
    
    def refresh(self) -> bool:
        """Refresh the access token using refresh token."""
        with self._lock:
            if not self._refresh_token:
                # Token file might have been updated by a fresh OAuth callback.
                if self.config.token_file_path:
                    self._load_tokens_from_file()
                if self._refresh_token:
                    logger.info("Recovered refresh token from token file; proceeding with refresh")
                else:
                    logger.error("No refresh token available")
                    return False

            try:
                data = {
                    "grant_type": "refresh_token",
                    "refresh_token": self._refresh_token,
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                }
                
                if self.config.scope:
                    data["scope"] = self.config.scope
                
                response = requests.post(
                    self.config.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30,
                )
                
                if response.status_code == 200:
                    token_data = response.json()
                    self._update_tokens(token_data)
                    logger.info("OAuth2 token refreshed successfully")
                    return True
                else:
                    logger.error(f"Token refresh failed: {response.status_code} - {response.text}")
                    # Provider says refresh token is invalid/revoked: force clean re-auth.
                    body = (response.text or "").lower()
                    if "invalid_grant" in body or "invalid credentials" in body:
                        self._access_token = None
                        self._refresh_token = None
                        self._expires_at = None
                        self.config.access_token = None
                        self.config.refresh_token = None
                        self.config.token_expires_at = None
                    return False
                    
            except Exception as e:
                logger.error(f"Token refresh error: {e}")
                return False
    
    def _fetch_token(self) -> bool:
        """Fetch initial access token using client credentials."""
        with self._lock:
            try:
                data = {
                    "grant_type": "client_credentials",
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                }
                
                if self.config.scope:
                    data["scope"] = self.config.scope
                
                # Add any additional params
                data.update(self.config.additional_params)
                
                response = requests.post(
                    self.config.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30,
                )
                
                if response.status_code == 200:
                    token_data = response.json()
                    self._update_tokens(token_data)
                    logger.info("OAuth2 token fetched successfully")
                    return True
                else:
                    logger.error(f"Token fetch failed: {response.status_code} - {response.text}")
                    return False
                    
            except Exception as e:
                logger.error(f"Token fetch error: {e}")
                return False
    
    def _update_tokens(self, token_data: Dict[str, Any]):
        """Update tokens from response data."""
        self._access_token = token_data.get("access_token")
        
        # Update refresh token if provided
        if "refresh_token" in token_data:
            self._refresh_token = token_data["refresh_token"]
        
        # Calculate expiration time
        expires_in = token_data.get("expires_in")
        if expires_in:
            self._expires_at = time.time() + expires_in
        
        # Update config for persistence
        self.config.access_token = self._access_token
        self.config.refresh_token = self._refresh_token
        self.config.token_expires_at = self._expires_at
        
        # Save tokens to file if path is configured
        if self.config.token_file_path:
            self._save_tokens_to_file(token_data)
    
    def _save_tokens_to_file(self, token_data: Dict[str, Any]):
        """Save tokens to a JSON file."""
        try:
            from pathlib import Path
            token_path = Path(self.config.token_file_path)
            token_path.parent.mkdir(parents=True, exist_ok=True)
            # Create a copy with expires_at for proper persistence
            data_to_save = dict(token_data)
            if self._expires_at:
                data_to_save["expires_at"] = self._expires_at
            # Preserve scopes from config (not from token response - Google may not return all)
            if self.config.scope:
                data_to_save["scope"] = self.config.scope
            token_path.write_text(json.dumps(data_to_save, indent=2))
            logger.info(f"OAuth tokens saved to {token_path}")
        except Exception as e:
            logger.error(f"Failed to save OAuth tokens: {e}")
    
    def _load_tokens_from_file(self):
        """Load tokens from a JSON file if it exists."""
        try:
            from pathlib import Path
            token_path = Path(self.config.token_file_path)
            if not token_path.exists():
                return
            
            data = json.loads(token_path.read_text())
            self._access_token = data.get("access_token")
            self._refresh_token = data.get("refresh_token")
            # Backward compatibility: accept both persisted key names.
            self._expires_at = data.get("expires_at")
            if self._expires_at is None:
                self._expires_at = data.get("token_expires_at")
            
            # Update config as well
            self.config.access_token = self._access_token
            self.config.refresh_token = self._refresh_token
            self.config.token_expires_at = self._expires_at
            # Preserve scopes from file
            if data.get("scope"):
                self.config.scope = data["scope"]
            
            logger.info(f"OAuth tokens loaded from {token_path}")
        except Exception as e:
            logger.debug(f"Failed to load OAuth tokens: {e}")

    def reload_tokens_from_file(self) -> bool:
        """
        Force reload tokens from configured token file.
        Useful when callback endpoint updates token file while app is running.
        """
        if not self.config.token_file_path:
            return False
        before = (self._access_token, self._refresh_token, self._expires_at)
        self._load_tokens_from_file()
        after = (self._access_token, self._refresh_token, self._expires_at)
        return before != after

    def invalidate_access_token(self):
        """Drop in-memory access token so next request forces refresh/reload path."""
        with self._lock:
            self._access_token = None
            self.config.access_token = None
    
    def get_authorization_url(self, state: Optional[str] = None) -> str:
        """
        Get authorization URL for Authorization Code flow.
        Use this when you need user consent.
        """
        if not self.config.authorization_url:
            raise ValueError("authorization_url not configured")
        
        params = {
            "response_type": "code",
            "client_id": self.config.client_id,
            "redirect_uri": self.config.redirect_uri,
            "access_type": "offline",  # Required to get refresh token
            "prompt": "consent",  # Force consent screen to ensure refresh token is returned
        }

        if self.config.scope:
            params["scope"] = self.config.scope

        if state:
            params["state"] = state
        
        query = "&".join(f"{k}={requests.utils.quote(str(v))}" for k, v in params.items())
        return f"{self.config.authorization_url}?{query}"
    
    def exchange_code(self, code: str) -> bool:
        """
        Exchange authorization code for access token.
        Call this after user authorizes and is redirected back.
        """
        with self._lock:
            try:
                data = {
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "redirect_uri": self.config.redirect_uri,
                }
                
                response = requests.post(
                    self.config.token_url,
                    data=data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30,
                )
                
                if response.status_code == 200:
                    token_data = response.json()
                    self._update_tokens(token_data)
                    logger.info("Authorization code exchanged successfully")
                    return True
                else:
                    logger.error(f"Code exchange failed: {response.status_code} - {response.text}")
                    return False
                    
            except Exception as e:
                logger.error(f"Code exchange error: {e}")
                return False
    
    def revoke_token(self) -> bool:
        """Revoke the access token (if supported by provider)."""
        # Note: Token revocation endpoint varies by provider
        # This is a generic implementation
        if not self._access_token:
            return True
        
        try:
            # Common revocation endpoint pattern
            revocation_url = self.config.token_url.replace("token", "revoke")
            
            data = {
                "token": self._access_token,
                "client_id": self.config.client_id,
                "client_secret": self.config.client_secret,
            }
            
            response = requests.post(
                revocation_url,
                data=data,
                timeout=10,
            )
            
            if response.status_code in (200, 204):
                self._access_token = None
                self._refresh_token = None
                self._expires_at = None
                logger.info("Token revoked successfully")
                return True
            else:
                logger.warning(f"Token revocation returned: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"Token revocation error: {e}")
            return False
    
    def to_dict(self) -> Dict[str, Any]:
        """Export token data for persistence."""
        return {
            "access_token": self._access_token,
            "refresh_token": self._refresh_token,
            "expires_at": self._expires_at,
            "client_id": self.config.client_id,
            # Don't include client_secret for security
        }


def create_auth_handler(auth_type: str, config: Dict[str, Any]) -> AuthHandler:
    """
    Factory function to create appropriate auth handler.
    
    Args:
        auth_type: One of 'api_key', 'bearer', 'oauth2', 'basic'
        config: Configuration dict for the auth type
        
    Returns:
        AuthHandler instance
        
    Example:
        # API Key
        auth = create_auth_handler("api_key", {
            "api_key": "secret123",
            "key_name": "X-API-Key",
            "in_header": True
        })
        
        # OAuth2
        auth = create_auth_handler("oauth2", {
            "client_id": "my_client",
            "client_secret": "my_secret",
            "token_url": "https://oauth.provider.com/token",
            "scope": "read write"
        })
    """
    auth_type = auth_type.lower()
    
    if auth_type == "api_key":
        return APIKeyAuth(APIKeyConfig(**config))
    
    elif auth_type == "bearer":
        return BearerTokenAuth(BearerTokenConfig(**config))
    
    elif auth_type == "oauth2":
        return OAuth2Auth(OAuth2Config(**config))
    
    elif auth_type == "basic":
        return BasicAuth(BasicAuthConfig(**config))
    
    else:
        raise ValueError(f"Unknown auth type: {auth_type}")
