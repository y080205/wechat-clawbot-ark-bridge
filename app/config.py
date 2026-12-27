"""配置加载：优先读环境变量，其次读项目根目录 .env。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_DIR = ROOT / "data"


class SettingsError(ValueError):
    """配置值非法；启动时一次性列出，避免 systemd 每 5 秒崩溃循环。"""


def load_dotenv(path: Path | None = None) -> None:
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # 豆包（火山方舟 Ark，OpenAI 兼容协议）
    ark_api_key: str
    ark_base_url: str
    ark_model: str
    ark_vision_model: str
    cdn_base: str
    ark_system_prompt: str
    user_nickname: str
    ark_temperature: float
    ark_thinking: str
    ark_thinking_chars: int
    ark_afp_coef: float
    # 飞书自定义机器人
    feishu_webhook: str
    feishu_secret: str
    feishu_prefix: str
    # 运行参数
    state_dir: Path
    history_turns: int
    reply_max_chars: int
    reply_max_bubbles: int
    poll_timeout: int
    api_timeout: int
    ark_timeout: float
    time_zone: str
    mock: bool
    allow_users: tuple[str, ...]


def _load_system_prompt(default: str) -> str:
    """优先读人格提示词文件，方便不改代码调语气。"""
    inline = os.environ.get("ARK_SYSTEM_PROMPT", "").strip()
    if inline:
        return inline
    raw_path = os.environ.get("ARK_SYSTEM_PROMPT_FILE", "prompts/persona.txt").strip()
    if raw_path:
        path = Path(raw_path)
        if not path.is_absolute():
            path = ROOT / raw_path
        try:
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
        except FileNotFoundError:
            pass
    return default


_DEFAULT_PROMPT = (
    "你是在微信里跟用户聊天的朋友。说话口语、简短，通常一到三句，"
    "不用 Markdown、不列点、不写小标题，别用客服腔。"
)


def _number(
    errors: list[str],
    name: str,
    raw: str | None,
    default: float,
    kind: type[float],
    lo: float,
    hi: float,
) -> float:
    if raw is None:
        return default
    try:
        value = kind(raw)
    except ValueError:
        errors.append(f"{name} 不是合法数字")
        return default
    if not lo <= value <= hi:
        errors.append(f"{name} 应在 {lo} 到 {hi} 之间")
        return default
    return value


def get_settings() -> Settings:
    load_dotenv()
    errors: list[str] = []
    raw_state_dir = os.environ.get("STATE_DIR") or str(DEFAULT_STATE_DIR)
    state_dir = Path(raw_state_dir).expanduser()
    if not state_dir.is_absolute():
        state_dir = ROOT / state_dir
    state_dir = state_dir.resolve()
    allow = tuple(
        item.strip()
        for item in os.environ.get("ALLOW_USER_IDS", "").split(",")
        if item.strip()
    )

    ark_temperature = _number(
        errors, "ARK_TEMPERATURE", os.environ.get("ARK_TEMPERATURE"), 0.6, float, 0.0, 2.0
    )
    ark_thinking_chars = _number(
        errors, "ARK_THINKING_CHARS", os.environ.get("ARK_THINKING_CHARS"), 200, int, 10, 2000
    )
    ark_afp_coef = _number(
        errors, "ARK_AFP_COEF", os.environ.get("ARK_AFP_COEF"), 2.0, float, 0.0, 10.0
    )
    history_turns = _number(
        errors, "HISTORY_TURNS", os.environ.get("HISTORY_TURNS"), 6, int, 1, 20
    )
    reply_max_chars = _number(
        errors, "REPLY_MAX_CHARS", os.environ.get("REPLY_MAX_CHARS"), 600, int, 100, 2000
    )
    reply_max_bubbles = _number(
        errors, "REPLY_MAX_BUBBLES", os.environ.get("REPLY_MAX_BUBBLES"), 3, int, 1, 10
    )
    poll_timeout = _number(
        errors, "POLL_TIMEOUT", os.environ.get("POLL_TIMEOUT"), 35, int, 1, 120
    )
    api_timeout = _number(
        errors, "API_TIMEOUT", os.environ.get("API_TIMEOUT"), 15, int, 1, 60
    )
    ark_timeout = _number(
        errors, "ARK_TIMEOUT", os.environ.get("ARK_TIMEOUT"), 60.0, float, 5.0, 300.0
    )

    thinking = os.environ.get("ARK_THINKING", "auto").strip().lower()
    if thinking not in {"auto", "on", "off", "true", "false", "0", "1", "enabled", "disabled"}:
        errors.append("ARK_THINKING 只能是 auto/on/off")

    if errors:
        raise SettingsError("；".join(errors))

    return Settings(
        ark_api_key=os.environ.get("ARK_API_KEY", "").strip(),
        ark_base_url=os.environ.get(
            "ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"
        ).rstrip("/"),
        ark_model=os.environ.get("ARK_MODEL", "doubao-seed-2-2-turbo-261215").strip(),
        ark_vision_model=(
            os.environ.get("ARK_VISION_MODEL", "").strip()
            or os.environ.get("ARK_MODEL", "doubao-seed-2-2-turbo-261215").strip()
        ),
        cdn_base=os.environ.get(
            "WECHAT_CDN_BASE", "https://novac2c.cdn.weixin.qq.com/c2c"
        ).strip(),
        ark_system_prompt=_load_system_prompt(_DEFAULT_PROMPT),
        user_nickname=os.environ.get("USER_NICKNAME", "用户").strip() or "用户",
        ark_temperature=ark_temperature,
        ark_thinking=thinking,
        ark_thinking_chars=int(ark_thinking_chars),
        ark_afp_coef=ark_afp_coef,
        feishu_webhook=os.environ.get("FEISHU_WEBHOOK", "").strip(),
        feishu_secret=os.environ.get("FEISHU_SECRET", "").strip(),
        feishu_prefix=os.environ.get("FEISHU_PREFIX", "/fs").strip() or "/fs",
        state_dir=state_dir,
        history_turns=int(history_turns),
        reply_max_chars=int(reply_max_chars),
        reply_max_bubbles=int(reply_max_bubbles),
        poll_timeout=int(poll_timeout),
        api_timeout=int(api_timeout),
        ark_timeout=ark_timeout,
        time_zone=os.environ.get("TIME_ZONE", "Asia/Shanghai").strip() or "Asia/Shanghai",
        mock=_bool("MOCK", False),
        allow_users=allow,
    )
