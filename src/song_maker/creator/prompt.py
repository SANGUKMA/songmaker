"""사용자 입력 → Suno 프롬프트 변환."""

from song_maker.models import SongRequest

GENRE_TAG_MAP = {
    "발라드": "ballad, emotional, piano",
    "K-pop": "kpop, catchy, upbeat",
    "힙합": "hiphop, rap, beat",
    "인디": "indie, acoustic, mellow",
    "댄스": "dance, edm, electronic",
    "R&B": "rnb, soul, groove",
    "록": "rock, guitar, band",
    "트로트": "trot, traditional korean",
    "팝": "pop, catchy, melodic",
}

MOOD_TAG_MAP = {
    "밝은": "bright, cheerful, happy",
    "슬픈": "sad, melancholy, emotional",
    "몽환적": "dreamy, ethereal, atmospheric",
    "에너지틱": "energetic, powerful, dynamic",
    "잔잔한": "calm, peaceful, gentle",
    "어두운": "dark, moody, intense",
}


def _map_tags(genre: str, mood: str) -> str:
    """장르 + 분위기를 영문 태그 문자열로 변환."""
    genre_tags = GENRE_TAG_MAP.get(genre, genre.lower())
    mood_tags = MOOD_TAG_MAP.get(mood, mood.lower())
    return f"{genre_tags}, {mood_tags}"


def build_suno_prompt(request: SongRequest) -> dict:
    """SongRequest → Suno API 요청 바디로 변환.

    키워드가 있으면 커스텀 가사 모드, 없으면 자동 가사 모드.
    """
    tags = _map_tags(request.genre, request.mood)

    if request.lyrics_keywords:
        # 모드 B: 커스텀 가사 (키워드 기반)
        lyrics_hint = ", ".join(request.lyrics_keywords)
        return {
            "prompt": f"A {request.mood} {request.genre} song about {request.theme}. Keywords: {lyrics_hint}",
            "tags": tags,
            "title": request.theme,
            "make_instrumental": False,
            "wait_audio": False,
        }

    # 모드 A: 자동 가사
    return {
        "prompt": f"A {request.mood} {request.genre} song about {request.theme}",
        "tags": tags,
        "make_instrumental": False,
        "wait_audio": False,
    }
