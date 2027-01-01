"""Checks the language model connection. Run: python -m app.check_ai"""
import httpx

from . import config, reader

if not config.LLM_API_KEY:
    raise SystemExit("No key yet. Put LLM_API_KEY in the .env file, then run this again.")
try:
    if not config.LLM_MODEL:
        r = httpx.get(f"{config.LLM_BASE_URL}/models", headers={"Authorization": f"Bearer {config.LLM_API_KEY}"}, timeout=15)
        r.raise_for_status()
        print("The key works. Choose one of these for LLM_MODEL in .env:\n")
        print("\n".join(sorted("  " + m["id"] for m in r.json()["data"])))
    else:
        text = "Bhai kurta phata hua nikla, paisa wapas karo"
        print("Message:", text, "\nAnswer: ", reader.by_llm(text))
        print("\nIt works. Restart KaamFlow to use it, or run: python -m evals.run")
except httpx.HTTPStatusError as e:
    why = {401: "The key was refused. Copy it again.", 404: "That model or address does not exist. Clear LLM_MODEL and run this again to list models.", 429: "You have reached the provider's limit. Wait and try again."}
    raise SystemExit(why.get(e.response.status_code, f"The provider answered with error {e.response.status_code}: {e.response.text[:200]}"))
except httpx.HTTPError as e:
    raise SystemExit(f"Could not reach {config.LLM_BASE_URL}: {e}")
except (ValueError, KeyError, IndexError, TypeError):
    raise SystemExit("The model answered, but not in the format we need. Try another model.")
