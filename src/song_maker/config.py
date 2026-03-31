"""설정 관리. TOML 로드/저장, API 키 제공, 환경변수 오버라이드."""

import os
import tomllib
from pathlib import Path

import tomli_w

CONFIG_DIR = Path.home() / ".songmaker"
CONFIG_PATH = CONFIG_DIR / "config.toml"

DEFAULT_CONFIG = {
    "youtube": {
        "api_key": "",
        "client_id": "",
        "client_secret": "",
        "default_region": "KR",
    },
    "suno": {
        "api_url": "http://localhost:3000",
        "cookie": "",
        "twocaptcha_key": "",
        "provider": "local",
    },
    "gemini": {
        "api_key": "",
        "model": "gemini-3.1-flash-image-preview",
        "fallback_model": "gemini-3-pro-image-preview",
    },
    "render": {
        "resolution": "1920x1080",
        "default_fade": 2,
        "subtitle_font": "",
    },
    "upload": {
        "default_privacy": "private",
    },
}

# 환경변수 → config 매핑
ENV_MAP = {
    "SONGMAKER_YOUTUBE_API_KEY": ("youtube", "api_key"),
    "SONGMAKER_YOUTUBE_CLIENT_ID": ("youtube", "client_id"),
    "SONGMAKER_YOUTUBE_CLIENT_SECRET": ("youtube", "client_secret"),
    "SONGMAKER_YOUTUBE_REGION": ("youtube", "default_region"),
    "SONGMAKER_GEMINI_API_KEY": ("gemini", "api_key"),
    "SONGMAKER_GEMINI_MODEL": ("gemini", "model"),
    "SONGMAKER_SUNO_API_URL": ("suno", "api_url"),
    "SONGMAKER_SUNO_COOKIE": ("suno", "cookie"),
    "SONGMAKER_TWOCAPTCHA_KEY": ("suno", "twocaptcha_key"),
    "SONGMAKER_SUNO_PROVIDER": ("suno", "provider"),
}


def _deep_merge(base: dict, override: dict) -> dict:
    """base 딕셔너리에 override를 깊은 병합."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config() -> dict:
    """config.toml 로드 + 환경변수 오버라이드. 파일 없으면 기본값 생��."""
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)

    with open(CONFIG_PATH, "rb") as f:
        config = tomllib.load(f)

    config = _deep_merge(DEFAULT_CONFIG, config)

    # 환경변수 오버라이드
    for env_var, (section, key) in ENV_MAP.items():
        value = os.environ.get(env_var)
        if value:
            config.setdefault(section, {})[key] = value

    return config


def save_config(config: dict) -> None:
    """config.toml 저장."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "wb") as f:
        tomli_w.dump(config, f)


def get(config: dict, section: str, key: str, default: str = "") -> str:
    """config에서 값 조회."""
    return config.get(section, {}).get(key, default)


def mask_key(value: str) -> str:
    """API 키를 마스킹하여 표시. 'AIza...xxxx' 형태."""
    if not value or len(value) < 8:
        return "(미설정)" if not value else "****"
    return f"{value[:4]}...{value[-4:]}"
