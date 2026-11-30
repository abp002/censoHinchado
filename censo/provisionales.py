"""Resultados provisionales de la noche electoral, tal como los sirve la web de Interior.

La web de resultados (resultados.<dominio de la elección>) pide al servidor JSON por
ámbito: `backend-difu/scope/data/getScopeData/<scopeId>/...`. El nomenclátor
(`backend-difu/nomenclator/getNomenclator`) da el scopeId de cada provincia (nivel 30).
Formato visto en las generales de 2023; `herramientas/provisionales.js` los baja todos
desde el Chrome de la página a un único JSON.

Cada cifra viene como {"pro": provisional, "def": definitivo}; la noche cuenta "pro".

En 2026 cambia: el % escrutado es `porcCensoNocheEscrutado` y los partidos solo traen
`codigo`; las siglas están en el catálogo `backend-difu/nomenclator/getPartidosColorAgrup`
(por elección y convocatoria), que el JSON puede llevar como un elemento más de la lista.
Quedan huecos con código "00" y cero votos: se descartan.
"""
import json
from pathlib import Path

import pandas as pd

PROVINCIA = 30  # nivel del ámbito en el nomenclátor


CONGRESO = 2


def siglas_del_catalogo(catalogo: dict) -> dict[tuple[str, str], str]:
    """getPartidosColorAgrup -> {(convocatoria, código): siglas} del Congreso."""
    return {(conv, cod): p["siglas"]
            for e in catalogo.get("elecciones", []) if e.get("eleccion") == CONGRESO
            for conv, c in e.get("convocatoria", {}).items()
            for cod, p in c.get("partidos", {}).items()}


def filas_de_ambito(respuesta: dict, siglas: dict | None = None) -> list[dict]:
    """Una respuesta de getScopeData -> filas prov, candidatura, votos, diputados, validos,
    escrutado. Vacío si el ámbito no es una provincia o aún no hay escrutinio."""
    s = respuesta.get("scope") or {}
    e = s.get("escrutinio")
    if s.get("nivel") != PROVINCIA or not e or not e.get("partidos"):
        return []
    escrutado = e.get("porcCensoEscrutado") or e["porcCensoNocheEscrutado"]
    base = {"prov": str(s["codigo"]).zfill(2), "validos": e["votosValidos"]["pro"],
            "escrutado": escrutado["pro"], "envio": s.get("envio", 0)}
    conv = s.get("convocatoria")

    def nombre(p):
        return p.get("siglas") or (siglas or {}).get((conv, str(p["codigo"])), str(p["codigo"]))

    return [base | {"candidatura": nombre(p), "votos": p["votos"]["pro"],
                    "diputados": (p.get("cargos") or {}).get("pro", 0)}
            for p in e["partidos"] if p.get("siglas") or str(p.get("codigo")) != "00"]


def lee(ruta: Path) -> pd.DataFrame:
    """Un JSON (una respuesta o una lista de ellas) o una carpeta de JSON -> filas para
    `censo noche`. Si una provincia sale varias veces, se queda el envío más reciente."""
    ruta = Path(ruta)
    ficheros = sorted(ruta.glob("*.json")) if ruta.is_dir() else [ruta]
    respuestas = []
    for f in ficheros:
        datos = json.loads(f.read_text(encoding="utf-8"))
        respuestas += datos if isinstance(datos, list) else [datos]
    siglas = {}
    for r in respuestas:
        if "elecciones" in r:
            siglas |= siglas_del_catalogo(r)
    filas = [f for r in respuestas for f in filas_de_ambito(r, siglas)]
    if not filas:
        raise ValueError(f"{ruta}: ninguna provincia con escrutinio")
    d = pd.DataFrame(filas)
    ultimo = d.groupby("prov").envio.transform("max")
    d = d[d.envio == ultimo].drop_duplicates(["prov", "candidatura"])
    return d[["prov", "candidatura", "votos", "diputados", "validos", "escrutado"]].reset_index(drop=True)
