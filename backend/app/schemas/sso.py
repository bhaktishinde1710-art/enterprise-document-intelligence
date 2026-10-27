from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class SSOProviderItem(BaseModel):
    provider_id: str = Field(..., description="Unique provider key, e.g. okta, azure_ad, keycloak")
    name: str = Field(..., description="Human-readable provider label")
    protocol: str = Field(default="OIDC", description="Protocol type: OIDC or SAML2")
    is_enabled: bool = True
    authorization_url: str
    icon: Optional[str] = None


class SSOAuthorizeResponse(BaseModel):
    provider_id: str
    authorization_url: str
    state: str
    nonce: Optional[str] = None


class SSOCallbackRequest(BaseModel):
    provider_id: str
    code: Optional[str] = None
    state: str
    saml_response: Optional[str] = None
    tenant_id: Optional[str] = "default_tenant"


class SSOLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    email: str
    role: str
    tenant_id: str
    is_jit_provisioned: bool = False
