# -*- coding: utf-8 -*-

import os
import time
from pathlib import Path

import requests

from config import save_config
from paths import get_directory
from downloader import download_file
from models_cli import CATALOG_URL, DOWNLOAD_URL, _fetch_catalog, _check_download


def setup_voice_model(config: dict) -> dict:
    """Asistente de primer inicio para configurar el modelo de voz."""
    print("Bienvenido a Hiapp TTS, vamos a configurar el modelo de voz.")
    print("=" * 60)
    time.sleep(2)

    MODELS_DIR = get_directory()

    model_size = 0
    meta_data = None
    model_name = None
    model_hash = None

    model_file_path = None

    # 1(a). Buscar si ya hay metadatos de una descarga anterior
    meta_files = [
        f for f in os.listdir(MODELS_DIR) if f.lower().endswith(".meta")
    ]
    if meta_files:
        # Si hay varios:
        # Elegir el más reciente por fecha de modificación
        meta_files.sort(
            key=lambda f: os.path.getmtime(MODELS_DIR / f),
            reverse=True,
        )
        chosen = meta_files[0]

        # Limpiar los demás (huérfanos)
        for extra in meta_files[1:]:
            (MODELS_DIR / extra).unlink(missing_ok=True)

        # Declarar model_name
        #
        model_name = chosen.split(".onnx")[0]  # .meta

        # Obtener los metadatos locales.
        # Para crear el file_path al archivo de metadatos,
        # pasar el nombre como url
        meta_data = download_file(
            model_name + ".onnx",
            MODELS_DIR, get_meta_only=True)

        if meta_data:
            model_hash = meta_data.get("md5")
            model_size = meta_data.get("total_size", 0)
        else:
            # Si falló la lectura del meta local, forzamos
            # la descarga desde el servidor
            meta_files = [] 
            model_name = None

    # 1(b). Obtener metadatos del servidor
    if not meta_data:

        # Bucle para obtener los metadatos.
        # Buscar los modelos en la lista de huggingface.co
        print("⏳", "Obteniendo datos del servidor...")
        while True:
            try:
                # catalog
                models = _fetch_catalog()

                # Filtrar por calidad de tipos "medium" y "high"
                langs = {}
                for model_data in models.values():
                    _key = model_data["key"]
                    _name = model_data["name"]
                    _code = model_data["language"]["code"]

                    if model_data.get("quality") in ("medium", "high"):
                        lang_code_model = _code

                        # Verificar diccionario ántes en cada model_data
                        if _code not in langs:
                            langs[_code] = {}

                        # Guardar los datos bajo su clave original
                        langs[_code][_key] = model_data

                # Lista simplificada
                lang_list = sorted(langs.keys())

            except Exception as e:
                print(f"\n⚠️  No se pudo obtener la lista de modelos: {e}\n")
                retry = input(
                    "¿Intentar de nuevo? [s/N] [s]: ").strip().lower() or "s"
                if retry != "s":
                    return None

            # Metadatos obtenidos
            # print("✅", "Hecho!")
            break
        # Fin del primer bucle.

    # 2. Obtener idioma
    if not model_name:
        # Se obtuvo la lista de modelos desde el servidor, se guardó
        # en langs y lang_list, pero no se ha elegido un nombre.
        #
        # Bucle para mostrar la lista de modelos.
        # Mostrar y preguntar al usuario cuál descargar
        print("\nIdiomas disponibles:\n")
        for i, lang in enumerate(lang_list, 1):
            print(f"  {i:2}. {lang}")

        lang_code = None
        while True:
            if not lang_code:
                lang = input(
                    "\nElige un idioma (número o código) [es_MX]: ").strip() or "es_MX"

                if lang in langs:
                    lang_code = lang

                # Si elige un número, obtener el código
                elif lang.isdigit():
                    if 1 <= int(lang) <= len(lang_list):
                        lang_code = lang_list[int(lang) - 1]
                    else:
                        # Número incorrecto
                        print(f"El número {lang} no está en la lista, inténtalo otra vez.")
                        continue
                else:
                    # Lenguaje incorrecto
                    print(f"El lenguaje {lang} no está en la lista, inténtalo otra vez.")
                    continue

                # Filtrar por idioma
                models_with_lang_code = langs.get(lang_code)

            # El lang_code se ha declarado.
            #
            # Por cada idioma puede haber varios modelos
            models_count = len(models_with_lang_code)
            if models_count > 1:
                print(f"Existen varios modelos para el idioma {lang_code}, elige uno:")
                for i, m in enumerate(models_with_lang_code.values(), 1):
                    # Buscamos la clave en el diccionario 'files' que termine en '.onnx'
                    _path = next(
                        (k for k in m["files"].keys() if k.endswith(".onnx")
                        ),
                        None)
                    size_bytes = m['files'][_path]['size_bytes']
                    print(
                        f"{i:2}. Nombre {m['name'].capitalize()};",
                        f"calidad {m['quality']}",
                        f"{size_bytes} Bytes")

                chosen = int(input(
                    "Elige aquí [1]: ").strip()) or 1
                if 1 <= chosen <= models_count:
                    pass
                else:
                    # Número incorrecto
                    print(f"El número {chosen} no está en la lista, inténtalo otra vez.")
                    continue
            else:
                # Si hay un solo modelo, elegirlo
                chosen = 1

            # Seleccionar modelo ajustando al índice real
            model = list(models_with_lang_code.values())[chosen - 1]

            # Enlace relativo al archivo remoto
            # Buscamos la clave en el diccionario 'files' que termine en '.onnx'
            model_file_path = next(
                (k for k in model.get("files").keys() if k.endswith(".onnx")
                ),
                None)

            # Declarar model_name
            model_name = model["key"]
            model_hash = model["files"][
                model_file_path]["md5_digest"]
            model_size = model["files"][
                model_file_path]["size_bytes"]

            # Nombre seleccionado
            print("✅", "Hecho!")
            break
        # Fin del segundo bucle.

        # Guardar el código de lenguaje para no pedirlo si se retoma una descarga
        parts = lang_code.split("_")
        config["lang"] = parts[0]
        config["lang_region"] = parts[1] if len(parts) > 1 else ""
        save_config(config)

    else:
        # El nombre del modelo ya estaba guardado.
        # Código de lenguaje con guión bajo si hay region
        lang_code = config["lang"] + ("_" + config["lang_region"] if config.get("lang_region") else "")

    # 3. Definir rutas
    print(f"\n⏳ Preparando enlace para modelo '{lang_code}'...")
    time.sleep(2)
    model_path = MODELS_DIR / f"{model_name}.onnx"

    if meta_files:
        urls = [
            meta_data.get("url"),
            meta_data.get("url") + ".json"]
        new_meta = {}
    else:
        # La función de descarga guarda la url
        # en el archivo de metadatos
        urls = [
            f"{DOWNLOAD_URL}/{model_file_path}",
            f"{DOWNLOAD_URL}/{model_file_path}.json"]
        new_meta = {"md5": model_hash}

    while True:
        # 4. Descargar (reanudable en el bucle)
        print(f"\n📥 Descargando modelo '{model_name}'...")
        time.sleep(2)
        try:
            for url in urls:
                download_file(
                    url, MODELS_DIR, add_meta=new_meta)
        except KeyboardInterrupt:
            # El usuario detuvo la descarga
            return None
        except Exception as e:
            print(f"❌ Error: {e}")
            retry = input("¿Intentar descarga de nuevo? [s/N] [s]: ").strip().lower() or "s"
            if retry != "s":
                return None

            # Luego del error desea reintentar
            continue

        print("✅", "Hecho!")
        break
    # Fin del tercer bucle.

    # 5. Verificar integridad y limpiar
    if _check_download(model_path, model_hash, model_size) is None:
        return None

    # 6. Guardar el nombre del modelo de TTS
    config["tts_model_name"] = model_name
    save_config(config)

    # 7. Informar al usuario
    print(f"\n✅ Modelo listo en {model_path}")
    return config
