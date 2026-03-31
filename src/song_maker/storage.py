"""output/ 저장 관리. Project/Song meta.json 읽기/쓰기."""

import json
import uuid
from datetime import datetime
from pathlib import Path

from song_maker.models import Project, Song, SongRequest

OUTPUT_DIR = Path.cwd() / "output"


def ensure_output_dir() -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR


def generate_song_id() -> str:
    return uuid.uuid4().hex[:8]


def generate_project_name() -> str:
    return f"project_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def get_project_dir(project_name: str) -> Path:
    return ensure_output_dir() / project_name


def get_song_dir(project_name: str, song_id: str) -> Path:
    return get_project_dir(project_name) / f"song_{song_id}"


def create_song(project_name: str, request: SongRequest) -> Song:
    """SongRequest로부터 Song을 생성하고 디렉토리 + meta.json을 만든다."""
    song_id = generate_song_id()
    song_dir = get_song_dir(project_name, song_id)
    song_dir.mkdir(parents=True, exist_ok=True)

    song = Song(
        id=song_id,
        genre=request.genre,
        mood=request.mood,
        theme=request.theme,
        lyrics_keywords=request.lyrics_keywords,
        reference_song=request.reference_song,
    )
    save_song_meta(project_name, song)
    return song


def save_song_meta(project_name: str, song: Song) -> None:
    """Song meta.json 저장."""
    song_dir = get_song_dir(project_name, song.id)
    song_dir.mkdir(parents=True, exist_ok=True)
    meta_path = song_dir / "meta.json"

    data = json.loads(song.model_dump_json())
    # datetime을 ISO 문자열로 변환
    for key, value in data.items():
        if isinstance(value, str):
            continue

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_song_meta(project_name: str, song_id: str) -> Song:
    """Song meta.json 로드."""
    meta_path = get_song_dir(project_name, song_id) / "meta.json"
    with open(meta_path, encoding="utf-8") as f:
        data = json.load(f)
    return Song(**data)


def save_project_meta(project_name: str, song_ids: list[str]) -> None:
    """Project meta.json 저장."""
    project_dir = get_project_dir(project_name)
    project_dir.mkdir(parents=True, exist_ok=True)
    meta_path = project_dir / "meta.json"

    project = Project(name=project_name, songs=song_ids)
    data = json.loads(project.model_dump_json())

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def list_all_songs() -> list[tuple[str, Song]]:
    """모든 프로젝트의 모든 곡을 반환. [(project_name, Song), ...]"""
    results = []
    if not OUTPUT_DIR.exists():
        return results

    for project_dir in sorted(OUTPUT_DIR.iterdir()):
        if not project_dir.is_dir():
            continue
        for song_dir in sorted(project_dir.iterdir()):
            if not song_dir.is_dir() or not song_dir.name.startswith("song_"):
                continue
            meta_path = song_dir / "meta.json"
            if meta_path.exists():
                with open(meta_path, encoding="utf-8") as f:
                    data = json.load(f)
                results.append((project_dir.name, Song(**data)))
    return results
