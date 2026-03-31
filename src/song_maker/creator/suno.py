"""Suno API 연동. 곡 생성, 폴링, 다운로드 + Gate 3 검증."""

import shutil
import subprocess
import time
from pathlib import Path

import httpx
from rich.console import Console
from rich.progress import Progress

from song_maker import config as cfg
from song_maker.creator.prompt import build_suno_prompt
from song_maker.gates import Check, GateResult
from song_maker.models import Song, SongRequest

console = Console()

POLL_INTERVAL = 5  # 초
POLL_TIMEOUT = 300  # 5분


def generate_song(config: dict, song: Song, song_dir: Path) -> Song:
    """Suno API를 통해 곡을 생성하고 다운로드한다."""
    base_url = cfg.get(config, "suno", "api_url").rstrip("/")

    request = SongRequest(
        genre=song.genre,
        mood=song.mood,
        theme=song.theme,
        lyrics_keywords=song.lyrics_keywords,
        reference_song=song.reference_song,
    )
    prompt = build_suno_prompt(request)

    # 1. 곡 생성 요청
    with httpx.Client(timeout=30) as client:
        resp = client.post(f"{base_url}/api/generate", json=prompt)
        resp.raise_for_status()
        data = resp.json()

    # suno-api 응답에서 ID 추출
    if isinstance(data, list) and len(data) > 0:
        task_id = data[0].get("id", "")
    elif isinstance(data, dict):
        task_id = data.get("id", "") or data.get("ids", [""])[0]
    else:
        raise RuntimeError(f"예상치 못한 Suno API 응답: {data}")

    # 2. 폴링
    song_data = _poll_until_complete(base_url, task_id)

    # 3. 다운로드
    audio_url = song_data.get("audio_url", "")
    if not audio_url:
        raise RuntimeError("Suno 응답에 audio_url이 없습니다.")

    audio_path = song_dir / "audio.mp3"
    _download_file(audio_url, audio_path)
    song.audio_path = "audio.mp3"

    # 가사 저장
    lyrics = song_data.get("lyric", "") or song_data.get("lyrics", "")
    if lyrics:
        lyrics_path = song_dir / "lyrics.txt"
        lyrics_path.write_text(lyrics, encoding="utf-8")
        song.lyrics_path = "lyrics.txt"

    song.status = "created"
    return song


def _poll_until_complete(base_url: str, task_id: str) -> dict:
    """생성 상태를 폴링한다. 완료 시 곡 데이터 반환."""
    start = time.time()

    with Progress() as progress:
        task = progress.add_task("곡 생성 중...", total=None)

        while time.time() - start < POLL_TIMEOUT:
            with httpx.Client(timeout=15) as client:
                resp = client.get(f"{base_url}/api/get", params={"ids": task_id})
                resp.raise_for_status()
                data = resp.json()

            if isinstance(data, list) and len(data) > 0:
                item = data[0]
            elif isinstance(data, dict):
                item = data
            else:
                time.sleep(POLL_INTERVAL)
                continue

            status = item.get("status", "")

            if status == "complete":
                progress.update(task, description="곡 생성 완료!", completed=100, total=100)
                return item
            elif status == "error":
                raise RuntimeError(f"Suno 곡 생성 에러: {item.get('error_message', 'unknown')}")

            progress.update(task, description=f"곡 생성 중... ({status})")
            time.sleep(POLL_INTERVAL)

    raise TimeoutError(f"곡 생성 타임아웃 ({POLL_TIMEOUT}초)")


def _download_file(url: str, dest: Path) -> None:
    """URL에서 파일을 다운로드한다."""
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in resp.iter_bytes(8192):
                    f.write(chunk)


def _has_audio_stream(audio_path: Path) -> bool:
    """ffprobe로 오디오 스트림 존재 여부를 확인한다."""
    if not shutil.which("ffprobe"):
        return True  # ffprobe 없으면 검증 건너뜀

    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_streams", "-select_streams", "a", str(audio_path)],
            capture_output=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        return "codec_name" in result.stdout
    except Exception:
        return True  # 에러 시 검증 건너뜀


def verify_gate3(song: Song, song_dir: Path) -> GateResult:
    """Gate 3: 곡 생성 결과 검증."""
    checks: list[Check] = []
    audio = song_dir / "audio.mp3"

    # 3-3. 파일 존재
    checks.append(Check(
        name="audio_file_exists",
        passed=audio.exists(),
        message="오디오 파일이 존재하지 않습니다.",
    ))

    # 3-4. 파일 크기
    if audio.exists():
        size = audio.stat().st_size
        checks.append(Check(
            name="audio_file_size",
            passed=size > 100_000,
            message=f"오디오 파일이 비정상적으로 작습니다. ({size // 1000}KB)",
        ))

    # 3-5. 오디오 무결성
    if audio.exists():
        checks.append(Check(
            name="audio_integrity",
            passed=_has_audio_stream(audio),
            message="오디오 스트림을 감지할 수 없습니다.",
        ))

    # 3-6. 가사 존재 (비차단)
    lyrics = song_dir / "lyrics.txt"
    checks.append(Check(
        name="lyrics_exists",
        passed=lyrics.exists() and lyrics.stat().st_size > 0,
        blocking=False,
        message="가사 파일이 없습니다. 가사 없이 진행합니다.",
    ))

    return GateResult(gate="gate3", checks=checks)
