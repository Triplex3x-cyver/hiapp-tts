import json
from pathlib import Path

# Rutas base (fijas)
HIAPP_DIR = Path.home() / ".hiapp"
CONFIG_FILE = HIAPP_DIR / "config.json"


def load_config() -> dict:
    """Carga la configuración aplicando esta prioridad:
        1. Valores del archivo ~/.hiapp/config.json (si existe).
        2. Valores por defecto.

    Solo se cargan las claves:
    - models_dir
    - lang
    """
    result = {
        "models_dir": str(HIAPP_DIR / "models"),
        "lang": "es"
    }

    # Cargar del archivo json
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)

            result["models_dir"] = saved.get("models_dir", result["models_dir"])
            result["lang"] = saved.get("lang", result["lang"])
        except (json.JSONDecodeError, OSError):
            pass  # Usar valores por defecto

    return result


def save_config(config: dict):
    """Guarda la configuración en ~/.hiapp/config.json."""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
