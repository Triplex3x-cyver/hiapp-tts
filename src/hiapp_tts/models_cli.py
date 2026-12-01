"""
CLI para la gestión de modelos, download, list, remove
(descargar, listar, eliminar).
"""

import os
import time
import requests
from hashlib import md5
from pathlib import Path

from config import save_config, load_config
from paths import get_directory
from downloader import download_file
from http_utils import DEFAULT_HEADERS

BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve"
CATALOG_URL = BASE_URL + "/v1.0.0/voices.json"
DOWNLOAD_URL = BASE_URL + "/main"
# Ver core.py

AIHEAVEN_URL = "https://huggingface.co/AIHeaven/piper_unofficial_voices/resolve/main/"
# Ver https://huggingface.co/AIHeaven/piper_unofficial_voices/resolve/main/es/es_MX-gabriela-medium.tar.gz


def _fetch_catalog() -> dict:
    """Descarga el catálogo voices.json desde huggingface."""
    print("📡 Obteniendo catálogo de modelos TTS...")
    try:
        response = requests.get(CATALOG_URL, headers=DEFAULT_HEADERS, timeout=10)
        response.raise_for_status()
        print("✅", "Hecho!")
        return response.json()
    except Exception as e:
        print(f"❌ Error al conectar con el catálogo: {e}")
        raise


def _check_download(model_path, model_hash, model_size):
    """Comprueba la integridad del modelo descargado.
    Args:
        - model_path: Ruta al archivo
        - model_hash: Firma esperada
        - model_size: Tamaño esperado

    Primero se genera un nuevo hash con el archivo,
    si NO concuerda con el esperado, se compara con
    el tamaño.
    Si algo concuerda, retorna True.
    Si nada concuerda, lo elimina y retorna None.
    """
    if model_path.exists():
        model_json_path = model_path.with_suffix(".json")
        passed = False
        #
        # Comparar md5
        if model_hash:
            h = md5()
            with open(model_path, "rb") as fh:
                while chunk := fh.read(8192):  # 8Kb
                    h.update(chunk)
                zip_hash = h.hexdigest()

            if model_hash == zip_hash:
                passed = True
            else:
                err = f"⚠️  Hash inesperado: {zip_hash} ❌ vs {model_hash} ✅ "
        #
        # Comparar tamaño
        else:
            downloaded = model_path.stat().st_size
            if model_size == downloaded:
                passed = True
            else:
                err = f"⚠️  Tamaño inesperado: {downloaded} ❌ vs {model_size} ✅ "
        #
        if passed:
            print("✅ Integridad verificada")
            return True
        else:
            print("❌ El archivo está corrupto")
            print(err)
            model_path.unlink()
            if model_json_path.exists():
                model_json_path.unlink()
            return None
    else:
        print("❌  No se encontró el archivo descargado, es un error raro")
        print(model_path)
        return None


def list_models(auto_print: bool = True):
    """Muestra los modelos descargados actualmente."""
    # ~/.hiapp/models/tts/
    MODELS_DIR = get_directory()
    completed = ""
    incomplete = ""

    for entry in MODELS_DIR.iterdir():
        if entry.is_dir():
            continue
        if str(entry).endswith((".json", ".meta")):
            continue

        # Los modelos Piper requieren su archivo JSON
        # si no está presente, el modelo está incompleto.
        entry_json_path = MODELS_DIR / entry.with_suffix(entry.suffix + ".json")
        if entry_json_path.exists():
            completed += f"\n  - {str(entry).split('/')[-1] or entry}"
        else:
            incomplete += f"\n  - {str(entry).split('/')[-1] or entry}"

    if auto_print:
        if completed:
            print(f"\n🧠 Modelos descargados: {completed}")
        elif incomplete:
            print(f"\nIncompletos: {incomplete}")
        else:
            print("  (Ninguno)")

    return completed + incomplete


