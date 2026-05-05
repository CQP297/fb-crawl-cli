from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CommentsVariablesModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    commentsAfterCount: int = -1
    commentsAfterCursor: str | None = None
    commentsIntentToken: str = "REVERSE_CHRONOLOGICAL_UNFILTERED_INTENT_V1"
    feedLocation: str = "DEDICATED_COMMENTING_SURFACE"
    focusCommentID: str | None = None
    scale: int = 2
    useDefaultActor: bool = False
    id: str


class RepliesVariablesModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    clientKey: str | None = None
    expansionToken: str
    feedLocation: str = "POST_PERMALINK_DIALOG"
    focusCommentID: str | None = None
    scale: int = 2
    useDefaultActor: bool = False
    id: str


class CommentEngagementModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    reactions: dict[str, Any] = Field(default_factory=dict)
    comments_count: int = 0
    shares_count: int = 0


class CommentModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    comment_id: str
    post_id: str
    parent_comment_id: str | None = None
    depth: int = 0
    content: str = ""
    author: str | None = None
    engagement: CommentEngagementModel = Field(default_factory=CommentEngagementModel)
    created_at: str | None = None
    crawled_at: str | None = None
    _feedback_id: str = ""
    _expansion_token: str = ""


class CommentsRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    url: str | None = None
    doc_id: str | None
    friendly_name: str | None
    variables: CommentsVariablesModel


class CommentsResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_code: int
    raw_path: str | None = None
    parsed_path: str | None = None
    raw_paths: list[str] = Field(default_factory=list)


class CommentsParsedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CommentModel] = Field(default_factory=list)
    count: int
    next_cursor: str | None = None


class CommentsEnvelopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: CommentsRequestModel
    response: CommentsResponseModel
    parsed: CommentsParsedModel


class RepliesRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    url: str | None = None
    doc_id: str | None
    friendly_name: str | None
    variables: RepliesVariablesModel


class RepliesParsedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CommentModel] = Field(default_factory=list)
    count: int
    next_cursor: str | None = None


class RepliesEnvelopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: RepliesRequestModel
    response: CommentsResponseModel
    parsed: RepliesParsedModel
