"""CLI 진입점. Typer 앱. 명령어 라우팅."""

from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from song_maker import __version__
from song_maker import config as cfg

app = typer.Typer(
    name="songmaker",
    help="YouTube 트렌드 기반 AI 곡 생성 자동화 CLI 도구",
    no_args_is_help=True,
)
console = Console()


def version_callback(value: bool) -> None:
    if value:
        console.print(f"songmaker v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None, "--version", "-V", callback=version_callback, is_eager=True,
        help="버전 출력",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="상세 로그 출력"),
) -> None:
    """Song Maker CLI."""
    pass


@app.command()
def run(
    region: str = typer.Option("KR", "--region", "-r", help="트렌드 지역 코드"),
    project: str = typer.Option("", "--project", "-p", help="프로젝트 이름"),
    count: int = typer.Option(1, "--count", "-n", help="생성할 곡 수 (1~10)"),
    subtitles: bool = typer.Option(False, "--subtitles", "-s", help="가사 자막 포함"),
    fade: float = typer.Option(2, "--fade", "-f", help="페이드인/아웃 (초)"),
    skip_upload: bool = typer.Option(False, "--skip-upload", help="업로드 건너뛰기"),
) -> None:
    """전체 파이프라인을 실행합니다. (Stage 1~6)"""
    from song_maker.gates import Check, GateResult, run_gate
    from song_maker.models import SongRequest
    from song_maker.storage import (
        create_song,
        generate_project_name,
        get_song_dir,
        save_project_meta,
        save_song_meta,
    )

    config = cfg.load_config()
    count = max(1, min(10, count))

    # ========== Stage 1: 트렌드 조사 ==========
    console.print("\n  [bold]Stage 1: 트렌드 조사[/bold]")
    trend_report = None
    api_key = cfg.get(config, "youtube", "api_key")
    if api_key:
        from song_maker.trend.analyzer import analyze, print_report
        from song_maker.trend.youtube import fetch_trending, verify_gate1

        console.print(f"  유튜브 인기 음악 ({region}) 조회 중...\n")
        items = fetch_trending(api_key, region=region)
        trend_report = analyze(items, region=region)

        gate1 = verify_gate1(trend_report)
        if not run_gate(gate1, "트렌드 조사"):
            raise typer.Exit(1)
        print_report(trend_report)
    else:
        console.print("  [yellow][경고][/yellow] YouTube API 키 미설정. 트렌드 조사를 건너뜁니다.\n")

    # ========== Stage 2: 사용자 입력 ==========
    console.print("\n  [bold]Stage 2: 곡 정보 입력[/bold]\n")

    if trend_report and trend_report.top_genres:
        console.print(f"  트렌드 장르: {', '.join(trend_report.top_genres)}")

    genre = typer.prompt("  장르 (예: 발라드, K-pop, 힙합)")
    mood = typer.prompt("  분위기 (예: 밝은, 슬픈, 몽환적)")
    theme = typer.prompt("  곡의 주제 (예: 봄날의 설렘)")
    keywords_raw = typer.prompt("  가사 키워드 (쉼표 구분, Enter=건너뛰기)", default="")
    lyrics_keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()] if keywords_raw else []
    reference = typer.prompt("  참고곡 (Enter=건너뛰기)", default="")

    request = SongRequest(
        genre=genre, mood=mood, theme=theme,
        lyrics_keywords=lyrics_keywords,
        reference_song=reference or None,
        count=count,
    )

    # Gate 2
    gate2_checks = [
        Check(name="genre", passed=bool(request.genre.strip()), message="장르를 입력해주세요."),
        Check(name="mood", passed=bool(request.mood.strip()), message="분위기를 입력해주세요."),
        Check(name="theme", passed=bool(request.theme.strip()), message="주제를 입력해주세요."),
    ]
    gate2 = GateResult(gate="gate2", checks=gate2_checks)
    if not run_gate(gate2, "사용자 입력"):
        raise typer.Exit(1)

    # 확인
    from rich.table import Table as RichTable
    confirm_table = RichTable(title="입력 요약")
    confirm_table.add_column("항목", width=15)
    confirm_table.add_column("값", width=35)
    confirm_table.add_row("장르", request.genre)
    confirm_table.add_row("분위기", request.mood)
    confirm_table.add_row("주제", request.theme)
    confirm_table.add_row("가사 키워드", ", ".join(request.lyrics_keywords) or "-")
    confirm_table.add_row("참고곡", request.reference_song or "-")
    confirm_table.add_row("곡 수", str(request.count))
    console.print(confirm_table)

    if not typer.confirm("\n  이 설정으로 진행하시겠습니까?", default=True):
        raise typer.Exit()

    # ========== Stage 3~6: 곡별 처리 ==========
    project_name = project or generate_project_name()
    song_ids: list[str] = []
    results: list[dict] = []

    for i in range(request.count):
        console.print(f"\n  {'=' * 50}")
        console.print(f"  곡 {i + 1}/{request.count}")
        console.print(f"  {'=' * 50}")

        song = create_song(project_name, request)
        song_ids.append(song.id)
        song_dir = get_song_dir(project_name, song.id)
        result_info = {"id": song.id, "status": "failed"}

        # --- Stage 3: 곡 생성 ---
        console.print(f"\n  [bold]Stage 3: 곡 생성[/bold] (ID: {song.id})")
        try:
            from song_maker.creator.suno import generate_song, verify_gate3

            song = generate_song(config, song, song_dir)
            save_song_meta(project_name, song)
            console.print(f"  [green]오디오 저장[/green]: {song.audio_path}")

            gate3 = verify_gate3(song, song_dir)
            song.gates["gate3"] = gate3.to_dict()
            if not run_gate(gate3, "곡 생성"):
                save_song_meta(project_name, song)
                results.append(result_info)
                continue
        except Exception as e:
            console.print(f"  [red][에러][/red] 곡 생성 실패: {e}")
            console.print("  songmaker import <mp3> 로 수동 임포트할 수 있습니다.")
            save_song_meta(project_name, song)
            results.append(result_info)
            continue

        # --- Stage 4: 이미지 생성 ---
        console.print(f"\n  [bold]Stage 4: 이미지 생성[/bold]")
        gemini_key = cfg.get(config, "gemini", "api_key")
        if gemini_key:
            try:
                from song_maker.imager.gemini import generate_images, verify_gate4

                song = generate_images(config, song, song_dir)
                console.print(f"  [green]이미지 저장[/green]: {song.background_path}")

                gate4 = verify_gate4(song, song_dir)
                song.gates["gate4"] = gate4.to_dict()
                run_gate(gate4, "이미지 생성")
            except Exception as e:
                console.print(f"  [yellow][경고][/yellow] 이미지 생성 실패: {e}")
        else:
            console.print("  [yellow][경고][/yellow] Gemini API 키 미설정. 건너뜁니다.")

        save_song_meta(project_name, song)

        # --- Stage 5: 렌더링 ---
        if song.audio_path and song.background_path:
            console.print(f"\n  [bold]Stage 5: 영상 렌더링[/bold]")
            try:
                from song_maker.renderer.ffmpeg import render as do_render, verify_gate5

                song = do_render(song, song_dir, config, subtitles=subtitles, fade=fade)
                console.print(f"  [green]영상 저장[/green]: {song.video_path}")

                gate5 = verify_gate5(song, song_dir)
                song.gates["gate5"] = gate5.to_dict()
                if not run_gate(gate5, "렌더링"):
                    save_song_meta(project_name, song)
                    results.append(result_info)
                    continue
            except Exception as e:
                console.print(f"  [red][에러][/red] 렌더링 실패: {e}")
                save_song_meta(project_name, song)
                results.append(result_info)
                continue
        else:
            console.print("\n  [yellow][경고][/yellow] 오디오 또는 배경 이미지 없음. 렌더링을 건너뜁니다.")

        save_song_meta(project_name, song)

        # --- Stage 6: 업로드 ---
        if song.video_path and not skip_upload:
            console.print(f"\n  [bold]Stage 6: YouTube 업로드[/bold]")
            privacy = cfg.get(config, "upload", "default_privacy") or "private"
            try:
                from song_maker.uploader.youtube import upload as do_upload, verify_gate6

                song = do_upload(song, song_dir, privacy=privacy)

                gate6 = verify_gate6(song)
                song.gates["gate6"] = gate6.to_dict()
                run_gate(gate6, "업로드")

                console.print(f"  [green]업로드 완료[/green] ({privacy}): {song.youtube_url}")
                result_info["url"] = song.youtube_url
            except Exception as e:
                console.print(f"  [red][에러][/red] 업로드 실패: {e}")
                console.print(f"  수동 업로드: songmaker upload {song.id}")
        elif skip_upload:
            console.print("\n  업로드 건너뛰기 (--skip-upload)")

        save_song_meta(project_name, song)
        result_info["status"] = song.status
        results.append(result_info)

    # ========== 결과 요약 ==========
    save_project_meta(project_name, song_ids)

    console.print(f"\n  {'=' * 50}")
    console.print(f"  [bold]완료![/bold] 프로젝트: {project_name}")
    console.print(f"  {'=' * 50}")

    for r in results:
        url = r.get("url", "")
        url_str = f" → {url}" if url else ""
        console.print(f"  곡 {r['id']}: {r['status']}{url_str}")