def download_model(name: str):
    """Descarga la lista de modelos desde el catálogo.
    Filtrando por 'name' los muestra al usuario.
    Ejecuta la descarga y lo verifica por hash y tamaño.
    Args:
        - name: Nombre completo o nombre clave del modelo.
            (Ejemplo: 'es_MX-claude-high' o 'claude').

    Primero se comprueba si hay rastros del modelo
    localmente.
    1. Se obtiene el contenido del directorio de modelos.

    ¿'name' está presente?:
        [Sí] Se comprueba como archivo, para saber si es:
            (a) '.onnx' y su '.onnx.json',
                informar que ya existe y terminar.
            (b) '.part' y su '.meta',
                retomar la descarga incompleta.
            (c) nombre clave,
                Mostrar la lista con índice numérico.
                Se le indica al usuario elegir o presionar
                'Enter' para obtener desde el servidor.
                Según elección, se comprueba (a) y (b)
                o se busca en el servidor.

        [No] Obtener la lista desde el servidor, filtrando
            los modelos que contengan el idioma y 'name'.

            ¿Hay contenido?:
                [No] Informar/terminar.
                [Sí] ¿Varios modelos?:
                    [Sí] Mostrar la lista al usuario.
                        El usuario elige un número o cancela.

                        ¿Existe ya?:
                            [Sí] Informar/terminar.
                            [No] Se busca una posible descarga incompleta (.meta).
                            ¿Existe?:
                            [Sí] Retomarla.
                            [No] Seleccionar el modelo.

                    [No] Seleccionar el modelo.

    En éste punto, el modelo correcto está seleccionado.
    2. Crear las rutas, preparar metadatos e iniciar la
    descarga del modelo y su '.json'.
    Si se interrumpe la descarga, el '.meta' guardado
    ayudará en la comprobación inicial
    (paso 1 [Sí] (b) o (c)).
    """
    meta_data = None
    model_name = None
    config = load_config()
    MODELS_DIR = get_directory()

    # Obtener el nombre de los archivos, sin rutas
    local_files = [
        f.name for f in MODELS_DIR.iterdir() if f.is_file()]
    local_matches = [
        f for f in local_files if name.lower() in f.lower()]  # o f.name.lower si f en ves de f.name

    if local_matches:
        # Teniendo en cuenta que con un nombre clave
        # hay que mostrar las coincidencias al usuario
        # y actuar según sea descarga completa/incompleta
        # se analiza como primer caso.


        # (a) Nombre clave (coincidencia parcial)
        # Extraemos los nombres base únicos de los archivos locales
        possible_models = set()
        for f in local_matches:
            # En este directorio, todos los archivos tienen la extensión .onnx:
            # (Descargas incompletas .onnx.part,
            # metadatos de las incompletas .onnx.meta,
            # y los ajustes de cada modelo .onnx.json)
            if f.endswith((".json", ".meta")):
                continue

            # Quitamos la extensión y queda el nombre
            base = f.split(".onnx")[0]
            if base:
                possible_models.add(base)

        possible_models = sorted(possible_models)
        if possible_models:
            print("\nSe encontraron coincidencias locales.")
            print("¿Es alguno de estos o no?")
            for i, model in enumerate(possible_models, 1):
                print(f"  {i}. {model}")

            choice = input("\nElige un número, o presiona Enter para buscar en el servidor: ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(possible_models):

                # Normalizar el nombre para comprobar si
                # este modelo seleccionado ya está
                # completo o parcial
                name = possible_models[int(choice) - 1]
            #else:
            #    print("🔍 Buscando en el servidor...")


        # (b) ¿Existe el .onnx y su .json?
        exact_onnx = f"{name}.onnx" if not name.endswith(".onnx") else name
        exact_json = f"{exact_onnx}.json"
        if exact_onnx in local_files and exact_json in local_files:
            print(f"✅ El modelo '{exact_onnx}' ya está descargado y listo.")
            return True


        # (c) ¿Existe un .part y su .meta? (descarga incompleta)
        exact_part = f"{exact_onnx}.part"
        exact_meta = f"{exact_onnx}.meta"
        if exact_part in local_files and exact_meta in local_files:
            print(f"⏳ Se encontró una descarga incompleta para '{exact_onnx}'. Retomando...")
            selected_model_key = exact_onnx

            # ========================================
            # La URL se recuperará del .meta dentro de download_file
            #_resume_download_from_meta(selected_model_key, local_files, MODELS_DIR)
            #return True
            chosen = exact_meta
            # Declarar model_name
            #
            model_name = exact_meta.split(".onnx")[0]
            lang_code = model_name.split("-")[0]

            # Obtener los metadatos locales.
            # Para crear el file_path al archivo de metadatos,
            # pasar el nombre como url
            meta_data = download_file(
                exact_onnx,
                MODELS_DIR, get_meta_only=True)

            if meta_data:
                model_hash = meta_data.get("md5")
                model_size = meta_data.get("total_size", 0)
            else:
                # Si falló la lectura del meta local, forzamos
                # la descarga desde el servidor
                meta_files = [] 
                model_name = None
            # ========================================


    # --- 2. Si no hay selección local válida, buscar en el servidor ---
    if not meta_data:
        while True:
            try:
                catalog = _fetch_catalog()
            except Exception as e:
                print(f"\n⚠️  No se pudo obtener la lista de modelos: {e}\n")
                retry = input(
                    "¿Intentar de nuevo? [s/N] [s]: ").strip().lower() or "s"
                if retry != "s":
                    return
            break

        # Filtrar por "name"
        langs = {}
        for model_data in catalog.values():
            _key = model_data["key"]
            _name = model_data["name"]
            _code = model_data["language"]["code"]

            if name in (_name, _key):
                lang_code_model = _code  #?

                # Verificar diccionario ántes en cada model_data
                if _name not in langs:
                    langs[_name] = {}

                # Guardar los datos bajo su clave original
                langs[_name][_key] = model_data


        # Filtrar por el nombre proporcionado (en la clave del modelo)
        server_matches = {
            key: data for key, data in catalog.items()
            if name.lower() in key.lower()
        }
        
        if not server_matches:
            print(f"❌ No se encontraron modelos que coincidan con '{name}' en el servidor.")
            return False
        
        # ¿Varios modelos?
        if len(server_matches) > 1:
            print("\nSe encontraron varios modelos en el servidor:")
            keys = list(server_matches.keys())
            for i, key in enumerate(keys, 1):
                lang = server_matches[key].get("language", {}).get("code", "N/A")
                quality = server_matches[key].get("quality", "N/A")
                print(f"  {i}. {key} (idioma: {lang}, calidad: {quality})")
            
            choice = input("\nElige un número o presiona Enter para cancelar: ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(keys):
                selected_model_key = keys[int(choice) - 1]
            else:
                print("Descarga cancelada.")
                return False
        else:
            selected_model_key = list(server_matches.keys())[0]
        
        # Verificar si ya existe localmente (por si acaso)
        exact_onnx = f"{selected_model_key}.onnx"
        exact_json = f"{selected_model_key}.onnx.json"
        if exact_onnx in local_files and exact_json in local_files:
            print(f"✅ El modelo '{selected_model_key}' ya está descargado.")
            return True
        
        # Verificar si hay descarga incompleta (.meta)
        exact_part = f"{exact_onnx}.part"
        exact_meta = f"{exact_onnx}.meta"
        if exact_part in local_files and exact_meta in local_files:
            print(f"⏳ Retomando descarga incompleta de '{selected_model_key}'...")
            _resume_download_from_meta(selected_model_key, local_files, MODELS_DIR)
            return True






            #        print(f"\n⚠️ El modelo '{name}' ya está descargado.")
            #print(f"Hay más modelos para el nombre {name}, elige uno por su número:")
            #return


        #model_path = MODELS_DIR / f"{model_name}.onnx"
        #if model_path.exists():
        #    print(f"✅ El archivo ya existe: {model_path}")
        #    return model_path



        meta_data = None
        model_name = None

        meta_files = [
        f for f in os.listdir(MODELS_DIR) if f.lower().endswith(".meta") and name in f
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
            extra_model = extra.replace(".meta", "")
            # Preguntar
            print(f"El archivo {extra} es una descarga incompleta de {extra_model}")
            remove_meta = input(
                    "¿Borrar ambos? [s/N] [n]: ").strip().lower() or "n"
            if remove_meta != "n":
                (MODELS_DIR / extra).unlink(missing_ok=True)
                (MODELS_DIR / extra_model).unlink(missing_ok=True)

        # Declarar model_name
        #
        model_name = chosen.split(".onnx")[0]  # .meta
        lang_code = model_name.split("-")[0]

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

    else:
        while True:
            try:
                catalog = _fetch_catalog()

                # Filtrar por "name"
                langs = {}
                for model_data in catalog.values():
                    _key = model_data["key"]
                    _name = model_data["name"]
                    _code = model_data["language"]["code"]

                    if name in (_name, _key):
                        lang_code_model = _code  #?

                        # Verificar diccionario ántes en cada model_data
                        if _name not in langs:
                            langs[_name] = {}

                        # Guardar los datos bajo su clave original
                        langs[_name][_key] = model_data

            except Exception as e:
                print(f"\n⚠️  No se pudo obtener la lista de modelos: {e}\n")
                retry = input(
                    "¿Intentar de nuevo? [s/N] [s]: ").strip().lower() or "s"
                if retry != "s":
                    return
            break

        if len(langs) > 1:
            print(f"Hay más modelos para el nombre {name}, elige uno por su número:")
            for i, m in enumerate(langs.values(), 1):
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

        target = next((
            m for m in catalog.values() if m["name"] == name or m["key"] == name), None)
        if not target:
            print(f"❌ Modelo '{name}' no encontrado en el catálogo.")
            return

        model_file_path = next(
            (k for k in target.get("files").keys() if k.endswith(".onnx")
            ),
            None)
        model_name = target["key"]
        model_hash = target["files"][
            model_file_path]["md5_digest"]
        model_size = target["files"][
            model_file_path]["size_bytes"]
        lang_code = target["language"]["code"]

    print(f"\n⏳ Preparando enlace para modelo '{lang_code}'...")
    time.sleep(2)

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
                url = url.replace(DOWNLOAD_URL, "http://192.168.43.1:5000/game").replace("/es/es_MX/claude/high", "")
                download_file(
                    url, MODELS_DIR, add_meta=new_meta)
                # print(url)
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

    if _check_download(model_path, model_hash, model_size) is None:
        return None

    if not config.get("tts_model_name") == model_name:
        print("El modelo descargado no está establecido en configuración (tts_model_name).")
        change_model_name = input(
            "¿Deseas establecerlo como voz? [s/N] [n]: ").strip().lower() or "n"
        if change_model_name != "n":
            config["tts_model_name"] = model_name
            save_config(config)

    print(f"\n✅ Modelo listo en {model_path}")


def remove_model(name: str):
    """Elimina un modelo descargado."""
    models = list_models(False)
    if name in models or name.lower() in models:
        for model in models.split("\n  - "):

            if not model:
                continue
            if not name.lower() in model:
                continue

            confirm = input(f"¿Eliminar '{model}'? [s/N]: ").strip().lower()
            if confirm == "s":
                import shutil
                MODELS_DIR = get_directory()

                for dest_dir in [
                    MODELS_DIR / model,
                    MODELS_DIR / f"{model}.json"]:
                    if dest_dir.is_dir():
                        shutil.rmtree(dest_dir)
                    else:
                        dest_dir.unlink()

                if not dest_dir.exists():
                    print(f"✅ Modelo '{model}' eliminado.")
                else:
                    print("❌ No se pudo eliminar.")

                break
            elif confirm == "":
                print("❌ Ignorado.")
            else:
                print("❌ Cancelado.")

    else:
        print(f"❌ El modelo '{name}' no está descargado.")
        return
