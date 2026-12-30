# backend/tests/unit/test_workflow_status.py
from app.models.workflow import Workflow, WorkflowStatus


def test_every_status_fits_in_the_column():
    """Postgres rejects a longer value, which would break the run at that step."""
    max_length = Workflow.__table__.c.status.type.length

    for status in WorkflowStatus:
        assert len(status.value) <= max_length