@app.command()
def trend(
    region: str = typer.Option("KR", "--region", "-r", help="트렌드 지역 코드"),
    count: int = typer.Option(20, "--count", "-n", help="조회할 곡 수 (최대 50)"),
) -> None:
    """YouTube 인기 음악 트렌드를 조회합니다."""
    from song_maker.gates import run_gate
    from song_maker.trend.analyzer import analyze, print_report
    from song_maker.trend.youtube import fetch_trending

    config = cfg.load_config()
    api_key = cfg.get(config, "youtube", "api_key")

    if not api_key:
        console.print("[red][에러][/red] YouTube API 키가 설정되지 않았습니다.")
        console.print("  songmaker config 명령으로 설정하세요.")
        raise typer.Exit(1)

    console.print(f"\n  유튜브 인기 음악 ({region}) 조회 중...\n")

    items = fetch_trending(api_key, region=region, max_results=count)
    report = analyze(items, region=region)

    # Gate 1 검증
    from song_maker.trend.youtube import verify_gate1

    gate_result = verify_gate1(report)
    if not run_gate(gate_result, "트렌드 조사"):
        raise typer.Exit(1)

    print_report(report)


@app.command()
def create(
    region: str = typer.Option("KR", "--region", "-r", help="트렌드 지역 코드"),
    project: str = typer.Option("", "--project", "-p", help="프로젝트 이름"),
    skip_trend: bool = typer.Option(False, "--skip-trend", help="트렌드 조사 건너뛰기"),
) -> None:
    """트렌드 조사 → 사용자 입력 → 곡 생성 → 이미지 생성."""
    from song_maker.gates import Check, GateResult, run_gate
    from song_maker.models import SongRequest
    from song_maker.storage import (
        create_song,
        generate_project_name,
        get_song_dir,
        save_project_meta,
        save_song_meta,
    )

    config = cfg.load_config()

    # --- Stage 1: 트렌드 조사 (선택) ---
    trend_report = None
    if not skip_trend:
        api_key = cfg.get(config, "youtube", "api_key")
        if api_key:
            from song_maker.trend.analyzer import analyze, print_report
            from song_maker.trend.youtube import fetch_trending, verify_gate1

            console.print(f"\n  유튜브 인기 음악 ({region}) 조회 중...\n")
            items = fetch_trending(api_key, region=region)
            trend_report = analyze(items, region=region)

            gate_result = verify_gate1(trend_report)
            run_gate(gate_result, "트렌드 조사")
            print_report(trend_report)
        else:
            console.print("  [yellow][경고][/yellow] YouTube API 키 미설정. 트렌드 조사를 건너뜁니다.\n")

    # --- Stage 2: 사용자 입력 ---
    console.print("\n  곡 정보 입력\n")

    # 장르 선택
    if trend_report and trend_report.top_genres:
        console.print(f"  트렌드 장르: {', '.join(trend_report.top_genres)}")
    genre = typer.prompt("  장르 (예: 발라드, K-pop, 힙합)")
    mood = typer.prompt("  분위기 (예: 밝은, 슬픈, 몽환적, 에너지틱)")
    theme = typer.prompt("  곡의 주제 (예: 봄날의 설렘)")

    keywords_raw = typer.prompt("  가사 키워드 (쉼표 구분, Enter=건너뛰기)", default="")
    lyrics_keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()] if keywords_raw else []

    reference = typer.prompt("  참고곡 (Enter=건너뛰기)", default="")
    count = typer.prompt("  생성할 곡 수 (1~10)", default="1")

    try:
        count_int = int(count)
        count_int = max(1, min(10, count_int))
    except ValueError:
        count_int = 1

    request = SongRequest(
        genre=genre,
        mood=mood,
        theme=theme,
        lyrics_keywords=lyrics_keywords,
        reference_song=reference or None,
        count=count_int,
    )

    # Gate 2: 입력 검증
    gate2_checks = [
        Check(name="genre", passed=bool(request.genre.strip()), message="장르를 입력해주세요."),
        Check(name="mood", passed=bool(request.mood.strip()), message="분위기를 입력해주세요."),
        Check(name="theme", passed=bool(request.theme.strip()), message="주제를 입력해주세요."),
    ]
    gate2 = GateResult(gate="gate2", checks=gate2_checks)
    if not run_gate(gate2, "사용자 입력"):
        raise typer.Exit(1)

    # 입력 확인
    confirm_table = Table(title="입력 요약")
    confirm_table.add_column("항목", width=15)
    confirm_table.add_column("값", width=35)
    confirm_table.add_row("장르", request.genre)
    confirm_table.add_row("분위기", request.mood)
    confirm_table.add_row("주제", request.theme)
    confirm_table.add_row("가사 키워드", ", ".join(request.lyrics_keywords) or "-")
    confirm_table.add_row("참고곡", request.reference_song or "-")
    confirm_table.add_row("곡 수", str(request.count))
    console.print(confirm_table)

    if not typer.confirm("\n  이 설정으로 진행하시겠습니까?", default=True):
        console.print("  취소되었습니다.")
        raise typer.Exit()

    # --- Stage 3 + 4: 곡 생성 + 이미지 생성 ---
    project_name = project or generate_project_name()
    song_ids: list[str] = []

    for i in range(request.count):
        if request.count > 1:
            console.print(f"\n  --- 곡 {i + 1}/{request.count} ---")

        song = create_song(project_name, request)
        song_ids.append(song.id)
        song_dir = get_song_dir(project_name, song.id)

        # Stage 3: Suno 곡 생성
        try:
            from song_maker.creator.suno import generate_song

            console.print(f"\n  곡 생성 중... (ID: {song.id})")
            song = generate_song(config, song, song_dir)
            save_song_meta(project_name, song)
            console.print(f"  [green]오디오 저장[/green]: {song_dir / 'audio.mp3'}")
        except Exception as e:
            console.print(f"  [red][에러][/red] 곡 생성 실패: {e}")
            console.print("  songmaker import <mp3> 로 수동 임포트할 수 있습니다.")
            save_song_meta(project_name, song)
            continue

        # Gate 3 검증
        from song_maker.creator.suno import verify_gate3

        gate3 = verify_gate3(song, song_dir)
        song.gates["gate3"] = gate3.to_dict()
        if not run_gate(gate3, "곡 생성"):
            save_song_meta(project_name, song)
            continue

        # Stage 4: Gemini 이미지 생성
        gemini_key = cfg.get(config, "gemini", "api_key")
        if gemini_key:
            try:
                from song_maker.imager.gemini import generate_images

                console.print("\n  배경 이미지 생성 중...")
                song = generate_images(config, song, song_dir)
                console.print(f"  [green]이미지 저장[/green]: {song_dir / 'background.png'}")
            except Exception as e:
                console.print(f"  [yellow][경고][/yellow] 이미지 생성 실패: {e}")

            # Gate 4 검증
            from song_maker.imager.gemini import verify_gate4

            gate4 = verify_gate4(song, song_dir)
            song.gates["gate4"] = gate4.to_dict()
            run_gate(gate4, "이미지 생성")
        else:
            console.print("  [yellow][경고][/yellow] Gemini API 키 미설정. 이미지 생성을 건너뜁니다.")

        save_song_meta(project_name, song)

    save_project_meta(project_name, song_ids)
    console.print(f"\n  [green]완료![/green] 프로젝트: {project_name}, 곡 {len(song_ids)}개 생성")
    for sid in song_ids:
        console.print(f"    songmaker image {sid}  (이미지 재생성)")
        console.print(f"    songmaker render {sid} (렌더링)")


