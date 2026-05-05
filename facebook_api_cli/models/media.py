from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MediaVariablesModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    isMediaset: bool = True
    renderLocation: str = "comet_media_viewer"
    nodeID: str
    mediasetToken: str
    scale: int = 2
    feedLocation: str = "COMET_MEDIA_VIEWER"
    feedbackSource: int = 65
    focusCommentID: str | None = None
    privacySelectorRenderLocation: str = "COMET_MEDIA_VIEWER"
    useDefaultActor: bool = False
    shouldShowComments: bool = True


class MediaItemModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    id: str
    url: str | None = None


class MediaRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    url: str | None = None
    doc_id: str | None
    friendly_name: str | None
    variables: MediaVariablesModel


class MediaResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status_code: int
    raw_path: str | None = None
    parsed_path: str | None = None
    raw_paths: list[str] = Field(default_factory=list)


class MediaParsedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[MediaItemModel] = Field(default_factory=list)
    count: int
    next_node_id: str | None = None


class MediaEnvelopeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: MediaRequestModel
    response: MediaResponseModel
    parsed: MediaParsedModel
