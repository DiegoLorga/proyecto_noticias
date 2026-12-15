"""Preprocesamiento y métricas: replica EXACTAMENTE lo que se hizo en la libreta (secciones 5.2, 5.4 y 5.5).

Si una noticia nueva no se procesa igual que las noticias guardadas, sus embeddings no serían comparables.
"""
import html
import re
import unicodedata

import numpy as np

# --- 5.2: misma limpieza que la libreta (celda quitar_ruido) -----------------------------
PATRON_HTML = re.compile(r"<[^>]+>")
PATRON_URL = re.compile(r"https?://\S+|www\.\S+")


def quitar_ruido(texto: str) -> str:
    """Elimina entidades y etiquetas HTML, URLs y espacios repetidos. Conserva mayúsculas."""
    texto = html.unescape(texto)
    texto = PATRON_HTML.sub(" ", texto)
    texto = PATRON_URL.sub(" ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# --- 5.4 B: embeddings de títulos y de contenidos -----------------------------------------
def embedding_titulo(modelo, texto: str) -> np.ndarray:
    """Títulos: el texto original completo, normalizado (norma 1)."""
    return modelo.encode([texto], normalize_embeddings=True, convert_to_numpy=True)[0].astype(np.float32)


def fragmentar(texto: str, palabras_por_fragmento: int, max_fragmentos: int) -> list[str]:
    palabras = texto.split()
    fragmentos = [" ".join(palabras[i:i + palabras_por_fragmento])
                  for i in range(0, len(palabras), palabras_por_fragmento)]
    return fragmentos[:max_fragmentos] or [texto]


def embedding_contenido(modelo, texto: str, palabras_por_fragmento: int, max_fragmentos: int) -> np.ndarray:
    """Contenidos: fragmentos de N palabras → un embedding por fragmento → promedio → normalización."""
    fragmentos = fragmentar(quitar_ruido(texto), palabras_por_fragmento, max_fragmentos)
    vectores = modelo.encode(fragmentos, normalize_embeddings=True, convert_to_numpy=True)
    promedio = vectores.mean(axis=0)
    return (promedio / np.linalg.norm(promedio)).astype(np.float32)


# --- 5.5: métricas de similitud --------------------------------------------------------------
METRICAS = {
    "coseno": "Similitud coseno (−1 a 1). Mayor = más similar.",
    "producto_punto": "Producto punto. Con vectores de norma 1 es igual al coseno.",
    "euclidiana": "Distancia euclidiana (0 a 2 con norma 1). Menor = más similar; se reporta también "
                  "similitud = 1 / (1 + distancia).",
    "manhattan": "Distancia de Manhattan (L1). Menor = más similar; similitud = 1 / (1 + distancia).",
}


def calcular_metrica(base: np.ndarray, consulta: np.ndarray, metrica: str):
    """Devuelve (similitud, distancia). `similitud` siempre es 'mayor = más parecido' y sirve para ordenar.
    `distancia` es None en las métricas de similitud."""
    if metrica == "coseno":
        similitud = (base @ consulta) / (np.linalg.norm(base, axis=1) * np.linalg.norm(consulta))
        return similitud, None
    if metrica == "producto_punto":
        return base @ consulta, None
    if metrica == "euclidiana":
        distancia = np.linalg.norm(base - consulta, axis=1)
    elif metrica == "manhattan":
        distancia = np.abs(base - consulta).sum(axis=1)
    else:
        raise ValueError(f"Métrica desconocida: {metrica}")
    return 1.0 / (1.0 + distancia), distancia


def top_n(similitud: np.ndarray, n: int, excluir: int | None = None) -> np.ndarray:
    """Índices de las n posiciones con mayor similitud, ordenados de mayor a menor."""
    similitud = similitud.copy()
    if excluir is not None:
        similitud[excluir] = -np.inf
    n = min(n, len(similitud) - (excluir is not None))
    candidatos = np.argpartition(-similitud, n - 1)[:n]
    return candidatos[np.argsort(-similitud[candidatos], kind="stable")]


# --- utilidades ---------------------------------------------------------------------------
def normalizar_clave(texto: str) -> str:
    """'Política', 'politica actualidad', ' POLITICA ' → 'politica'."""
    texto = unicodedata.normalize("NFKD", texto.lower().strip())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.replace(" actualidad", "").strip()
