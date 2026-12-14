from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any, Concatenate
from urllib.parse import urlsplit

from anyio import to_thread
from fastapi import status
from mcp.server.auth.handlers.authorize import AuthorizationHandler
from mcp.server.auth.handlers.metadata import MetadataHandler
from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.handlers.token import TokenHandler
from mcp.server.auth.middleware.client_auth import AuthenticationError, ClientAuthenticator
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import cors_middleware
from mcp.server.auth.settings import ClientRegistrationOptions
from mcp.server.transport_security import (
    DEFAULT_MAX_REQUEST_BODY_SIZE,
    RequestBodyLimitMiddleware,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthMetadata, OAuthToken
from sqlalchemy import delete, or_, update
from sqlmodel import Session as DBSession
from sqlmodel import select
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route, request_response

from . import models, ratelimit, schemas
from .config import settings
from .db import engine
from .errors import api_error
from .security import hash_token, new_token

REQUEST_TTL = timedelta(minutes=10)
CODE_TTL = timedelta(minutes=5)
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=30)
UNUSED_CLIENT_TTL = timedelta(days=30)
REUSE_GRACE = timedelta(minutes=1)
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
CONSENT_PATH = "/oauth/consent"
MCP_PATH = "/mcp"
METADATA_PATH = "/.well-known/oauth-authorization-server"
AUTHORIZE_PATH = f"{MCP_PATH}/authorize"
TOKEN_PATH = f"{MCP_PATH}/token"
REGISTER_PATH = f"{MCP_PATH}/register"
REVOKE_PATH = f"{MCP_PATH}/revoke"
ACCESS = "access"
REFRESH = "refresh"
ROTATED = "rotated"


def issuer_url() -> str:
    return settings.public_url.rstrip("/")


def resource_url() -> str:
    return issuer_url() + MCP_PATH


def redirect_allowed(uri: str) -> bool:
    parts = urlsplit(uri)
    if parts.scheme == "http" and parts.hostname in LOOPBACK_HOSTS:
        return True
    for pattern in settings.oauth_redirect_uris.split(","):
        pattern = pattern.strip()
        if pattern.endswith("*") and uri.startswith(pattern[:-1]):
            return True
        if pattern and uri == pattern:
            return True
    return False


def _epoch(moment: datetime) -> int:
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def get_client(db: DBSession, client_id: str) -> OAuthClientInformationFull | None:
    row = db.get(models.OAuthClient, client_id)
    return OAuthClientInformationFull.model_validate_json(row.info) if row else None


def register_client(db: DBSession, info: OAuthClientInformationFull) -> None:
    if not ratelimit.allow(settings.rate_limit_oauth_register, "oauth-register"):
        raise RegistrationError("invalid_client_metadata", "Too many registrations, try later")
    refused = [str(uri) for uri in info.redirect_uris or [] if not redirect_allowed(str(uri))]
    if refused or not info.redirect_uris:
        raise RegistrationError("invalid_redirect_uri",
                                f"Redirect URI not allowed: {', '.join(refused)}")
    info.token_endpoint_auth_method = "none"
    info.client_secret = None
    info.client_secret_expires_at = None
    granted = select(models.OAuthGrant.client_id)
    pending = select(models.OAuthAuthorization.client_id)
    db.execute(
        delete(models.OAuthClient)
        .where(models.OAuthClient.last_used_at < models.utcnow() - UNUSED_CLIENT_TTL,
               models.OAuthClient.client_id.not_in(granted),
               models.OAuthClient.client_id.not_in(pending)),
        execution_options={"synchronize_session": False},
    )
    db.add(models.OAuthClient(client_id=info.client_id, info=info.model_dump_json()))


def authorize(db: DBSession, client: OAuthClientInformationFull,
              params: AuthorizationParams) -> str:
    if params.resource and params.resource.rstrip("/") != resource_url():
        raise AuthorizeError("invalid_target", "Unknown resource")
    if not redirect_allowed(str(params.redirect_uri)):
        raise AuthorizeError("invalid_request", "Redirect URI not allowed")
    if not ratelimit.allow(settings.rate_limit_oauth_authorize, "oauth-authorize",
                           client.client_id):
        raise AuthorizeError("temporarily_unavailable", "Too many requests, try later")
    db.execute(
        delete(models.OAuthAuthorization)
        .where(models.OAuthAuthorization.expires_at < models.utcnow()),
        execution_options={"synchronize_session": False},
    )
    request_id = new_token()
    db.add(models.OAuthAuthorization(
        request_hash=hash_token(request_id), client_id=client.client_id,
        params=params.model_dump_json(), expires_at=models.utcnow() + REQUEST_TTL,
    ))
    return f"{issuer_url()}{CONSENT_PATH}/{request_id}"