@app.command()
def image(
    song_id: str = typer.Argument(..., help="곡 ID"),
) -> None:
    """곡의 배경 이미지와 썸네일을 (재)생성합니다."""
    from song_maker.gates import run_gate
    from song_maker.storage import save_song_meta

    config = cfg.load_config()
    gemini_key = cfg.get(config, "gemini", "api_key")
    if not gemini_key:
        console.print("[red][에러][/red] Gemini API 키가 설정되지 않았습니다.")
        console.print("  songmaker config 명령으로 설정하세요.")
        raise typer.Exit(1)

    project_name, song, song_dir = _find_song(song_id)

    console.print(f"\n  이미지 (재)생성 중... (ID: {song.id})")
    try:
        from song_maker.imager.gemini import generate_images, verify_gate4

        song = generate_images(config, song, song_dir)
        console.print(f"  [green]배경 저장[/green]: {song_dir / 'background.png'}")
        console.print(f"  [green]썸네일 저장[/green]: {song_dir / 'thumbnail.png'}")

        gate4 = verify_gate4(song, song_dir)
        song.gates["gate4"] = gate4.to_dict()
        run_gate(gate4, "이미지 생성")
    except Exception as e:
        console.print(f"  [red][에러][/red] 이미지 생성 실패: {e}")
        raise typer.Exit(1)

    save_song_meta(project_name, song)
    console.print(f"  다음 단계: songmaker render {song.id}")


