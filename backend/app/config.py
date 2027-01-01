"""Settings, all read from environment variables so nothing secret lives in code."""
import os
from pathlib import Path


def _load(path: Path) -> None:
    """Read KEY=value lines from .env. Real environment variables win."""
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, eq, value = line.partition("=")
            if eq and not key.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


if os.getenv("READ_ENV_FILE", "1") == "1":
    _load(Path(__file__).parents[2] / ".env")

# SQLite needs no setup. Docker Compose sets this to Postgres.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///kaamflow.db")

# Any provider that speaks the OpenAI chat format works (Groq, OpenAI, a local server).
# With no key, KaamFlow uses its own small model, which runs on this computer.
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "")

# Set to 1 when the site is served over https, so the sign-in cookie is never sent in the clear.
HTTPS = os.getenv("HTTPS", "0") == "1"

# Shows "try it" buttons that sign in to sample accounts with no password. Turn off for real use.
DEMO_LOGIN = os.getenv("DEMO_LOGIN", "1") == "1"

# Your own manager account. Once a manager with a password exists, the sample manager can only look.
MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "admin").strip().lower()
MANAGER_NAME = os.getenv("MANAGER_NAME", "Manager").strip()
MANAGER_PASSWORD = os.getenv("MANAGER_PASSWORD", "")

# Lets anyone create a customer account.
SIGN_UP = os.getenv("SIGN_UP", "1") == "1"

# Seconds the pretend bank takes, so the tracking screen has something to show.
BANK_DELAY = float(os.getenv("BANK_DELAY", "2"))
STEP_DELAY = float(os.getenv("STEP_DELAY", "0.6"))

# Below this, KaamFlow says it is not sure what a message means.
# Chosen on practice reviews with evals/threshold.py, before scoring the test reviews.
SURE = 0.7

# How long a manager has before a request counts as late.
DECISION_MINUTES = 30

# Testing only: kill the process at this point, to prove recovery works.
CRASH_AT = os.getenv("KAAMFLOW_CRASH_AT", "")