def _pending(db: DBSession, request_id: str) -> models.OAuthAuthorization:
    row = db.get(models.OAuthAuthorization, hash_token(request_id))
    if not row or row.code_hash is not None or row.expires_at < models.utcnow():
        raise api_error(status.HTTP_404_NOT_FOUND, "oauth_request_gone",
                        "This access request has expired.")
    return row


def _client_name(db: DBSession, client_id: str) -> str:
    client = get_client(db, client_id)
    return (client.client_name if client else None) or client_id


def describe_request(db: DBSession, request_id: str) -> schemas.OAuthConsentOut:
    row = _pending(db, request_id)
    params = AuthorizationParams.model_validate_json(row.params)
    return schemas.OAuthConsentOut(
        client_name=_client_name(db, row.client_id),
        redirect_host=urlsplit(str(params.redirect_uri)).netloc,
    )


def approve_request(db: DBSession, request_id: str, user_id: int) -> str:
    row = _pending(db, request_id)
    params = AuthorizationParams.model_validate_json(row.params)
    code = new_token()
    row.code_hash = hash_token(code)
    row.user_id = user_id
    row.expires_at = models.utcnow() + CODE_TTL
    db.add(row)
    return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state,
                                  iss=issuer_url())


def deny_request(db: DBSession, request_id: str) -> str:
    row = _pending(db, request_id)
    params = AuthorizationParams.model_validate_json(row.params)
    db.delete(row)
    return construct_redirect_uri(str(params.redirect_uri), error="access_denied",
                                  state=params.state, iss=issuer_url())


def load_authorization_code(db: DBSession, client: OAuthClientInformationFull,
                            code: str) -> AuthorizationCode | None:
    row = db.exec(
        select(models.OAuthAuthorization)
        .where(models.OAuthAuthorization.code_hash == hash_token(code),
               models.OAuthAuthorization.client_id == client.client_id)
    ).first()
    if not row:
        return None
    params = AuthorizationParams.model_validate_json(row.params)
    return AuthorizationCode(
        code=code, scopes=params.scopes or [], expires_at=_epoch(row.expires_at),
        client_id=row.client_id, code_challenge=params.code_challenge,
        redirect_uri=params.redirect_uri,
        redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
        resource=resource_url(), subject=str(row.user_id),
    )


def _delete_grants(db: DBSession, *where: Any) -> None:
    grant_ids = select(models.OAuthGrant.id).where(*where)
    opts = {"synchronize_session": False}
    db.execute(delete(models.OAuthToken).where(models.OAuthToken.grant_id.in_(grant_ids)),
               execution_options=opts)
    db.execute(delete(models.OAuthGrant).where(*where), execution_options=opts)


def _live_grants():
    return select(models.OAuthToken.grant_id).where(
        models.OAuthToken.kind == REFRESH, models.OAuthToken.expires_at >= models.utcnow())


def _issue(db: DBSession, grant: models.OAuthGrant) -> OAuthToken:
    now = models.utcnow()
    opts = {"synchronize_session": False}
    mine = models.OAuthToken.grant_id == grant.id
    db.execute(delete(models.OAuthToken).where(
        mine, or_(models.OAuthToken.kind == ACCESS, models.OAuthToken.expires_at < now)),
        execution_options=opts)
    db.execute(update(models.OAuthToken).where(mine, models.OAuthToken.kind == REFRESH)
               .values(kind=ROTATED, rotated_at=now), execution_options=opts)
    db.execute(update(models.OAuthClient).where(models.OAuthClient.client_id == grant.client_id)
               .values(last_used_at=now), execution_options=opts)
    access, refresh = new_token(), new_token()
    db.add(models.OAuthToken(token_hash=hash_token(access), grant_id=grant.id, kind=ACCESS,
                             expires_at=now + ACCESS_TTL))
    db.add(models.OAuthToken(token_hash=hash_token(refresh), grant_id=grant.id, kind=REFRESH,
                             expires_at=now + REFRESH_TTL))
    return OAuthToken(access_token=access, expires_in=int(ACCESS_TTL.total_seconds()),
                      refresh_token=refresh, scope=grant.scopes or None)


