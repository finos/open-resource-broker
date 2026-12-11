"""OpenAPI security schemes for different authentication strategies."""

from typing import Any

from orb.config.schemas.server_schema import AuthConfig

_SERVICE_ACCOUNT_JWT_SCHEME: dict[str, Any] = {
    "type": "http",
    "scheme": "bearer",
    "bearerFormat": "JWT",
    "description": (
        "Service-account JWT signed by a configured issuer and verified against its JWKS. "
        "Include the token in the Authorization header as 'Bearer <token>'."
    ),
}


_OIDC_SCHEME: dict[str, Any] = {
    "type": "http",
    "scheme": "bearer",
    "bearerFormat": "JWT",
    "description": (
        "OpenID Connect access token verified against the issuer's published keys. "
        "Include the token in the Authorization header as 'Bearer <token>'."
    ),
}


def get_security_schemes(auth_config: AuthConfig) -> dict[str, Any]:
    """
    Get OpenAPI security schemes based on authentication configuration.

    Args:
        auth_config: Authentication configuration

    Returns:
        Dictionary of security schemes for OpenAPI
    """
    schemes = {}

    if auth_config.strategy == "bearer_token":
        schemes["BearerAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "JWT Bearer token authentication. Include the token in the Authorization header as 'Bearer <token>'",
        }

    elif auth_config.strategy == "iam":
        schemes["AWSAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "description": "AWS IAM authentication using AWS credentials. The system will validate your AWS credentials and IAM permissions.",
        }

    elif auth_config.strategy == "cognito":
        schemes["CognitoAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "AWS Cognito authentication using Cognito User Pool tokens. Include the Cognito access token in the Authorization header.",
        }

    elif auth_config.strategy == "service_account_jwt":
        schemes["ServiceAccountJWT"] = _SERVICE_ACCOUNT_JWT_SCHEME

    elif auth_config.strategy == "oidc":
        schemes["OIDCAuth"] = _OIDC_SCHEME

    elif auth_config.strategy == "oauth":
        schemes["OAuth2"] = {
            "type": "oauth2",
            "flows": {
                "authorizationCode": {
                    "authorizationUrl": "https://your-oauth-provider.com/oauth/authorize",
                    "tokenUrl": "https://your-oauth-provider.com/oauth/token",
                    "scopes": {
                        "read": "Read access to resources",
                        "write": "Write access to resources",
                        "admin": "Administrative access",
                    },
                }
            },
            "description": "OAuth 2.0 authentication with authorization code flow",
        }

    # Add API Key scheme as alternative
    schemes["ApiKeyAuth"] = {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
        "description": "API Key authentication. Include your API key in the X-API-Key header.",
    }

    return schemes


def get_all_security_scheme_definitions() -> dict[str, Any]:
    """Return the complete catalogue of security scheme definitions.

    These definitions are always included in the exported spec so SDK
    generators can emit typed auth helpers regardless of which auth strategy
    is active in the running server.  The global ``security`` requirement
    (which enforces auth on every operation) is separate and only added when
    auth is enabled.
    """
    return {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": (
                "JWT Bearer token authentication. Include the token in the "
                "Authorization header as 'Bearer <token>'."
            ),
        },
        "AWSAuth": {
            "type": "http",
            "scheme": "bearer",
            "description": (
                "AWS IAM authentication using AWS credentials. "
                "The system validates your AWS credentials and IAM permissions."
            ),
        },
        "CognitoAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": (
                "AWS Cognito authentication using Cognito User Pool tokens. "
                "Include the Cognito access token in the Authorization header."
            ),
        },
        "ServiceAccountJWT": _SERVICE_ACCOUNT_JWT_SCHEME,
        "OIDCAuth": _OIDC_SCHEME,
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
            "description": "API Key authentication. Include your API key in the X-API-Key header.",
        },
    }


def get_auth_examples() -> dict[str, Any]:
    """
    Get authentication examples for documentation.

    Returns:
        Dictionary of authentication examples
    """
    return {
        "bearer_token_example": {
            "summary": "Bearer Token Authentication",
            "description": "Example of using JWT Bearer token authentication",
            "value": {"Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."},
        },
        "aws_iam_example": {
            "summary": "AWS IAM Authentication",
            "description": "Example of using AWS IAM credentials",
            "value": {
                "Authorization": "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20230101/us-east-1/execute-api/aws4_request..."
            },
        },
        "cognito_example": {
            "summary": "AWS Cognito Authentication",
            "description": "Example of using AWS Cognito access token",
            "value": {"Authorization": "Bearer eyJraWQiOiJLTzRVMWZs..."},
        },
        "api_key_example": {
            "summary": "API Key Authentication",
            "description": "Example of using API key authentication",
            "value": {"X-API-Key": "your-api-key-here"},
        },
    }
