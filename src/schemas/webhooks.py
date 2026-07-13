"""Webhook and manual trigger payload schemas."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class WebhookPayload(BaseModel):
    """Validated inbound payload from a GitHub webhook event."""

    repo_url: str = Field(..., description="Full clone URL of the repository")
    target_branch: str = Field(default="main", description="Branch to merge the PR into")
    migration_rule_id: str = Field(
        ..., description="Migration rule identifier, e.g. 'pydantic-v1-to-v2'"
    )
    ref: Optional[str] = Field(default=None, description="Git ref that triggered the webhook")


class ManualTriggerPayload(BaseModel):
    """Payload for the manual dispatch API endpoint."""

    repo_url: str = Field(..., description="Full clone URL of the repository")
    target_branch: str = Field(default="main")
    migration_rule_id: str = Field(default="pydantic-v1-to-v2")
    max_iterations: int = Field(default=5, ge=1, le=10)


class ApprovalDecision(BaseModel):
    """Human reviewer's decision at the HITL approval gate."""

    decision: str = Field(
        ..., description="'approved' or 'rejected'", pattern="^(approved|rejected)$"
    )
    feedback: Optional[str] = Field(
        default=None, description="Optional reviewer comments"
    )
