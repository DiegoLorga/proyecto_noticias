"""Pruebas de los servicios 6.1 a 6.8.  Ejecutar desde api/:  python -m pytest -q"""
import numpy as np
import pytest

from app.procesamiento import embedding_contenido, quitar_ruido

CAMPOS_NOTICIA = {"titulo", "contenido", "fuente", "fecha", "similitud"}


# ------------------------------------------------------------------ general
def test_salud(cliente):
    datos = cliente.get("/salud").json()
    assert datos["estado"] == "ok" and datos["noticias"] == 80
    assert datos["dispositivo"] in ("cpu", "cuda")


def test_categorias(cliente):
    assert cliente.get("/categorias").json() == ["cultura", "economia", "politica", "sociedad"]


# ------------------------------------------------------------------ 6.1
def test_terminos_cantidad_y_orden(cliente):
    datos = cliente.get("/terminos/politica?n=5").json()
    assert datos["n"] == 5 and len(datos["terminos"]) == 5
    importancias = [t["importancia"] for t in datos["terminos"]]
    assert importancias == sorted(importancias, reverse=True)
    assert datos["terminos"][0]["termino"] == "gobierno"


@pytest.mark.parametrize("escrita", ["Política", "politica actualidad", " POLITICA "])
def test_terminos_acepta_variantes_de_categoria(cliente, escrita):
    assert cliente.get(f"/terminos/{escrita}?n=3").json()["categoria"] == "politica"


def test_terminos_errores(cliente):
    assert cliente.get("/terminos/deportes").status_code == 404
    assert cliente.get("/terminos/cultura?n=0").status_code == 422
    assert cliente.get("/terminos/cultura?n=500").status_code == 422


# ------------------------------------------------------------------ 6.2
def test_nube_genera_png(cliente):
    respuesta = cliente.get("/nube/cultura?ancho=300&alto=200")
    assert respuesta.status_code == 200 and respuesta.headers["content-type"] == "image/png"
    assert respuesta.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_nube_precalculada_y_errores(cliente):
    assert cliente.get("/nube/economia?precalculada=true").content[:4] == b"\x89PNG"
    assert cliente.get("/nube/cultura?colormap=no_existe").status_code == 422
    assert cliente.get("/nube/deportes").status_code == 404


# ------------------------------------------------------------------ 6.3 y 6.4
@pytest.mark.parametrize("campo", ["titulos", "contenidos"])
def test_similares_formato_y_orden(cliente, campo):
    datos = cliente.post(f"/similares/{campo}", json={"texto": "gobierno partido elecciones congreso", "n": 7}).json()
    assert datos["n"] == 7 and datos["metrica"] == "coseno"
    similitudes = [r["similitud"] for r in datos["resultados"]]
    assert similitudes == sorted(similitudes, reverse=True)                 # de mayor a menor
    assert all(CAMPOS_NOTICIA <= r.keys() for r in datos["resultados"])     # título, contenido, fuente, fecha, valor
    assert [r["posicion"] for r in datos["resultados"]] == list(range(1, 8))


def test_titulo_identico_aparece_primero(cliente, df):
    datos = cliente.post("/similares/titulos", json={"texto": df["titulo"][10], "n": 3}).json()
    assert datos["resultados"][0]["indice"] == 10
    assert datos["resultados"][0]["similitud"] == pytest.approx(1.0, abs=1e-3)


def test_contenido_identico_aparece_primero(cliente, df):
    datos = cliente.post("/similares/contenidos", json={"texto": df["contenido"][25], "n": 3}).json()
    assert datos["resultados"][0]["indice"] == 25
    assert datos["resultados"][0]["similitud"] == pytest.approx(1.0, abs=1e-3)


def test_tema_correcto(cliente):
    datos = cliente.post("/similares/contenidos", json={"texto": "película cine festival museo teatro", "n": 5}).json()
    assert all(r["categoria"] == "cultura" for r in datos["resultados"])


@pytest.mark.parametrize("metrica", ["producto_punto", "euclidiana", "manhattan"])
def test_metricas(cliente, metrica):
    cuerpo = {"texto": "empresa mercado banco euros", "n": 10}
    coseno = cliente.post("/similares/titulos", json=cuerpo).json()["resultados"]
    otra = cliente.post("/similares/titulos", json={**cuerpo, "metrica": metrica}).json()["resultados"]
    assert [r["similitud"] for r in otra] == sorted([r["similitud"] for r in otra], reverse=True)
    if metrica in ("producto_punto", "euclidiana"):      # con norma 1 dan el mismo orden que el coseno
        assert [r["indice"] for r in otra] == [r["indice"] for r in coseno]
    if metrica in ("euclidiana", "manhattan"):
        distancias = [r["distancia"] for r in otra]
        assert distancias == sorted(distancias)          # distancia: de menor a mayor
    else:
        assert all(r["distancia"] is None for r in otra)


def test_recortar_contenido(cliente):
    datos = cliente.post("/similares/titulos", json={"texto": "banco", "n": 2, "max_caracteres_contenido": 60}).json()
    assert all(len(r["contenido"]) <= 61 for r in datos["resultados"])


