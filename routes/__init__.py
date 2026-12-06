"""API router registry for DocuMind-X."""

from routes.audit_routes import recon_router, router as audit_router
from routes.auth_routes import router as auth_router
from routes.document_routes import router as document_router
from routes.policy_routes import router as policy_router
from routes.report_routes import router as report_router
from routes.system_routes import router as system_router

ROUTERS = (
    auth_router,
    system_router,
    document_router,
    audit_router,
    recon_router,
    policy_router,
    report_router,
)

__all__ = ["ROUTERS"]
