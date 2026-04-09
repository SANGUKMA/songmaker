# Song Maker

YouTube 트렌드 기반 AI 곡 생성 → 렌더링 → 업로드 자동화 CLI 도구

## 요구 사항

- Python 3.11 이상
- FFmpeg (렌더링에 필요)

## 설치

```bash
git clone https://github.com/SANGUKMA/songmaker.git
cd songmaker
pip install -e .
```

## API 키 설정

Song Maker를 사용하려면 외부 서비스 API 키가 필요합니다. 두 가지 방법으로 설정할 수 있습니다.

### 방법 1: 대화형 설정 (권장)

```bash
songmaker config
```

프롬프트에 따라 API 키를 입력하면 `~/.songmaker/config.toml`에 저장됩니다.

설정 확인:

```bash
songmaker config --show
```

### 방법 2: 환경변수

셸 프로필(`~/.bashrc`, `~/.zshrc` 등)에 추가하거나, 실행 전에 직접 설정합니다.

```bash
# 필수
export SONGMAKER_GEMINI_API_KEY="your-gemini-api-key"

# YouTube 트렌드 조사용 (선택)
export SONGMAKER_YOUTUBE_API_KEY="your-youtube-api-key"

# Suno 설정 (선택)
export SONGMAKER_SUNO_API_URL="http://localhost:3000"
export SONGMAKER_SUNO_COOKIE="your-suno-cookie"
export SONGMAKER_SUNO_PROVIDER="local"
```

> 환경변수는 `config.toml` 값보다 우선 적용됩니다.

### API 키 발급처

| 서비스 | 용도 | 발급 |
|--------|------|------|
| Gemini | 배경 이미지 생성 | [Google AI Studio](https://aistudio.google.com/apikey) |
| YouTube Data API v3 | 트렌드 조사 | [Google Cloud Console](https://console.cloud.google.com/) |
| Suno | AI 작곡 | [Suno API](https://suno.com/) 쿠키 또는 로컬 서버 |

## 사용법

### 전체 파이프라인 실행

```bash
songmaker run
```

주요 옵션:

```bash
songmaker run --region US --count 3 --subtitles --fade 2
```

### 개별 명령어

```bash
songmaker trend              # 트렌드 조사
songmaker create             # 곡 생성 (트렌드 → 입력 → 작곡)
songmaker image <song-id>    # 배경 이미지 생성
songmaker render <song-id>   # 영상 렌더링
songmaker upload <song-id>   # YouTube 업로드
songmaker import <mp3-path>  # 외부 MP3 가져오기
songmaker status <song-id>   # 곡 상태 확인
songmaker list-songs         # 곡 목록
songmaker config --show      # 현재 설정 확인
```

## 파이프라인 구조

```
Stage 1: 트렌드 조사 (YouTube)
Stage 2: 사용자 입력 (장르/분위기/주제)
Stage 3: AI 작곡 (Suno)
Stage 4: 이미지 생성 (Gemini)
Stage 5: 영상 렌더링 (FFmpeg)
Stage 6: YouTube 업로드
```

각 스테이지는 Gate 검증을 통과해야 다음 단계로 진행됩니다.

## 라이선스

MIT
