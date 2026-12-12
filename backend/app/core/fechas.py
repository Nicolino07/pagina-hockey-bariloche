"""Fechas en la hora de Bariloche."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")


def hoy_local() -> date:
    """
    El día de hoy en Argentina.

    El servidor corre en UTC: `date.today()` pasa al día siguiente a las 21 h de
    acá. Se usa, por ejemplo, para la carpeta año/mes de las fotos de noticias.
    """
    return datetime.now(ZONA).date()
