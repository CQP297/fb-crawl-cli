from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PostVariablesModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    url: str
    post_id: str | None = None
    story_id: str | None = None


class PostReactionModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    count: int = 0
    user_ids: list[str] = Field(default_factory=list)


class PostEngagementModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    reactions: dict[str, PostReactionModel] = Field(default_factory=dict)
    comments_count: int = 0
    shares_count: int = 0


class PostItemModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    post_id: str
    fanpage_id: str | None = None
    fanpage_name: str | None = None
    type: str
    content: str = ""
    permalink: str | None = None
    media: list[Any] = Field(default_factory=list)
    engagement: PostEngagementModel = Field(default_factory=PostEngagementModel)
    created_at: str | None = None
    crawled_at: str | None = None
    story_id: str | None = None
    ytdlp_reel: str | None = None


class PostRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    url: str
    doc_id: str | None
    friendly_name: str | None
    variables: PostVariablesModel


class PostResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_code: int
    raw_path: str | None = None
    parsed_path: str | None = None
    raw_paths: list[str] = Field(default_factory=list)


class PostParsedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: PostItemModel
    count: int = 1


class PostEnvelopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: PostRequestModel
    response: PostResponseModel
    parsed: PostParsedModel