@app.command(name="import")
def import_mp3(
    mp3_path: str = typer.Argument(..., help="MP3 파일 경로"),
    genre: str = typer.Option(..., "--genre", "-g", help="장르"),
    mood: str = typer.Option(..., "--mood", "-m", help="분위기"),
    theme: str = typer.Option(..., "--theme", "-t", help="주제"),
    lyrics: str = typer.Option("", "--lyrics", "-l", help="가사 파일 경로"),
    project: str = typer.Option("", "--project", "-p", help="프로젝트 이름"),
) -> None:
    """MP3 파일을 수동 임포트합니다. (Suno 대안)"""
    import shutil
    from pathlib import Path

    from song_maker.models import SongRequest
    from song_maker.storage import (
        create_song,
        generate_project_name,
        get_song_dir,
        save_project_meta,
        save_song_meta,
    )

    src = Path(mp3_path)
    if not src.exists():
        console.print(f"[red][에러][/red] 파일을 찾을 수 없습니다: {mp3_path}")
        raise typer.Exit(1)

    project_name = project or generate_project_name()
    request = SongRequest(genre=genre, mood=mood, theme=theme)
    song = create_song(project_name, request)
    song_dir = get_song_dir(project_name, song.id)

    # MP3 복사
    dest = song_dir / "audio.mp3"
    shutil.copy2(src, dest)
    song.audio_path = "audio.mp3"
    song.status = "created"

    # 가사 파일 복사 (선택)
    if lyrics:
        lyrics_src = Path(lyrics)
        if lyrics_src.exists():
            shutil.copy2(lyrics_src, song_dir / "lyrics.txt")
            song.lyrics_path = "lyrics.txt"

    save_song_meta(project_name, song)
    save_project_meta(project_name, [song.id])

    console.print(f"\n  [green]임포트 완료![/green]")
    console.print(f"  프로젝트: {project_name}")
    console.print(f"  곡 ID: {song.id}")
    console.print(f"  다음 단계: songmaker image {song.id}")


