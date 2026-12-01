"""Identidad de red para las peticiones de hiapp."""

from importlib.metadata import version, PackageNotFoundError

sub_name = "-tts"  # default ""


def get_user_agent() -> str:
    """
    Devuelve el User-Agent con nombre, versión y contacto del desarrollador.
    Se usa en todas las peticiones de red salientes de Hiapp.
    """
    try:
        _version = version(f"hiapp{sub_name}")
    except PackageNotFoundError:
        _version = "dev"  # No instalado

    return (
        f"hiapp{sub_name}/{_version} "
        f"(+https://github.com/Triplex3x-cyver/hiapp{sub_name}; "
        "triplex3x.cyver@gmail.com)"
    )


# Cabeceras por defecto para requests
DEFAULT_HEADERS = {"User-Agent": get_user_agent()}
