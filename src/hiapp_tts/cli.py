import sys
import argparse

from .core import tts  # (hablar)
from .paths import get_directory
from .models_cli import list_models
from .downloader import download_file

# ~/.hiapp/models/tts/
_MODELS_DIR = get_directory()


def main():
    parser = argparse.ArgumentParser(description="Hiapp TTS - Sintetizador de voz")
    parser.add_argument("text", type=str, help="El texto que Hiapp debe decir")
    parser.add_argument("-m", "--model", type=str, default="es_MX-claude-high", help="Nombre del modelo")

    args = parser.parse_args()

    # Verificar si es la primera ejecución (no hay modelo)
    models_dir = get_directory()
    onnx_path = models_dir / f"{args.model}.onnx"

    if not onnx_path.exists():
        print("🤖 ¡Bienvenido a hiapp-tts!")
        print(f"El modelo '{args.model}' no está descargado.")
        print("Se descargará ahora automáticamente desde Hugging Face.")
        # Aquí podrías añadir un input() para pedir permiso, pero con el CLI es implícito.

    try:
        tts(args.text, args.model)
    except KeyboardInterrupt:
        print("\n⏹️ Reproducción cancelada.")
        sys.exit(0)


if __name__ == "__main__":
    main()