def _find_song(song_id: str) -> tuple[str, "Song", "Path"]:
    """song_id로 프로젝트명, Song, song_dir를 찾는다."""
    from song_maker.storage import list_all_songs, get_song_dir

    for project_name, song in list_all_songs():
        if song.id == song_id or song.id.startswith(song_id):
            song_dir = get_song_dir(project_name, song.id)
            return project_name, song, song_dir

    console.print(f"[red][에러][/red] 곡을 찾을 수 없습니다: {song_id}")
    console.print("  songmaker list-songs 로 곡 목록을 확인하세요.")
    raise typer.Exit(1)


@app.command()
def render(
    song_id: str = typer.Argument(..., help="곡 ID"),
    subtitles: bool = typer.Option(False, "--subtitles", "-s", help="가사 자막 포함"),
    fade: float = typer.Option(0, "--fade", "-f", help="페이드인/아웃 (초)"),
    resolution: str = typer.Option("", "--resolution", help="해상도 (예: 1920x1080)"),
) -> None:
    """곡을 MP4 영상으로 렌더링합니다."""
    from song_maker.gates import run_gate
    from song_maker.renderer.ffmpeg import render as do_render, verify_gate5
    from song_maker.storage import save_song_meta

    config = cfg.load_config()
    project_name, song, song_dir = _find_song(song_id)

    if not song.audio_path:
        console.print("[red][에러][/red] 오디오 파일이 없습니다. 먼저 곡을 생성하세요.")
        raise typer.Exit(1)

    if not song.background_path:
        console.print("[red][에러][/red] 배경 이미지가 없습니다. songmaker image 를 먼저 실행하세요.")
        raise typer.Exit(1)

    console.print(f"\n  영상 렌더링 중... (ID: {song.id})")
    try:
        song = do_render(song, song_dir, config, subtitles=subtitles, fade=fade, resolution=resolution)
    except Exception as e:
        console.print(f"  [red][에러][/red] 렌더링 실패: {e}")
        raise typer.Exit(1)

    # Gate 5
    gate5 = verify_gate5(song, song_dir)
    song.gates["gate5"] = gate5.to_dict()
    if not run_gate(gate5, "렌더링"):
        save_song_meta(project_name, song)
        raise typer.Exit(1)

    save_song_meta(project_name, song)
    console.print(f"  [green]영상 저장[/green]: {song_dir / 'video.mp4'}")
    console.print(f"  다음 단계: songmaker upload {song.id}")


