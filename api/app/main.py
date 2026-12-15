"""API REST del proyecto de noticias (sección 6).

Documentación interactiva: http://localhost:8000/docs
"""
import io
import logging
from contextlib import asynccontextmanager
from functools import lru_cache

import numpy as np
from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from . import esquemas as e
from .procesamiento import (METRICAS, calcular_metrica, embedding_contenido, embedding_titulo,
                            normalizar_clave, top_n)
from .recursos import Recursos, cargar_recursos, nombre_gpu

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    app.state.recursos = cargar_recursos()      # modelos y datos: una sola vez, al arrancar
    yield


app = FastAPI(
    title="API de noticias en español",
    description="Similitud semántica, términos representativos, embeddings de palabras y agrupamiento "
                "de 1,200 noticias de El País (MLSUM). Proyecto: identificación de relaciones semánticas "
                "y agrupación de noticias.",
    version="1.0.0",
    lifespan=ciclo_de_vida,
    openapi_tags=[
        {"name": "6.1 Términos representativos"}, {"name": "6.2 Nubes de palabras"},
        {"name": "6.3 / 6.4 Noticias similares"}, {"name": "6.5 / 6.6 Embeddings de palabras"},
        {"name": "6.7 / 6.8 Agrupamiento"}, {"name": "Noticias y grafo (apoyo a la sección 7)"},
        {"name": "General"},
    ],
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def R(request: Request) -> Recursos:
    return request.app.state.recursos


# ============================================================================ utilidades
def resolver_categoria(r: Recursos, categoria: str) -> str:
    clave = normalizar_clave(categoria)
    if clave not in r.categorias:
        raise HTTPException(404, f"Categoría '{categoria}' desconocida. Opciones: {sorted(r.categorias)}")
    return r.categorias[clave]


def resolver_palabra(r: Recursos, palabra: str) -> str:
    """Busca la palabra tal cual y, si no está, su lema (el vocabulario de Word2Vec son lemas)."""
    palabra = palabra.lower().strip()
    if palabra in r.w2v:
        return palabra
    if r.lematizador is not None:
        lema = " ".join(t.lemma_.lower() for t in r.lematizador(palabra))
        if lema in r.w2v:
            return lema
    raise HTTPException(404, f"'{palabra}' no está en el vocabulario de Word2Vec ({len(r.w2v):,} lemas). "
                             "Prueba con otra forma de la palabra (por ejemplo, el singular o el infinitivo).")


def noticia_como_dict(r: Recursos, indice: int, max_caracteres: int | None = None) -> dict:
    fila = r.metadatos.iloc[indice]
    contenido = fila["contenido"]
    if max_caracteres and len(contenido) > max_caracteres:
        contenido = contenido[:max_caracteres].rsplit(" ", 1)[0] + "…"
    return {
        "indice": int(indice), "id": str(fila["id"]), "titulo": fila["titulo"],
        "descripcion": fila["descripcion"], "contenido": contenido, "categoria": fila["categoria_corta"],
        "fuente": fila["fuente"], "fecha": fila["fecha"], "url": fila["url"],
    }


def vector_de_texto(r: Recursos, campo: str, texto: str) -> np.ndarray:
    """Embedding de un texto nuevo, con caché: la web repite la misma consulta al expandir el grafo
    o al cambiar de algoritmo, y así no se vuelve a calcular."""
    clave = (campo, texto)
    if clave in r.cache_embeddings:
        r.cache_embeddings.move_to_end(clave)
        return r.cache_embeddings[clave]
    if campo == "titulos":
        vector = embedding_titulo(r.modelo_st, texto)
    else:
        cfg = r.config["contenidos"]
        vector = embedding_contenido(r.modelo_st, texto, cfg["palabras_por_fragmento"], cfg["max_fragmentos"])
    r.cache_embeddings[clave] = vector
    if len(r.cache_embeddings) > 256:
        r.cache_embeddings.popitem(last=False)
    return vector


def buscar_similares(r: Recursos, campo: str, consulta: e.ConsultaSimilitud) -> dict:
    vector = vector_de_texto(r, campo, consulta.texto)
    base = r.emb_titulos if campo == "titulos" else r.emb_contenidos

    similitud, distancia = calcular_metrica(base, vector, consulta.metrica)
    resultados = []
    for posicion, i in enumerate(top_n(similitud, consulta.n), start=1):
        resultados.append({
            "posicion": posicion, **noticia_como_dict(r, i, consulta.max_caracteres_contenido),
            "similitud": round(float(similitud[i]), 4),
            "distancia": round(float(distancia[i]), 4) if distancia is not None else None,
        })
    return {"consulta": consulta.texto, "campo": campo, "metrica": consulta.metrica,
            "descripcion_metrica": METRICAS[consulta.metrica], "n": len(resultados), "resultados": resultados}


# ============================================================================ General
@app.get("/", tags=["General"], summary="Información de la API")
def inicio(request: Request):
    r = R(request)
    return {
        "proyecto": "Identificación de relaciones semánticas y agrupación de noticias",
        "noticias": r.n_noticias,
        "documentacion": "/docs",
        "servicios": {
            "6.1": "GET /terminos/{categoria}?n=15",
            "6.2": "GET /nube/{categoria}",
            "6.3": "POST /similares/titulos",
            "6.4": "POST /similares/contenidos",
            "6.5": "GET /palabras/{palabra}/vector",
            "6.6": "GET /palabras/{palabra}/similares?n=10",
            "6.7": "GET /clusters/kmeans",
            "6.8": "GET /clusters/jerarquico",
        },
    }


@app.get("/salud", tags=["General"], summary="Estado del servicio")
def salud(request: Request):
    r = R(request)
    return {"estado": "ok", "noticias": r.n_noticias, "modelo": r.config["modelo"],
            "dimension_embeddings": r.config["dimension"], "vocabulario_word2vec": len(r.w2v),
            "dimension_word2vec": int(r.w2v.vector_size), "lematizador": r.lematizador is not None,
            "dispositivo": r.dispositivo, "gpu": nombre_gpu(r.dispositivo)}


@app.get("/categorias", tags=["General"], summary="Categorías disponibles")
def categorias(request: Request) -> list[str]:
    return sorted(R(request).terminos)


@app.get("/metricas", tags=["General"], summary="Métricas de similitud disponibles")
def metricas() -> dict[str, str]:
    return METRICAS


# ============================================================================ 6.1
@app.get("/terminos/{categoria}", tags=["6.1 Términos representativos"], response_model=e.RespuestaTerminos,
         summary="Términos más representativos de una categoría (TF-IDF)")
def terminos(request: Request,
             categoria: str = Path(..., examples=["politica"]),
             n: int = Query(15, ge=1, le=200, description="Cantidad de términos")):
    r = R(request)
    nombre = resolver_categoria(r, categoria)
    lista = r.terminos[nombre][:n]
    return {"categoria": nombre, "n": len(lista), "terminos": lista}


# ============================================================================ 6.2
@lru_cache(maxsize=64)
def _generar_nube(terminos_tupla: tuple, ancho: int, alto: int, colormap: str, fondo: str) -> bytes:
    from wordcloud import WordCloud
    nube = WordCloud(width=ancho, height=alto, background_color=fondo, colormap=colormap,
                     random_state=42).generate_from_frequencies(dict(terminos_tupla))
    buffer = io.BytesIO()
    nube.to_image().save(buffer, format="PNG")
    return buffer.getvalue()


@app.get("/nube/{categoria}", tags=["6.2 Nubes de palabras"], response_class=Response,
         responses={200: {"content": {"image/png": {}}, "description": "Imagen PNG"}},
         summary="Imagen de la nube de palabras de una categoría")
def nube(request: Request,
         categoria: str = Path(..., examples=["cultura"]),
         n_terminos: int = Query(100, ge=5, le=200, description="Términos incluidos (los de mayor TF-IDF)"),
         ancho: int = Query(800, ge=200, le=2000), alto: int = Query(450, ge=150, le=2000),
         colormap: str = Query("viridis", description="Paleta de matplotlib: viridis, plasma, Blues..."),
         fondo: str = Query("white"),
         precalculada: bool = Query(False, description="true = devuelve la imagen generada en la libreta")):
    r = R(request)
    nombre = resolver_categoria(r, categoria)
    if precalculada:
        archivo = r.carpeta_nubes / f"nube_{normalizar_clave(nombre)}.png"
        if not archivo.exists():
            raise HTTPException(404, f"No existe {archivo.name} en figuras/nubes")
        return FileResponse(archivo, media_type="image/png")
    terminos_tupla = tuple((t["termino"], t["importancia"]) for t in r.terminos[nombre][:n_terminos])
    try:
        imagen = _generar_nube(terminos_tupla, ancho, alto, colormap, fondo)
    except ValueError as error:
        raise HTTPException(422, f"Parámetros no válidos para la nube: {error}")
    return Response(imagen, media_type="image/png")


# ============================================================================ 6.3 y 6.4
@app.post("/similares/titulos", tags=["6.3 / 6.4 Noticias similares"], response_model=e.RespuestaSimilitud,
          summary="6.3 Noticias similares comparando TÍTULOS")
def similares_titulos(request: Request, consulta: e.ConsultaSimilitud):
    """Genera el embedding del texto (como título) y lo compara con los embeddings de los 1,200 títulos."""
    return buscar_similares(R(request), "titulos", consulta)


@app.post("/similares/contenidos", tags=["6.3 / 6.4 Noticias similares"], response_model=e.RespuestaSimilitud,
          summary="6.4 Noticias similares comparando CONTENIDOS")
def similares_contenidos(request: Request, consulta: e.ConsultaSimilitud):
    """Genera el embedding del texto con la misma estrategia de la libreta (fragmentos de 80 palabras,
    promedio y normalización) y lo compara con los embeddings de los contenidos."""
    return buscar_similares(R(request), "contenidos", consulta)


# ============================================================================ 6.5 y 6.6
@app.get("/palabras/{palabra}/vector", tags=["6.5 / 6.6 Embeddings de palabras"],
         response_model=e.RespuestaVector, summary="6.5 Vector Word2Vec de una palabra")
def vector_palabra(request: Request, palabra: str = Path(..., examples=["gobierno"])):
    r = R(request)
    usada = resolver_palabra(r, palabra)
    return {"palabra_consultada": palabra, "palabra_usada": usada, "dimension": int(r.w2v.vector_size),
            "vector": [round(float(x), 6) for x in r.w2v[usada]]}


@app.get("/palabras/{palabra}/similares", tags=["6.5 / 6.6 Embeddings de palabras"],
         response_model=e.RespuestaPalabrasSimilares, summary="6.6 Palabras más similares")
def palabras_similares(request: Request, palabra: str = Path(..., examples=["universidad"]),
                       n: int = Query(10, ge=1, le=100)):
    r = R(request)
    usada = resolver_palabra(r, palabra)
    resultados = [{"palabra": p, "similitud": round(float(s), 4)} for p, s in r.w2v.most_similar(usada, topn=n)]
    return {"palabra_consultada": palabra, "palabra_usada": usada, "n": len(resultados), "resultados": resultados}


@app.get("/palabras/similitud", tags=["6.5 / 6.6 Embeddings de palabras"],
         response_model=e.RespuestaSimilitudPalabras, summary="Similitud coseno entre dos palabras")
def similitud_palabras(request: Request, a: str = Query(..., examples=["película"]),
                       b: str = Query(..., examples=["cine"])):
    r = R(request)
    pa, pb = resolver_palabra(r, a), resolver_palabra(r, b)
    return {"palabra_a": pa, "palabra_b": pb, "similitud": round(float(r.w2v.similarity(pa, pb)), 4)}


# ============================================================================ 6.7 y 6.8
def _respuesta_clusters(r: Recursos, algoritmo: str, incluir_noticias: bool):
    datos = r.clusters[algoritmo]
    return datos if incluir_noticias else {k: v for k, v in datos.items() if k != "noticias"}


@app.get("/clusters/kmeans", tags=["6.7 / 6.8 Agrupamiento"], summary="6.7 Resultados de K-means")
def clusters_kmeans(request: Request,
                    incluir_noticias: bool = Query(True, description="false = solo el resumen de los grupos")):
    """Precalculado en la libreta (5.6). Devuelve, por noticia: grupo asignado, coordenadas PCA (x, y) y categoría
    original; por grupo: tamaño, términos representativos y centro en el plano; además métricas, etiquetas de
    los ejes y límites del plano para graficar."""
    return _respuesta_clusters(R(request), "kmeans", incluir_noticias)


@app.get("/clusters/jerarquico", tags=["6.7 / 6.8 Agrupamiento"], summary="6.8 Resultados del jerárquico aglomerativo")
def clusters_jerarquico(request: Request, incluir_noticias: bool = Query(True)):
    """Mismo formato que /clusters/kmeans, con el clustering jerárquico aglomerativo (enlace Ward)."""
    return _respuesta_clusters(R(request), "jerarquico", incluir_noticias)


@app.post("/clusters/{algoritmo}/ubicar", tags=["6.7 / 6.8 Agrupamiento"], response_model=e.RespuestaUbicacion,
          summary="Ubica una noticia nueva en el plano PCA y le asigna un grupo")
def ubicar(request: Request, consulta: e.ConsultaUbicacion, algoritmo: e.Algoritmo = Path(...)):
    """Para la sección 7.2: calcula el embedding del texto, lo proyecta con el mismo PCA, le asigna el grupo
    del centroide más cercano y devuelve sus noticias vecinas."""
    r = R(request)
    vector = vector_de_texto(r, "contenidos", consulta.texto)
    x, y = r.pca_2d.transform(vector.reshape(1, -1))[0]
    if algoritmo == "kmeans":
        cluster = int(r.kmeans.predict(vector.reshape(1, -1).astype(r.kmeans.cluster_centers_.dtype))[0])
    else:   # el jerárquico no tiene predict: centroide más cercano
        cluster = int(np.argmin(np.linalg.norm(r.centroides["jerarquico"] - vector, axis=1)))

    datos = r.clusters[algoritmo]
    similitud = r.emb_contenidos @ vector
    vecinos = []
    for i in top_n(similitud, consulta.n_vecinos):
        punto = datos["noticias"][i]
        vecinos.append({"indice": int(i), "titulo": punto["titulo"], "categoria": punto["categoria"],
                        "cluster": punto["cluster"], "x": punto["x"], "y": punto["y"],
                        "similitud": round(float(similitud[i]), 4)})
    return {"algoritmo": algoritmo, "x": round(float(x), 4), "y": round(float(y), 4), "cluster": cluster,
            "terminos_cluster": datos["grupos"][cluster]["terminos"], "vecinos": vecinos}


# ============================================================================ Noticias y grafo
def _validar_indice(r: Recursos, indice: int):
    if not 0 <= indice < r.n_noticias:
        raise HTTPException(404, f"Índice fuera de rango (0 a {r.n_noticias - 1})")


@app.get("/noticias/{indice}", tags=["Noticias y grafo (apoyo a la sección 7)"], summary="Metadatos de una noticia")
def noticia(request: Request, indice: int):
    r = R(request)
    _validar_indice(r, indice)
    datos = noticia_como_dict(r, indice)
    datos["cluster_kmeans"] = r.clusters["kmeans"]["noticias"][indice]["cluster"]
    datos["cluster_jerarquico"] = r.clusters["jerarquico"]["noticias"][indice]["cluster"]
    return datos


@app.get("/noticias/{indice}/similares", tags=["Noticias y grafo (apoyo a la sección 7)"],
         summary="N noticias más similares a una noticia del conjunto")
def similares_de_noticia(request: Request, indice: int, n: int = Query(5, ge=1, le=100),
                         campo: e.Campo = "contenidos", metrica: e.Metrica = "coseno",
                         max_caracteres_contenido: int | None = Query(300, ge=50)):
    r = R(request)
    _validar_indice(r, indice)
    base = r.emb_titulos if campo == "titulos" else r.emb_contenidos
    similitud, distancia = calcular_metrica(base, base[indice], metrica)
    resultados = []
    for posicion, i in enumerate(top_n(similitud, n, excluir=indice), start=1):
        resultados.append({"posicion": posicion, **noticia_como_dict(r, i, max_caracteres_contenido),
                           "similitud": round(float(similitud[i]), 4),
                           "distancia": round(float(distancia[i]), 4) if distancia is not None else None})
    return {"origen": noticia_como_dict(r, indice, max_caracteres_contenido), "campo": campo,
            "metrica": metrica, "resultados": resultados}


@app.post("/grafo/aristas", tags=["Noticias y grafo (apoyo a la sección 7)"], response_model=e.RespuestaAristas,
          summary="Aristas entre un conjunto de noticias cuya similitud supera un umbral")
def aristas(request: Request, consulta: e.ConsultaAristas):
    """Para la sección 7.3: dado el conjunto de nodos del grafo, devuelve cada par cuya similitud coseno supera
    el umbral, con la similitud como peso. Si se envía `texto` (una noticia introducida por el usuario), se agrega
    como nodo con índice −1."""
    r = R(request)
    indices = list(dict.fromkeys(i for i in consulta.indices if i != -1))   # sin duplicados, conserva el orden
    for i in indices:
        _validar_indice(r, i)
    base = (r.emb_titulos if consulta.campo == "titulos" else r.emb_contenidos)[indices]
    if consulta.texto:
        base = np.vstack([vector_de_texto(r, consulta.campo, consulta.texto), base])
        indices = [-1] + indices
    similitud = base @ base.T
    filas, columnas = np.where(np.triu(similitud, k=1) > consulta.umbral)
    return {"umbral": consulta.umbral, "campo": consulta.campo,
            "aristas": [{"origen": indices[a], "destino": indices[b], "peso": round(float(similitud[a, b]), 4)}
                        for a, b in zip(filas, columnas)]}


@app.get("/umbrales", tags=["Noticias y grafo (apoyo a la sección 7)"],
         summary="Percentiles de similitud calculados en 5.5 (para elegir el umbral del grafo)")
def umbrales(request: Request):
    return R(request).umbrales
