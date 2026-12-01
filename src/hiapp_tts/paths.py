"""
Utilidades de rutas para hiapp-tts.

Toda la información necesaria viene desde `~/.hiapp` de Hiapp.
Este módulo no importa nada del paquete hiapp.
"""

from pathlib import Path

from config import load_config


def get_directory() -> Path:
    """
    Devuelve el directorio de datos configurado, creándolo si no existe.

    Lee la config fresca en cada llamada, por si el usuario la cambió
    con `hiapp-config` mientras Hiapp está corriendo.
    """
    config = load_config()

    # ~/.hiapp/models/tts/
    models_path = Path(config.get("models_dir")) / "tts"

    # Crear la carpeta si no existe
    models_path.mkdir(parents=True, exist_ok=True)
    return models_path