def exchange_authorization_code(db: DBSession, client: OAuthClientInformationFull,
                                code: AuthorizationCode) -> OAuthToken:
    row = db.exec(
        select(models.OAuthAuthorization)
        .where(models.OAuthAuthorization.code_hash == hash_token(code.code))
    ).first()
    if not row or row.user_id is None:
        raise TokenError("invalid_grant", "authorization code does not exist")
    db.delete(row)
    _delete_grants(db, models.OAuthGrant.user_id == row.user_id,
                   or_(models.OAuthGrant.client_id == client.client_id,
                       models.OAuthGrant.id.not_in(_live_grants())))
    grant = models.OAuthGrant(user_id=row.user_id, client_id=client.client_id,
                              scopes=" ".join(code.scopes))
    db.add(grant)
    db.flush()
    return _issue(db, grant)


def _token_grant(db: DBSession, token: str,
                 kind: str) -> tuple[models.OAuthToken, models.OAuthGrant] | None:
    row = db.get(models.OAuthToken, hash_token(token))
    if not row or row.kind != kind or row.expires_at < models.utcnow():
        return None
    return row, db.get(models.OAuthGrant, row.grant_id)


def load_refresh_token(db: DBSession, client: OAuthClientInformationFull,
                       token: str) -> RefreshToken | None:
    reused = _token_grant(db, token, ROTATED)
    if reused and models.utcnow() - reused[0].rotated_at > REUSE_GRACE:
        _delete_grants(db, models.OAuthGrant.id == reused[1].id)
    found = _token_grant(db, token, REFRESH)
    if not found or found[1].client_id != client.client_id:
        return None
    row, grant = found
    return RefreshToken(token=token, client_id=grant.client_id, scopes=grant.scopes.split(),
                        expires_at=_epoch(row.expires_at), resource=resource_url(),
                        subject=str(grant.user_id))


def exchange_refresh_token(db: DBSession, client: OAuthClientInformationFull,
                           token: RefreshToken, scopes: list[str]) -> OAuthToken:
    found = _token_grant(db, token.token, REFRESH)
    if not found:
        raise TokenError("invalid_grant", "refresh token does not exist")
    return _issue(db, found[1])


def load_access_token(db: DBSession, token: str) -> AccessToken | None:
    found = _token_grant(db, token, ACCESS)
    if not found:
        return None
    row, grant = found
    return AccessToken(token=token, client_id=grant.client_id, scopes=grant.scopes.split(),
                       expires_at=_epoch(row.expires_at), resource=resource_url(),
                       subject=str(grant.user_id))


def revoke_token(db: DBSession, token: AccessToken | RefreshToken) -> None:
    row = db.get(models.OAuthToken, hash_token(token.token))
    if row:
        _delete_grants(db, models.OAuthGrant.id == row.grant_id)


def revoke_client_token(db: DBSession, client_id: str, token: str) -> None:
    row = db.get(models.OAuthToken, hash_token(token))
    grant = db.get(models.OAuthGrant, row.grant_id) if row else None
    if grant and grant.client_id == client_id:
        _delete_grants(db, models.OAuthGrant.id == grant.id)


def list_grants(db: DBSession, user_id: int) -> list[schemas.OAuthGrantOut]:
    grants = db.exec(
        select(models.OAuthGrant)
        .where(models.OAuthGrant.user_id == user_id,
               models.OAuthGrant.id.in_(_live_grants()))
        .order_by(models.OAuthGrant.created_at.desc())
    ).all()
    return [
        schemas.OAuthGrantOut(id=grant.id, client_name=_client_name(db, grant.client_id),
                              created_at=grant.created_at)
        for grant in grants
    ]


def _delete_approved(db: DBSession, *where: Any) -> None:
    db.execute(delete(models.OAuthAuthorization).where(*where),
               execution_options={"synchronize_session": False})


def revoke_grant(db: DBSession, user_id: int, grant_id: int) -> None:
    grant = db.get(models.OAuthGrant, grant_id)
    if not grant or grant.user_id != user_id:
        return
    _delete_approved(db, models.OAuthAuthorization.user_id == user_id,
                     models.OAuthAuthorization.client_id == grant.client_id)
    _delete_grants(db, models.OAuthGrant.id == grant_id)


