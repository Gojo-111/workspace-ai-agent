"""
Importing any model registers all of them.

SQLAlchemy resolves foreign keys by table name, so a table whose module was never
imported doesn't exist for it.
"""
from app.models.audit_log import AuditLog
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.oauth_token import OAuthToken
from app.models.session import Session
from app.models.user import User
from app.models.workflow import Workflow, WorkflowStatus

__all__ = [
    "AuditLog",
    "Conversation",
    "Message",
    "OAuthToken",
    "Session",
    "User",
    "Workflow",
    "WorkflowStatus",
]
