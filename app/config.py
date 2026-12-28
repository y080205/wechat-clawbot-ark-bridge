"""配置加载：优先级 覆盖文件 > 环境变量 > 项目根目录 .env。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .store import read_json, write_json

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_DIR = ROOT / "data"

# Web 控制台可通过覆盖文件修改的配置键白名单。
# 不在清单内的键（如 STATE_DIR、PATH、部署路径）不允许从 Web 改写。
WEB_OVERRIDE_KEYS = frozenset({
    "ARK_API_KEY", "ARK_BASE_URL", "ARK_MODEL", "ARK_VISION_MODEL",
    "ARK_TEMPERATURE", "ARK_THINKING", "ARK_THINKING_CHARS", "ARK_AFP_COEF",
    "HISTORY_TURNS", "REPLY_MAX_CHARS", "REPLY_MAX_BUBBLES", "TIME_ZONE",
    "USER_NICKNAME", "FEISHU_WEBHOOK", "FEISHU_SECRET", "FEISHU_PREFIX",
    "ALLOW_USER_IDS",
})

# 覆盖文件落在状态目录，已被 .gitignore 排除，不进公开仓库。
WEB_OVERRIDE_FILE = "web_overrides.json"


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


def _bool(raw: str | None, default: bool = False) -> bool:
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
    web_host: str = "127.0.0.1"
    web_port: int = 8080
    web_user: str = "admin"
    web_password: str = ""
    # 对外访问地址（二维码/绑定下发使用）；留空时回退 web_host。
    public_host: str = ""
    # 设备上报接口（独立端口，令牌鉴权）与自签 TLS 证书路径。
    report_token: str = ""
    report_port: int = 8081
    tls_cert: str = ""
    tls_key: str = ""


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


def load_overrides(state_dir: Path) -> dict[str, str]:
    """读取 Web 覆盖文件；只保留白名单键，值统一转成字符串。"""
    raw = read_json(state_dir / WEB_OVERRIDE_FILE, {})
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): str(value)
        for key, value in raw.items()
        if str(key) in WEB_OVERRIDE_KEYS and value is not None
    }


def save_overrides(state_dir: Path, updates: dict[str, str]) -> dict[str, str]:
    """把 Web 修改写入覆盖文件；空值表示移除该覆盖、回退到环境基线。"""
    current = load_overrides(state_dir)
    for key, value in updates.items():
        if key not in WEB_OVERRIDE_KEYS:
            continue
        value = (value or "").strip()
        if value == "":
            current.pop(key, None)
        else:
            current[key] = value
    write_json(state_dir / WEB_OVERRIDE_FILE, current)
    return current


def _effective_env(state_dir: Path) -> dict[str, str]:
    """环境变量为基线，Web 覆盖文件中的非空值优先。"""
    effective = dict(os.environ)
    for key, value in load_overrides(state_dir).items():
        if value != "":
            effective[key] = value
    return effective


def get_settings() -> Settings:
    load_dotenv()
    errors: list[str] = []
    raw_state_dir = os.environ.get("STATE_DIR") or str(DEFAULT_STATE_DIR)
    state_dir = Path(raw_state_dir).expanduser()
    if not state_dir.is_absolute():
        state_dir = ROOT / state_dir
    state_dir = state_dir.resolve()
    env = _effective_env(state_dir)
    allow = tuple(
        item.strip()
        for item in env.get("ALLOW_USER_IDS", "").split(",")
        if item.strip()
    )

    ark_temperature = _number(
        errors, "ARK_TEMPERATURE", env.get("ARK_TEMPERATURE"), 0.6, float, 0.0, 2.0
    )
    ark_thinking_chars = _number(
        errors, "ARK_THINKING_CHARS", env.get("ARK_THINKING_CHARS"), 200, int, 10, 2000
    )
    ark_afp_coef = _number(
        errors, "ARK_AFP_COEF", env.get("ARK_AFP_COEF"), 2.0, float, 0.0, 10.0
    )
    history_turns = _number(
        errors, "HISTORY_TURNS", env.get("HISTORY_TURNS"), 6, int, 1, 20
    )
    reply_max_chars = _number(
        errors, "REPLY_MAX_CHARS", env.get("REPLY_MAX_CHARS"), 600, int, 100, 2000
    )
    reply_max_bubbles = _number(
        errors, "REPLY_MAX_BUBBLES", env.get("REPLY_MAX_BUBBLES"), 3, int, 1, 10
    )
    poll_timeout = _number(
        errors, "POLL_TIMEOUT", env.get("POLL_TIMEOUT"), 35, int, 1, 120
    )
    api_timeout = _number(
        errors, "API_TIMEOUT", env.get("API_TIMEOUT"), 15, int, 1, 60
    )
    ark_timeout = _number(
        errors, "ARK_TIMEOUT", env.get("ARK_TIMEOUT"), 60.0, float, 5.0, 300.0
    )
    web_port = _number(
        errors, "WEB_PORT", env.get("WEB_PORT"), 8080, int, 1, 65535
    )
    report_port = _number(
        errors, "REPORT_PORT", env.get("REPORT_PORT"), 8081, int, 1, 65535
    )

    thinking = env.get("ARK_THINKING", "auto").strip().lower()
    if thinking not in {"auto", "on", "off", "true", "false", "0", "1", "enabled", "disabled"}:
        errors.append("ARK_THINKING 只能是 auto/on/off")

    if errors:
        raise SettingsError("；".join(errors))

    return Settings(
        ark_api_key=env.get("ARK_API_KEY", "").strip(),
        ark_base_url=env.get(
            "ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"
        ).rstrip("/"),
        ark_model=env.get("ARK_MODEL", "doubao-seed-2-2-turbo-261215").strip(),
        ark_vision_model=(
            env.get("ARK_VISION_MODEL", "").strip()
            or env.get("ARK_MODEL", "doubao-seed-2-2-turbo-261215").strip()
        ),
        cdn_base=env.get(
            "WECHAT_CDN_BASE", "https://novac2c.cdn.weixin.qq.com/c2c"
        ).strip(),
        ark_system_prompt=_load_system_prompt(_DEFAULT_PROMPT),
        user_nickname=env.get("USER_NICKNAME", "用户").strip() or "用户",
        ark_temperature=ark_temperature,
        ark_thinking=thinking,
        ark_thinking_chars=int(ark_thinking_chars),
        ark_afp_coef=ark_afp_coef,
        feishu_webhook=env.get("FEISHU_WEBHOOK", "").strip(),
        feishu_secret=env.get("FEISHU_SECRET", "").strip(),
        feishu_prefix=env.get("FEISHU_PREFIX", "/fs").strip() or "/fs",
        state_dir=state_dir,
        history_turns=int(history_turns),
        reply_max_chars=int(reply_max_chars),
        reply_max_bubbles=int(reply_max_bubbles),
        poll_timeout=int(poll_timeout),
        api_timeout=int(api_timeout),
        ark_timeout=ark_timeout,
        time_zone=env.get("TIME_ZONE", "Asia/Shanghai").strip() or "Asia/Shanghai",
        mock=_bool(env.get("MOCK"), False),
        allow_users=allow,
        web_host=os.environ.get("WEB_HOST", "127.0.0.1").strip() or "127.0.0.1",
        web_port=int(web_port),
        web_user=os.environ.get("WEB_USER", "admin").strip() or "admin",
        web_password=os.environ.get("WEB_PASSWORD", "").strip(),
        public_host=os.environ.get("PUBLIC_HOST", "").strip(),
        report_token=env.get("REPORT_TOKEN", "").strip(),
        report_port=int(report_port),
        tls_cert=env.get("TLS_CERT", "").strip(),
        tls_key=env.get("TLS_KEY", "").strip(),
    )
