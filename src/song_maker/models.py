"""공유 데이터 모델. Pydantic BaseModel 기반."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TrendItem(BaseModel):
    """YouTube 트렌드 음악 항목."""

    rank: int
    title: str
    artist: str
    view_count: int
    tags: list[str] = []
    video_id: str
    published_at: str


class TrendReport(BaseModel):
    """트렌드 조사 결과."""

    region: str
    items: list[TrendItem]
    top_genres: list[str] = []
    top_keywords: list[str] = []
    fetched_at: datetime = Field(default_factory=datetime.now)


class SongRequest(BaseModel):
    """사용자 곡 생성 요청."""

    genre: str
    mood: str
    theme: str
    lyrics_keywords: list[str] = []
    reference_song: str | None = None
    count: int = 1


class Song(BaseModel):
    """곡 메타데이터. output/{project}/{song_id}/meta.json에 저장."""

    id: str
    genre: str
    mood: str
    theme: str
    lyrics_keywords: list[str] = []
    reference_song: str | None = None
    audio_path: str | None = None
    lyrics_path: str | None = None
    background_path: str | None = None
    thumbnail_path: str | None = None
    video_path: str | None = None
    youtube_url: str | None = None
    status: str = "created"
    image_model: str | None = None
    image_prompt: str | None = None
    render_options: dict[str, Any] = {}
    gates: dict[str, Any] = {}
    created_at: datetime = Field(default_factory=datetime.now)
    uploaded_at: datetime | None = None


class Project(BaseModel):
    """프로젝트 메타데이터. output/{project}/meta.json에 저장."""

    name: str
    songs: list[str] = []  # song ID 목록
    created_at: datetime = Field(default_factory=datetime.now)
