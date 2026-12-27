import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv(BASE_DIR / ".env")


_IS_VERCEL = os.getenv("VERCEL") == "1"
_IS_VERCEL_PROD = os.getenv("VERCEL_ENV", "").lower() == "production"
_DEFAULT_DATA_DIR = Path("/tmp") if _IS_VERCEL else BASE_DIR
_RAW_ENV = os.getenv("TEXLINK_ENV", "production" if _IS_VERCEL_PROD else "development").strip().lower()


class Settings:
    ENV: str = _RAW_ENV
    DB_PATH: str = os.getenv("TEXLINK_DB_PATH", str(_DEFAULT_DATA_DIR / "texlink.db"))
    SECRET_KEY: str = os.getenv("TEXLINK_SECRET_KEY") or secrets.token_hex(32)
    TOKEN_EXPIRE_MINUTES: int = int(os.getenv("TEXLINK_TOKEN_EXPIRE_MINUTES", "1440"))
    PLATFORM_FEE_RATE: float = float(os.getenv("TEXLINK_PLATFORM_FEE_RATE", "0.025"))
    DEFAULT_AFFILIATE_RATE: float = float(os.getenv("TEXLINK_DEFAULT_AFFILIATE_RATE", "0.03"))
    CURRENCY: str = os.getenv("TEXLINK_CURRENCY", "EGP")
    HOST: str = os.getenv("TEXLINK_HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT") or os.getenv("TEXLINK_PORT", "8000"))
    ALLOWED_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv("TEXLINK_ALLOWED_ORIGINS", "*").split(",")
        if o.strip()
    ]
    ALLOWED_ORIGIN_REGEX: str = os.getenv("TEXLINK_ALLOWED_ORIGIN_REGEX", "").strip()
    ALLOW_HF_IFRAME: bool = os.getenv("TEXLINK_ALLOW_HF_IFRAME", "false").lower() == "true"
    AUTO_SEED: bool = (
        False if _RAW_ENV == "production"
        else os.getenv("TEXLINK_AUTO_SEED", "true").lower() == "true"
    )
    UPLOAD_DIR: Path = Path(os.getenv("TEXLINK_UPLOAD_DIR", str(_DEFAULT_DATA_DIR / ("texlink_uploads" if _IS_VERCEL else "uploads"))))
    BACKUP_DIR: Path = Path(os.getenv("TEXLINK_BACKUP_DIR", str(_DEFAULT_DATA_DIR / ("texlink_backups" if _IS_VERCEL else "backups"))))
    MAX_UPLOAD_BYTES: int = int(os.getenv("TEXLINK_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    DEBUG_RETURN_AUTH_TOKENS: bool = (
        False if (_RAW_ENV == "production" or _IS_VERCEL or _IS_VERCEL_PROD)
        else (os.getenv("TEXLINK_DEBUG_RETURN_TOKENS", "false").lower() == "true")
    )
    RATE_LIMIT_ENABLED: bool = os.getenv("TEXLINK_RATE_LIMIT_ENABLED", "true").lower() == "true"
    MASTER_ADMIN_EMAIL: str = os.getenv("TEXLINK_MASTER_ADMIN_EMAIL", "texlink108@gmail.com").strip().lower()

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production" or os.getenv("VERCEL_ENV", "").lower() == "production"


settings = Settings()