@pytest.mark.parametrize("cuerpo", [
    {"texto": "", "n": 5}, {"texto": "hola mundo", "n": 0}, {"texto": "hola mundo", "n": 101},
    {"texto": "hola mundo", "metrica": "jaccard"}, {"n": 5},
])
def test_similares_entradas_invalidas(cliente, cuerpo):
    assert cliente.post("/similares/titulos", json=cuerpo).status_code == 422


def test_embedding_contenido_igual_que_la_libreta():
    """La API debe generar el MISMO vector que embeddings_por_fragmentos() de la libreta (5.4 B)."""
    from tests.conftest import SentenceTransformerFalso
    modelo = SentenceTransformerFalso()
    texto = "<p>Visita https://elpais.com</p> " + " ".join(f"palabra{i}" for i in range(500))

    # Copia literal de la libreta (celda de embeddings de contenidos)
    palabras = quitar_ruido(texto).split()
    fragmentos = [" ".join(palabras[i:i + 80]) for i in range(0, len(palabras), 80)][:12]
    emb = modelo.encode(fragmentos, normalize_embeddings=True)
    esperado = emb.sum(axis=0) / len(fragmentos)
    esperado /= np.linalg.norm(esperado)

    assert np.allclose(embedding_contenido(modelo, texto, 80, 12), esperado, atol=1e-6)


# ------------------------------------------------------------------ 6.5 y 6.6
def test_vector_palabra(cliente):
    datos = cliente.get("/palabras/Gobierno/vector").json()
    assert datos["palabra_usada"] == "gobierno" and datos["dimension"] == 100 and len(datos["vector"]) == 100


def test_palabras_similares(cliente):
    datos = cliente.get("/palabras/película/similares?n=4").json()
    assert datos["n"] == 4 and "película" not in [r["palabra"] for r in datos["resultados"]]
    similitudes = [r["similitud"] for r in datos["resultados"]]
    assert similitudes == sorted(similitudes, reverse=True)


def test_similitud_entre_palabras(cliente):
    assert -1 <= cliente.get("/palabras/similitud?a=cine&b=película").json()["similitud"] <= 1


def test_palabra_desconocida(cliente):
    assert cliente.get("/palabras/xyzxyz/vector").status_code == 404
    assert cliente.get("/palabras/xyzxyz/similares").status_code == 404


# ------------------------------------------------------------------ 6.7 y 6.8
@pytest.mark.parametrize("algoritmo", ["kmeans", "jerarquico"])
def test_clusters(cliente, algoritmo):
    datos = cliente.get(f"/clusters/{algoritmo}").json()
    assert datos["algoritmo"] == algoritmo and len(datos["noticias"]) == 80
    assert {"cluster", "x", "y", "categoria", "titulo"} <= datos["noticias"][0].keys()
    assert len(datos["grupos"]) == datos["n_clusters"] == 4
    assert {"ejes", "limites", "metricas", "categorias"} <= datos.keys()
    resumen = cliente.get(f"/clusters/{algoritmo}?incluir_noticias=false").json()
    assert "noticias" not in resumen and "grupos" in resumen


@pytest.mark.parametrize("algoritmo", ["kmeans", "jerarquico"])
def test_ubicar(cliente, algoritmo):
    datos = cliente.post(f"/clusters/{algoritmo}/ubicar", json={"texto": "banco euros mercado", "n_vecinos": 3}).json()
    assert 0 <= datos["cluster"] < 4 and len(datos["vecinos"]) == 3
    assert isinstance(datos["x"], float) and isinstance(datos["y"], float)


# ------------------------------------------------------------------ apoyo a la sección 7
def test_noticia_y_vecinos(cliente):
    assert cliente.get("/noticias/5").json()["indice"] == 5
    datos = cliente.get("/noticias/5/similares?n=4").json()
    assert len(datos["resultados"]) == 4 and 5 not in [r["indice"] for r in datos["resultados"]]
    assert cliente.get("/noticias/999").status_code == 404


def test_aristas(cliente):
    datos = cliente.post("/grafo/aristas", json={"indices": [0, 4, 8, 1, 0], "umbral": 0.3}).json()
    assert all(a["peso"] > 0.3 for a in datos["aristas"])
    pares = {(a["origen"], a["destino"]) for a in datos["aristas"]}
    assert (0, 0) not in pares and len(pares) == len(datos["aristas"])     # sin lazos ni duplicados
    assert cliente.post("/grafo/aristas", json={"indices": [0, 9999]}).status_code == 404


def test_aristas_con_texto_introducido(cliente, df):
    cuerpo = {"indices": [-1, 3, 7, 11], "texto": df["contenido"][3], "umbral": 0.5}
    datos = cliente.post("/grafo/aristas", json=cuerpo).json()
    con_texto = {a["destino"]: a["peso"] for a in datos["aristas"] if a["origen"] == -1}
    assert con_texto.get(3, 0) > 0.99             # el texto es el contenido de la noticia 3


def test_cache_de_embeddings(cliente):
    cuerpo = {"texto": "museo teatro novela", "n": 3}
    primera = cliente.post("/similares/contenidos", json=cuerpo).json()
    segunda = cliente.post("/similares/contenidos", json=cuerpo).json()
    assert primera == segunda
