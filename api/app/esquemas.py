"""Modelos de entrada y salida (Pydantic). Definen la documentación automática en /docs."""
from typing import Literal

from pydantic import BaseModel, Field

Metrica = Literal["coseno", "producto_punto", "euclidiana", "manhattan"]
Campo = Literal["titulos", "contenidos"]
Algoritmo = Literal["kmeans", "jerarquico"]


# ---------------------------------------------------------------- 6.1
class Termino(BaseModel):
    termino: str
    importancia: float = Field(description="TF-IDF promedio del término en las noticias de la categoría")


class RespuestaTerminos(BaseModel):
    categoria: str
    n: int
    terminos: list[Termino]


# ---------------------------------------------------------------- 6.3 y 6.4
class ConsultaSimilitud(BaseModel):
    texto: str = Field(..., min_length=3, max_length=100_000,
                       description="Título o contenido de una noticia",
                       examples=["El gobierno anuncia una nueva inversión en infraestructura educativa"])
    n: int = Field(5, ge=1, le=100, description="Número de noticias a recuperar")
    metrica: Metrica = Field("coseno", description="Métrica de similitud")
    max_caracteres_contenido: int | None = Field(
        None, ge=50, description="Recorta el contenido devuelto a esta longitud (vacío = contenido completo)")


class NoticiaSimilar(BaseModel):
    posicion: int
    indice: int = Field(description="Fila de la noticia en los datos (sirve para /noticias/{indice})")
    id: str
    titulo: str
    descripcion: str
    contenido: str
    categoria: str
    fuente: str
    fecha: str
    url: str
    similitud: float = Field(description="Mayor = más similar (para distancias: 1 / (1 + distancia))")
    distancia: float | None = Field(None, description="Solo en métricas de distancia (euclidiana, manhattan)")


class RespuestaSimilitud(BaseModel):
    consulta: str
    campo: Campo
    metrica: Metrica
    descripcion_metrica: str
    n: int
    resultados: list[NoticiaSimilar]


# ---------------------------------------------------------------- 6.5 y 6.6
class RespuestaVector(BaseModel):
    palabra_consultada: str
    palabra_usada: str = Field(description="La palabra del vocabulario (puede ser el lema de la consultada)")
    dimension: int
    vector: list[float]


class PalabraSimilar(BaseModel):
    palabra: str
    similitud: float


class RespuestaPalabrasSimilares(BaseModel):
    palabra_consultada: str
    palabra_usada: str
    n: int
    resultados: list[PalabraSimilar]


class RespuestaSimilitudPalabras(BaseModel):
    palabra_a: str
    palabra_b: str
    similitud: float


# ---------------------------------------------------------------- 7.2 (ubicar una noticia en el plano)
class ConsultaUbicacion(BaseModel):
    texto: str = Field(..., min_length=3, max_length=100_000,
                       examples=["La Fiscalía pide prisión para los detenidos por narcotráfico"])
    n_vecinos: int = Field(5, ge=1, le=50)


class Vecino(BaseModel):
    indice: int
    titulo: str
    categoria: str
    cluster: int
    x: float
    y: float
    similitud: float


class RespuestaUbicacion(BaseModel):
    algoritmo: Algoritmo
    x: float
    y: float
    cluster: int
    terminos_cluster: list[str]
    vecinos: list[Vecino]


# ---------------------------------------------------------------- 7.3 (grafo)
class ConsultaAristas(BaseModel):
    indices: list[int] = Field(..., min_length=1, max_length=500,
                               description="Índices de las noticias del grafo (−1 = la noticia del campo texto)")
    texto: str | None = Field(None, max_length=100_000,
                              description="Noticia introducida por el usuario (nodo inicial que no está en los datos)")
    umbral: float = Field(0.68, ge=-1, le=1, description="Similitud coseno mínima para crear una arista")
    campo: Campo = "contenidos"


class Arista(BaseModel):
    origen: int
    destino: int
    peso: float


class RespuestaAristas(BaseModel):
    umbral: float
    campo: Campo
    aristas: list[Arista]
