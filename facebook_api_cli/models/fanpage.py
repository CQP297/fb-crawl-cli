from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FanpageTimelineVariablesModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    afterTime: int | None = None
    beforeTime: int | None = None
    count: int = 3
    cursor: str | None = None
    feedLocation: str = "TIMELINE"
    feedbackSource: int = 0
    focusCommentID: str | None = None
    memorializedSplitTimeFilter: Any | None = None
    omitPinnedPost: bool = True
    postedBy: dict[str, str] = Field(default_factory=lambda: {"group": "OWNER"})
    privacy: Any | None = None
    privacySelectorRenderLocation: str = "COMET_STREAM"
    referringStoryRenderLocation: Any | None = None
    renderLocation: str = "timeline"
    scale: int = 2
    stream_count: int = 1
    taggedInOnly: Any | None = None
    trackingCode: Any | None = None
    useDefaultActor: bool = False
    id: str


class FanpageReactionModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    count: int = 0
    user_ids: list[str] = Field(default_factory=list)


class FanpageEngagementModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    reactions: dict[str, FanpageReactionModel] = Field(default_factory=dict)
    comments_count: int = 0
    shares_count: int = 0


class FanpagePostModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    post_id: str
    fanpage_id: str | None = None
    username: str | None = None
    type: str
    content: str = ""
    permalink: str | None = None
    media: list[Any] = Field(default_factory=list)
    engagement: FanpageEngagementModel = Field(default_factory=FanpageEngagementModel)
    created_at: str | None = None
    crawled_at: str | None = None


class FanpageRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    url: str
    doc_id: str | None
    friendly_name: str | None
    variables: FanpageTimelineVariablesModel


class FanpageResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_code: int
    raw_path: str | None = None
    parsed_path: str | None = None
    raw_paths: list[str] = Field(default_factory=list)


class FanpageParsedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[FanpagePostModel] = Field(default_factory=list)
    count: int
    next_cursor: str | None = None


class FanpagePostsEnvelopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: FanpageRequestModel
    response: FanpageResponseModel
    parsed: FanpageParsedModel