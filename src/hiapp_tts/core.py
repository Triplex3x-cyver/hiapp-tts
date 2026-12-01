"""Lógica central de síntesis y reproducción de voz con Piper."""
import os
import json
import wave
import hashlib
import subprocess
from pathlib import Path

import numpy as np
import sounddevice as sd

from .paths import get_directory
from .downloader import download_file


# Modelo por defecto
DEFAULT_VOICE = "es_MX-claude-high"
BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
models_dir = get_directory()


def get_model(voice_name: str = DEFAULT_VOICE) -> Path:
    """
    Devuelve la ruta al modelo de síntesis de voz (archivo .onnx).
    Primero comprobar la existencia local del archivo.
    Si no existe, descargar desde Hugging Face:
        - 1. Construir la URL dinámicamente.
        - 2. Descarga el modelo y su JSON.
        - 3. Devuelve la ruta al archivo.
    """
    onnx_path = models_dir / f"{voice_name}.onnx"
    json_path = models_dir / f"{voice_name}.onnx.json"

    if onnx_path.exists() and json_path.exists():
        return onnx_path

    # 1.
    partes = voice_name.split("-")
    idioma_region = partes[0]          # es_MX
    model_name = partes[1]             # claude
    calidad = partes[2]                # high
    lang = idioma_region.split("_")[0] # es

    full_url_base = f"{BASE_URL}/{lang}/{idioma_region}/{model_name}/{calidad}/{voice_name}"

    print(f"⬇️  Descargando modelo de síntesis de voz (TTS) '{voice_name}'...")

    # 2.
    for url, path in [
        (f"{full_url_base}.onnx", onnx_path), 
        (f"{full_url_base}.onnx.json", json_path)
    ]:
        if not path.exists():
            print(f"   -> {path.name}")
            try:
                download_file(url, path)
            except Exception as e:
                print(f"❌ No se pudo descargar el modelo de voz: {e}")

    return onnx_path


def tts(texto: str, voice_name: str = DEFAULT_VOICE):
    """
    Convierte texto a voz (con caché para frases rápidas).
    """
    # 1. Asegurar que el modelo esté descargado
    onnx_path = get_model(voice_name)
    json_path = str(onnx_path) + ".json"

    # --- 1. Sistema de Caché ---
    # Creamos una carpeta "cache" dentro de models/tts
    cache_dir = models_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Necesario saber si es una respuesta rápida, ya que no
    # todo es cacheable y puede no haber archivos de audio.
    # Opciones:
    # - Lista de frases rápidas.
    # - Longitud máxima del texto.

    # Creamos un hash único basado en el texto + el nombre de la voz
    texto_hash = hashlib.md5(f"{voice_name}_{texto}".encode('utf-8')).hexdigest()
    audio_cache_path = cache_dir / f"{texto_hash}.wav"

    if audio_cache_path.exists():
        # Si el audio ya existe, lo reproducimos al instante
        with wave.open(str(audio_cache_path), 'rb') as wf:
            samplerate = wf.getframerate()
            audio_bytes = wf.readframes(wf.getnframes())

        audio_np = np.frombuffer(audio_bytes, dtype=np.int16)
        sd.play(audio_np, samplerate=samplerate)
        sd.wait()
        return

    # 2. Leer la configuración del modelo para saber la frecuencia de muestreo
    with open(json_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    samplerate = config.get("audio", {}).get("sample_rate", 22050)

    # 3. Configurar variables de entorno para que Piper encuentre espeak
    paquete_dir = Path(__file__).parent
    bin_path = paquete_dir / "bin" / "piper"
    espeak_path = paquete_dir / "data" / "espeak-ng-data"

    env = os.environ.copy()
    env["ESPEAK_DATA_PATH"] = str(espeak_path)
    env["PIPER_VOICE_PATH"] = str(models_dir)

    # 4. Ejecutar Piper en segundo plano
    # aquí hay que detectar si se guarda en cache y
    # en consecuencia el tipo de comando:

    # comando = [str(bin_path), "-m", voice_name, "--output-raw"]
    comando = [str(bin_path), "-m", voice_name, "-f", str(audio_cache_path), "--", texto]

    proceso = subprocess.Popen(
        comando,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env
    )

    # Enviar texto y capturar el audio
    audio_bytes, _ = proceso.communicate(input=texto.encode("utf-8"))

    if not audio_bytes:
        print("❌ Error: Piper no generó audio.")
        return

    # 5. Reproducir el audio (Piper usa 32-bit float según su documentación)
    audio_np = np.frombuffer(audio_bytes, dtype=np.float32)

    # Reproducir y esperar a que termine
    sd.play(audio_np, samplerate=samplerate)
    sd.wait()