@app.command()
def upload(
    song_id: str = typer.Argument(..., help="곡 ID"),
    privacy: str = typer.Option("private", "--privacy", help="공개 설정 (private/unlisted/public)"),
) -> None:
    """영상을 YouTube에 업로드합니다."""
    from song_maker.gates import run_gate
    from song_maker.storage import save_song_meta
    from song_maker.uploader.youtube import upload as do_upload, verify_gate6, set_public

    project_name, song, song_dir = _find_song(song_id)

    if not song.video_path:
        console.print("[red][에러][/red] 영상 파일이 없습니다. songmaker render 를 먼저 실행하세요.")
        raise typer.Exit(1)

    console.print(f"\n  YouTube 업로드 중... (ID: {song.id})")
    try:
        song = do_upload(song, song_dir, privacy=privacy)
    except FileNotFoundError as e:
        console.print(f"  [red][에러][/red] {e}")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"  [red][에러][/red] 업로드 실패: {e}")
        raise typer.Exit(1)

    # Gate 6
    gate6 = verify_gate6(song)
    song.gates["gate6"] = gate6.to_dict()
    run_gate(gate6, "업로드")

    save_song_meta(project_name, song)
    console.print(f"  [green]업로드 완료[/green] ({privacy}): {song.youtube_url}")

    # 공개 전환 확인
    if privacy == "private":
        if typer.confirm("\n  공개로 전환하시겠습니까?", default=False):
            video_id = song.youtube_url.split("/")[-1] if song.youtube_url else ""
            if video_id:
                set_public(video_id)
                console.print("  [green]공개로 전환되었습니다.[/green]")


