# backend/alembic/versions/0003_workflow_response_message.py

"""link a run to the message that answered it

Revision ID: 0003_workflow_response_message
Revises: 0002_conversations_and_workflows
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0003_workflow_response_message"
down_revision: Union[str, Sequence[str], None] = "0002_conversations_and_workflows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CONSTRAINT_NAME = "fk_workflows_response_message_id_messages"


def upgrade() -> None:
    op.add_column(
        "workflows",
        sa.Column("response_message_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        CONSTRAINT_NAME,
        "workflows",
        "messages",
        ["response_message_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT_NAME, "workflows", type_="foreignkey")
    op.drop_column("workflows", "response_message_id")
