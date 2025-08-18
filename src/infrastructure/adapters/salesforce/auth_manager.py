"""
Salesforce authentication manager.

Handles OAuth 2.0 authentication and session management for Salesforce API.
"""

import logging
import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from urllib.parse import urlencode

import aiohttp
from aiohttp import ClientSession

from src.application.interfaces.salesforce_port import (
    SalesforceCredentials,
    SalesforceSession
)

logger = logging.getLogger(__name__)


class SalesforceAuthManager:
    """
    Manages Salesforce authentication and session lifecycle.
    
    Supports multiple authentication flows:
    - Username-Password OAuth flow
    - JWT Bearer Token flow
    - Refresh Token flow
    """
    
    def __init__(
        self,
        login_url: str = "https://login.salesforce.com",
        api_version: str = "v58.0"
    ):
        """
        Initialize the authentication manager.
        
        Args:
            login_url: Salesforce login URL (production or sandbox)
            api_version: Salesforce API version
        """
        self._login_url = login_url
        self._api_version = api_version
        self._token_endpoint = f"{login_url}/services/oauth2/token"
    
    async def authenticate(
        self,
        credentials: SalesforceCredentials,
        session: ClientSession
    ) -> SalesforceSession:
        """
        Authenticate using username-password OAuth flow.
        
        Args:
            credentials: Salesforce credentials
            session: HTTP client session
            
        Returns:
            Authenticated session
            
        Raises:
            AuthenticationError: If authentication fails
        """
        try:
            # Prepare OAuth request
            auth_data = {
                'grant_type': 'password',
                'client_id': credentials.client_id or '3MVG9I9urWjeUW051PumYX1mbS5HmSq4NE9WE3cVk',  # Default connected app
                'client_secret': credentials.client_secret or '1955279925675241571',
                'username': credentials.username,
                'password': credentials.password + credentials.security_token
            }
            
            # Make authentication request
            async with session.post(
                self._token_endpoint,
                data=auth_data,
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            ) as response:
                if response.status != 200:
                    error_data = await response.text()
                    logger.error(f"Authentication failed: {error_data}")
                    raise AuthenticationError(f"Authentication failed: {response.status}")
                
                token_data = await response.json()
                
                # Extract session information
                return SalesforceSession(
                    session_id=token_data['access_token'],
                    instance_url=token_data['instance_url'],
                    organization_id=token_data['id'].split('/')[-2],
                    user_id=token_data['id'].split('/')[-1],
                    expires_at=datetime.utcnow() + timedelta(hours=2),  # Default 2 hour expiry
                    refresh_token=token_data.get('refresh_token')
                )
                
        except aiohttp.ClientError as e:
            logger.error(f"Network error during authentication: {e}")
            raise AuthenticationError(f"Network error: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during authentication: {e}")
            raise AuthenticationError(f"Authentication failed: {e}")
    
    async def authenticate_with_jwt(
        self,
        client_id: str,
        username: str,
        private_key: str,
        session: ClientSession
    ) -> SalesforceSession:
        """
        Authenticate using JWT Bearer Token flow.
        
        Args:
            client_id: Connected app client ID
            username: Salesforce username
            private_key: RSA private key for JWT signing
            session: HTTP client session
            
        Returns:
            Authenticated session
        """
        import jwt
        from datetime import datetime, timezone
        
        # Create JWT claims
        claims = {
            'iss': client_id,
            'sub': username,
            'aud': self._login_url,
            'exp': int((datetime.now(timezone.utc) + timedelta(minutes=3)).timestamp())
        }
        
        # Sign JWT
        assertion = jwt.encode(claims, private_key, algorithm='RS256')
        
        # Request access token
        auth_data = {
            'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
            'assertion': assertion
        }
        
        async with session.post(
            self._token_endpoint,
            data=auth_data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        ) as response:
            if response.status != 200:
                error_data = await response.text()
                logger.error(f"JWT authentication failed: {error_data}")
                raise AuthenticationError(f"JWT authentication failed: {response.status}")
            
            token_data = await response.json()
            
            return SalesforceSession(
                session_id=token_data['access_token'],
                instance_url=token_data['instance_url'],
                organization_id=token_data['id'].split('/')[-2],
                user_id=token_data['id'].split('/')[-1],
                expires_at=datetime.utcnow() + timedelta(hours=2)
            )
    
    async def refresh_token(
        self,
        session_info: SalesforceSession,
        session: ClientSession
    ) -> SalesforceSession:
        """
        Refresh an existing session using refresh token.
        
        Args:
            session_info: Current session with refresh token
            session: HTTP client session
            
        Returns:
            New session with refreshed token
        """
        if not hasattr(session_info, 'refresh_token') or not session_info.refresh_token:
            raise AuthenticationError("No refresh token available")
        
        auth_data = {
            'grant_type': 'refresh_token',
            'refresh_token': session_info.refresh_token
        }
        
        async with session.post(
            self._token_endpoint,
            data=auth_data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        ) as response:
            if response.status != 200:
                error_data = await response.text()
                logger.error(f"Token refresh failed: {error_data}")
                raise AuthenticationError(f"Token refresh failed: {response.status}")
            
            token_data = await response.json()
            
            return SalesforceSession(
                session_id=token_data['access_token'],
                instance_url=token_data['instance_url'],
                organization_id=session_info.organization_id,
                user_id=session_info.user_id,
                expires_at=datetime.utcnow() + timedelta(hours=2),
                refresh_token=token_data.get('refresh_token', session_info.refresh_token)
            )
    
    def validate_signature(
        self,
        payload: str,
        signature: str,
        secret: str
    ) -> bool:
        """
        Validate Salesforce webhook signature.
        
        Args:
            payload: Request payload
            signature: Signature from Salesforce
            secret: Shared secret
            
        Returns:
            True if signature is valid
        """
        expected_signature = hmac.new(
            secret.encode('utf-8'),
            payload.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(signature, expected_signature)


class AuthenticationError(Exception):
    """Raised when authentication fails."""
    pass