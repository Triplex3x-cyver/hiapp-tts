"""
Orquestador principal de hiapp-tts.

Este módulo arranca el subsistema y lo mantiene corriendo
hasta que el usuario interrumpe con Ctrl+C,
o recibe una señal del proceso principal.

Flujo:
    1. Carga la configuración.
    2. Si no hay modelo de tts configurado, lanza el asistente de primer inicio.
    3. Levanta Piper en un hilo daemon (el servicio siempre está activo).
    4. Levanta la entrada de texto en el hilo principal (bloquea hasta Ctrl+C).
    5. Cierre limpio con signal.
"""

import os
import sys
import time
import threading

from config import load_config  #.
# from .i18n import translate
# Parche temporal
def translate(text, lang=""):
    return text

# Importar las funciones del CLI de tts
from models_cli import list_models, download_model, remove_model


def _start_server_thread(config):
    """
    Levanta el TTS en un hilo daemon
    y devuelve el hilo.
    """
    # from .server.app import serve (para el futuro)
    # from .server.app import _configure_logging

    # Silenciar el banner antes de crear la app
    # _configure_logging()

    def run():
        # serve(app, host=host, port=port, threads=8)
        app.run(host=host, port=port, threaded=True, use_reloader=False)

    thread = threading.Thread(target=run, name="hiapp-tts", daemon=True)
    thread.start()
    return thread


def init():
    """ Punto de entrada para el comando 'hiapp-tts' de la consola
    """
    # --- Manejo de comandos CLI (hiapp-tts download, list, remove) -----------
    if len(sys.argv) > 1:
        command = sys.argv[1]

        if command == "--list":
            list_models()
            sys.exit(0)

        elif command == "--download":
            if len(sys.argv) < 3:
                print("❌ Falta el nombre de archivo Uso: hiapp-tts --download <nombre>")
                sys.exit(1)
            download_model(sys.argv[2])
            sys.exit(0)

        elif command == "--remove":
            if len(sys.argv) < 3:
                print("❌ Falta el nombre del add-on. Uso: hiapp-tts remove <nombre>")
                sys.exit(1)
            remove_model(sys.argv[2])
            sys.exit(0)

        else:
            print(f"❌ Comando desconocido: '{command}'")
            print("   Comandos disponibles: download, list, remove")
            sys.exit(1)
    # Si no hay argumentos, arrancar el asistente normal

    # --- 2. Configuración -----------
    config = load_config()
    lang = config.get("lang")

    # --- 3. Asistente de primer inicio -----------
    if not config.get("tts_model_name"):
        # Importación diferida: solo se carga si hace falta
        from assistant import setup_voice_model  #.

        config = setup_voice_model(config)
        if not config:
            print(translate("goodbye", lang=lang or "es"))
            sys.exit(1)

        lang = config.get("lang")
    exit()

    # --- 4. Datos de red para el usuario -----------
    # lan_ip = get_lan_ip()
    # port = config.get("port", 5000)
    # _print_server_urls(lan_ip, port, lang)  # No afecta a check_status en voice/controller.py

    # --- 5. Levantar servidor Flask (hilo daemon) -----------
    _start_server_thread(config)

    # --- 6. Levantar asistente de voz (hilo principal) -----------
    # from .voice.controller import VoiceAssistant

    # assistant = VoiceAssistant()
    try:
        assistant.start_listening()  # bloquea hasta Ctrl+C
    except KeyboardInterrupt:
        print()
        print(translate("goodbye", lang=lang))
        assistant.stop()          # marca is_listening=False
        time.sleep(0.5)           # deja al hilo de audio cerrar su stream

        # os._exit(0) evita que portaudio/atexit cuelguen el proceso
        os._exit(0)


if __name__ == "__main__":
    init()