@app.command()
def status(
    song_id: str = typer.Argument(..., help="곡 ID"),
) -> None:
    """곡 상태 및 Gate 검증 이력을 표시합니다."""
    project_name, song, song_dir = _find_song(song_id)

    # 곡 정보
    info_table = Table(title=f"곡 상태: {song.id}")
    info_table.add_column("항목", width=15)
    info_table.add_column("값", width=40)
    info_table.add_row("프로젝트", project_name)
    info_table.add_row("장르", song.genre)
    info_table.add_row("분위기", song.mood)
    info_table.add_row("주제", song.theme)
    info_table.add_row("상태", song.status)
    info_table.add_row("오디오", song.audio_path or "-")
    info_table.add_row("배경", song.background_path or "-")
    info_table.add_row("썸네일", song.thumbnail_path or "-")
    info_table.add_row("영상", song.video_path or "-")
    info_table.add_row("YouTube", song.youtube_url or "-")
    console.print(info_table)

    # Gate 이력
    if song.gates:
        gate_table = Table(title="Gate 검증 이력")
        gate_table.add_column("Gate", width=8)
        gate_table.add_column("결과", width=8)
        gate_table.add_column("시간", width=22)
        gate_table.add_column("비고", width=30)

        for gate_name in ["gate1", "gate2", "gate3", "gate4", "gate5", "gate6"]:
            gate_data = song.gates.get(gate_name)
            if gate_data:
                passed = "통과" if gate_data.get("passed") else "실패"
                ts = gate_data.get("timestamp", "-")[:19]
                warnings = gate_data.get("warnings", [])
                failures = gate_data.get("failures", [])
                note = ", ".join(warnings + failures) if (warnings or failures) else ""
                gate_table.add_row(gate_name.upper().replace("GATE", "Gate "), passed, ts, note[:30])
            else:
                gate_table.add_row(gate_name.upper().replace("GATE", "Gate "), "대기", "-", "")

        console.print(gate_table)


@app.command()
def list_songs() -> None:
    """생성된 곡 목록을 표시합니다."""
    from song_maker.storage import list_all_songs

    songs = list_all_songs()
    if not songs:
        console.print("  생성된 곡이 없습니다.")
        return

    table = Table(title="곡 목록")
    table.add_column("ID", width=10)
    table.add_column("주제", width=15)
    table.add_column("장르", width=10)
    table.add_column("상태", width=10)
    table.add_column("프로젝트", width=20)
    table.add_column("생성일", width=18)

    for project_name, song in songs:
        created = song.created_at.strftime("%Y-%m-%d %H:%M") if song.created_at else "-"
        table.add_row(
            song.id,
            song.theme[:15] if song.theme else "-",
            song.genre,
            song.status,
            project_name,
            created,
        )

    console.print(table)


@app.command()
def config(
    show: bool = typer.Option(False, "--show", help="현재 설정 표시"),
) -> None:
    """API 키를 설정합니다."""
    current = cfg.load_config()

    if show:
        table = Table(title="현재 설정")
        table.add_column("항목", width=25)
        table.add_column("값", width=40)

        table.add_row("YouTube API Key", cfg.mask_key(cfg.get(current, "youtube", "api_key")))
        table.add_row("YouTube Region", cfg.get(current, "youtube", "default_region"))
        table.add_row("Gemini API Key", cfg.mask_key(cfg.get(current, "gemini", "api_key")))
        table.add_row("Gemini Model", cfg.get(current, "gemini", "model"))
        table.add_row("Suno API URL", cfg.get(current, "suno", "api_url"))
        table.add_row("Suno Provider", cfg.get(current, "suno", "provider"))
        table.add_row("Suno Cookie", cfg.mask_key(cfg.get(current, "suno", "cookie")))
        table.add_row("2Captcha Key", cfg.mask_key(cfg.get(current, "suno", "twocaptcha_key")))
        table.add_row("해상도", cfg.get(current, "render", "resolution"))
        table.add_row("기본 공개 설정", cfg.get(current, "upload", "default_privacy"))

        console.print(table)
        return

    # 대화형 설정
    console.print("\n  API 키 설정\n")

    youtube_key = typer.prompt(
        "  YouTube API Key",
        default=cfg.get(current, "youtube", "api_key") or "",
        show_default=False,
    )
    gemini_key = typer.prompt(
        "  Gemini API Key",
        default=cfg.get(current, "gemini", "api_key") or "",
        show_default=False,
    )
    suno_url = typer.prompt(
        "  Suno API URL",
        default=cfg.get(current, "suno", "api_url"),
    )

    current["youtube"]["api_key"] = youtube_key
    current["gemini"]["api_key"] = gemini_key
    current["suno"]["api_url"] = suno_url

    cfg.save_config(current)
    console.print(f"\n  [green]설정 저장 완료[/green]: {cfg.CONFIG_PATH}")
