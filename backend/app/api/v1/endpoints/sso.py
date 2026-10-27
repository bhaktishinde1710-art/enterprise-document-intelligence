from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.sso import (
    SSOProviderItem,
    SSOAuthorizeResponse,
    SSOCallbackRequest,
    SSOLoginResponse,
)
from app.services.security.sso_service import sso_service

router = APIRouter()


@router.get(
    "/providers",
    response_model=List[SSOProviderItem],
    summary="List Enterprise SSO Providers",
    description="Returns configured OpenID Connect (OIDC) and SAML 2.0 corporate identity providers.",
)
def list_sso_providers() -> List[SSOProviderItem]:
    return sso_service.get_configured_providers()


@router.get(
    "/authorize/{provider_id}",
    response_model=SSOAuthorizeResponse,
    summary="Initiate SSO Authorization",
    description="Generates an authorization URL with state, nonce, and PKCE parameters.",
)
def authorize_sso(
    provider_id: str,
    redirect_uri: Optional[str] = Query(None, description="Client redirect URI"),
) -> SSOAuthorizeResponse:
    try:
        return sso_service.initiate_authorization(provider_id=provider_id, redirect_uri=redirect_uri)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/callback",
    response_model=SSOLoginResponse,
    summary="SSO Callback & Session Exchange",
    description="Validates state and exchanges authorization code or SAML assertion for platform JWT.",
)
def sso_callback(
    payload: SSOCallbackRequest,
    db: Session = Depends(get_db),
) -> SSOLoginResponse:
    try:
        return sso_service.process_callback(
            db=db,
            provider_id=payload.provider_id,
            state=payload.state,
            code=payload.code,
            saml_response=payload.saml_response,
            tenant_id=payload.tenant_id or "default_tenant",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
