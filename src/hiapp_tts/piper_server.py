#!/usr/bin/env python3

import os
import json
import wave
import socket
import logging
import argparse
import tempfile
import subprocess
from pathlib import Path

_FILE = Path(__file__)
_DIR = _FILE.parent
_LOGGER = logging.getLogger(_FILE.stem)


def handle_connection(
    connection: socket.socket, proc: subprocess.Popen, args: argparse.Namespace
) -> None:
    assert proc.stdin is not None
    assert proc.stdout is not None

    with connection, connection.makefile(mode="rwb") as conn_file:
        while True:
            # Cargar datos de entrada
            event_info = json.loads(conn_file.readline())
            event_type = event_info["type"]

            # El servidor es solo para TTS
            if event_type != "synthesize":
                continue

            raw_text = event_info["data"]["text"]
            text = raw_text.strip()

            if args.auto_punctuation and text:
                has_punctuation = False
                for punc_char in args.auto_punctuation:
                    if text[-1] == punc_char:
                        has_punctuation = True
                        break

                if not has_punctuation:
                    text = text + args.auto_punctuation[0].strip()

            _LOGGER.debug("synthesize: raw_text=%s, text='%s'", raw_text, text)

            # Text in, file path out
            print(text, file=proc.stdin, flush=True)
            output_path = proc.stdout.readline().strip()
            _LOGGER.debug(output_path)

            wav_file: wave.Wave_read = wave.open(output_path, "rb")
            with wav_file:
                data = {
                    "rate": wav_file.getframerate(),
                    "width": wav_file.getsampwidth(),
                    "channels": wav_file.getnchannels(),
                }

                # Audio
                audio_bytes = wav_file.readframes(wav_file.getnframes())

                # Enviar cabezeras
                conn_file.write(
                    (
                        json.dumps(
                            {"type": "audio-start", "data": data}, ensure_ascii=False
                        )
                        + "\n"
                    ).encode()
                )
                conn_file.write(
                    (
                        json.dumps(
                            {
                                "type": "audio-chunk",
                                "data": data,  # esto ya se envió, cambiar en cliente
                                "payload_length": len(audio_bytes),
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    ).encode()
                )

                # Enviar audio
                conn_file.write(audio_bytes)

            # Enviar señal de final del trozo
            conn_file.write(
                (json.dumps(
                    {"type": "audio-stop"}, ensure_ascii=False) + "\n"
                ).encode()
            )
            os.unlink(output_path)
            break


def main() -> None:
    """
    Ejemplo de comando:
    hiapp-tts-server model <ruta_modelo> --socketfile <ruta_socket> --debug (opcional, o INFO)
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("model", help="Path to model file (.onnx)")
    parser.add_argument(
        "--socketfile", required=True, help="Path to Unix domain socket file"
    )
    parser.add_argument(
        "--auto-punctuation", default=".?!", help="Automatically add punctuation"
    )
    parser.add_argument("--debug", action="store_true", help="Log DEBUG messages")

    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO)

    # Need to unlink socket if it exists
    try:
        os.unlink(args.socketfile)
    except OSError:
        pass

    try:
        # Crear servidor socket
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(args.socketfile)
        sock.listen()

        with tempfile.TemporaryDirectory() as temp_dir:
            command = [
                str(_DIR / "piper"),
                "--model",
                str(args.model),
                "--output_dir",
                temp_dir,
            ]
            # comando = ["./piper", "-m", str(modelo_onnx), "--output-raw"]
            with subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                # stderr=subprocess.DEVNULL,
                universal_newlines=True,
            ) as proc:
                _LOGGER.info("Ready")

                # Listen for connections
                while True:
                    try:
                        connection, client_address = sock.accept()
                        _LOGGER.debug("Connection from %s", client_address)
                        handle_connection(connection, proc, args)
                    except KeyboardInterrupt:
                        break
                    except Exception:
                        _LOGGER.exception("Error communicating with socket client")
    finally:
        os.unlink(args.socketfile)


# -----------------------------------------------------------------------------

# audio_crudo, _ = proceso.communicate(input=texto.encode("utf-8"))
# sd.play(audio_crudo, samplerate=22050)

if __name__ == "__main__":
    main()