def revoke_user_grants(db: DBSession, user_id: int) -> None:
    _delete_approved(db, models.OAuthAuthorization.user_id == user_id)
    _delete_grants(db, models.OAuthGrant.user_id == user_id)


async def _in_thread[**P, T](fn: Callable[Concatenate[DBSession, P], T],
                             *args: P.args, **kwargs: P.kwargs) -> T:
    def run() -> T:
        with DBSession(engine) as db:
            result = fn(db, *args, **kwargs)
            db.commit()
            return result

    return await to_thread.run_sync(run)


class Provider:
    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return await _in_thread(get_client, client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        await _in_thread(register_client, client_info)

    async def authorize(self, client: OAuthClientInformationFull,
                        params: AuthorizationParams) -> str:
        return await _in_thread(authorize, client, params)

    async def load_authorization_code(self, client: OAuthClientInformationFull,
                                      authorization_code: str) -> AuthorizationCode | None:
        return await _in_thread(load_authorization_code, client, authorization_code)

    async def exchange_authorization_code(self, client: OAuthClientInformationFull,
                                          authorization_code: AuthorizationCode) -> OAuthToken:
        return await _in_thread(exchange_authorization_code, client, authorization_code)

    async def load_refresh_token(self, client: OAuthClientInformationFull,
                                 refresh_token: str) -> RefreshToken | None:
        return await _in_thread(load_refresh_token, client, refresh_token)

    async def exchange_refresh_token(self, client: OAuthClientInformationFull,
                                     refresh_token: RefreshToken,
                                     scopes: list[str]) -> OAuthToken:
        return await _in_thread(exchange_refresh_token, client, refresh_token, scopes)

    async def load_access_token(self, token: str) -> AccessToken | None:
        return await _in_thread(load_access_token, token)

    async def verify_token(self, token: str) -> AccessToken | None:
        return await _in_thread(load_access_token, token)

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await _in_thread(revoke_token, token)


def _metadata() -> OAuthMetadata:
    issuer = issuer_url()
    auth_methods = ["none"]
    return OAuthMetadata.model_validate({
        "issuer": issuer,
        "authorization_endpoint": issuer + AUTHORIZE_PATH,
        "token_endpoint": issuer + TOKEN_PATH,
        "registration_endpoint": issuer + REGISTER_PATH,
        "revocation_endpoint": issuer + REVOKE_PATH,
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": auth_methods,
        "revocation_endpoint_auth_methods_supported": auth_methods,
        "code_challenge_methods_supported": ["S256"],
        "authorization_response_iss_parameter_supported": True,
    })


def _client_route(path: str, handler: Callable[[Request], Awaitable[Response]]) -> Route:
    methods = ["POST", "OPTIONS"]
    limited = RequestBodyLimitMiddleware(request_response(handler), DEFAULT_MAX_REQUEST_BODY_SIZE)
    cors = CORSMiddleware(app=limited, allow_origins="*", allow_methods=methods)
    return Route(path, endpoint=cors, methods=methods)


def _revocation_handler(authenticator: ClientAuthenticator) -> Callable[[Request], Awaitable[Response]]:
    async def handle(request: Request) -> Response:
        try:
            client = await authenticator.authenticate_request(request)
        except AuthenticationError as error:
            return JSONResponse(
                {"error": "unauthorized_client", "error_description": error.message},
                status_code=401,
            )
        token = (await request.form()).get("token")
        if not isinstance(token, str) or not token:
            return JSONResponse(
                {"error": "invalid_request", "error_description": "token is required"},
                status_code=400,
            )
        await _in_thread(revoke_client_token, client.client_id, token)
        return Response(status_code=200, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    return handle


def routes() -> list[Route]:
    provider = Provider()
    authenticator = ClientAuthenticator(provider)
    registration = RegistrationHandler(provider, ClientRegistrationOptions(enabled=True))
    return [
        Route(METADATA_PATH, methods=["GET", "OPTIONS"],
              endpoint=cors_middleware(MetadataHandler(_metadata()).handle, ["GET", "OPTIONS"])),
        Route(AUTHORIZE_PATH, methods=["GET", "POST"],
              endpoint=AuthorizationHandler(provider).handle),
        _client_route(TOKEN_PATH, TokenHandler(provider, authenticator).handle),
        _client_route(REGISTER_PATH, registration.handle),
        _client_route(REVOKE_PATH, _revocation_handler(authenticator)),
    ]
