"""Carga, una sola vez al arrancar, todo lo exportado desde la libreta (resultados_5_7.zip)."""
import json
import logging
import os
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from gensim.models import KeyedVectors

from .procesamiento import normalizar_clave

log = logging.getLogger("api.recursos")



@dataclass
class Recursos:
    config: dict
    modelo_st: object
    metadatos: pd.DataFrame
    emb_titulos: np.ndarray
    emb_contenidos: np.ndarray
    w2v: KeyedVectors
    terminos: dict                      # categoría → [{"termino", "importancia"}, ...]
    clusters: dict                      # "kmeans" / "jerarquico" → JSON de la sección 5.6
    centroides: dict                    # "kmeans" / "jerarquico" → (k, 768)
    pca_2d: object
    kmeans: object
    umbrales: dict
    carpeta_nubes: Path
    dispositivo: str = "cpu"            # "cuda" si hay GPU NVIDIA disponible
    lematizador: object = None          # spaCy (opcional): "elecciones" → "elección"
    categorias: dict = field(default_factory=dict)   # clave normalizada → nombre en los datos
    cache_embeddings: OrderedDict = field(default_factory=OrderedDict)   # (campo, texto) → vector

    @property
    def n_noticias(self) -> int:
        return len(self.metadatos)


def _leer_json(ruta: Path):
    return json.loads(ruta.read_text(encoding="utf-8"))


def _completar_clusters(datos: dict) -> dict:
    """Agrega lo necesario para graficar: etiquetas de ejes y límites del plano."""
    xs = [n["x"] for n in datos["noticias"]]
    ys = [n["y"] for n in datos["noticias"]]
    var_x, var_y = datos.get("varianza_pca_%", [None, None])
    datos["ejes"] = {
        "x": f"Componente principal 1 ({var_x:.1f} % de varianza)" if var_x is not None else "Componente principal 1",
        "y": f"Componente principal 2 ({var_y:.1f} % de varianza)" if var_y is not None else "Componente principal 2",
    }
    datos["limites"] = {"x": [min(xs), max(xs)], "y": [min(ys), max(ys)]}
    return datos


def _cargar_lematizador():
    nombre = os.getenv("MODELO_SPACY", "es_core_news_md")
    try:
        import spacy
        return spacy.load(nombre, disable=["parser", "ner"])
    except Exception as error:      # spaCy es opcional: sin él solo se buscan palabras exactas
        log.warning("Sin lematizador spaCy (%s): %s", nombre, error)
        return None


def elegir_dispositivo() -> str:
    """'cuda' si el contenedor ve una GPU NVIDIA; si no, 'cpu'. Se puede forzar con DISPOSITIVO=cpu|cuda."""
    forzado = os.getenv("DISPOSITIVO")
    if forzado:
        return forzado
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def nombre_gpu(dispositivo: str) -> str | None:
    if not dispositivo.startswith("cuda"):
        return None
    import torch
    return torch.cuda.get_device_name(0)


def cargar_recursos(carpeta: Path | None = None) -> Recursos:
    from sentence_transformers import SentenceTransformer   # import tardío: es la parte más pesada

    carpeta = Path(carpeta or os.getenv("CARPETA_RECURSOS", "/app/recursos"))
    modelos = carpeta / "models"
    if not modelos.exists():
        raise FileNotFoundError(
            f"No existe {modelos}. Descomprime resultados_5_7.zip dentro de api/recursos/ "
            "(deben quedar las carpetas models/ y figuras/).")

    log.info("Cargando recursos desde %s", carpeta)
    config = _leer_json(modelos / "config_embeddings.json")

    metadatos = pd.read_parquet(modelos / "metadatos_noticias.parquet")
    metadatos["fecha"] = pd.to_datetime(metadatos["fecha"]).dt.strftime("%Y-%m-%d")
    metadatos = metadatos.fillna("")

    emb_titulos = np.load(modelos / "emb_titulos.npy").astype(np.float32)
    emb_contenidos = np.load(modelos / "emb_contenidos.npy").astype(np.float32)
    if not len(metadatos) == len(emb_titulos) == len(emb_contenidos):
        raise ValueError("Metadatos y embeddings no tienen el mismo número de noticias: vuelve a exportar (5.4).")

    terminos = _leer_json(modelos / "terminos_por_categoria.json")
    clusters = {nombre: _completar_clusters(_leer_json(modelos / f"clusters_{nombre}.json"))
                for nombre in ("kmeans", "jerarquico")}
    centroides = {nombre: np.load(modelos / f"centroides_{nombre}.npy").astype(np.float32)
                  for nombre in ("kmeans", "jerarquico")}
    umbrales_archivo = modelos / "umbrales_similitud.json"

    dispositivo = elegir_dispositivo()
    log.info("Cargando modelo de embeddings %s en %s (%s)", config["modelo"], dispositivo,
             nombre_gpu(dispositivo) or "procesador")
    modelo_st = SentenceTransformer(config["modelo"], device=dispositivo)

    recursos = Recursos(
        config=config,
        modelo_st=modelo_st,
        metadatos=metadatos,
        emb_titulos=emb_titulos,
        emb_contenidos=emb_contenidos,
        w2v=KeyedVectors.load(str(modelos / "word2vec_noticias.kv")),
        terminos=terminos,
        clusters=clusters,
        centroides=centroides,
        pca_2d=joblib.load(modelos / "pca_2d.joblib"),
        kmeans=joblib.load(modelos / "kmeans_final.joblib"),
        umbrales=_leer_json(umbrales_archivo) if umbrales_archivo.exists() else {},
        carpeta_nubes=carpeta / "figuras" / "nubes",
        dispositivo=dispositivo,
        lematizador=_cargar_lematizador(),
        categorias={normalizar_clave(c): c for c in terminos},
    )
    log.info("Listo: %d noticias, %d palabras en Word2Vec, embeddings en %s",
             recursos.n_noticias, len(recursos.w2v), dispositivo)
    return recursos
