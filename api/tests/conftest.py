"""Prepara recursos SIMULADOS con el mismo formato que exporta la libreta (5.3–5.7).

No usa el modelo real de Sentence Transformers (pesa 1.1 GB): lo sustituye por un codificador falso que
convierte cada texto en un vector de "bolsa de palabras". Así las pruebas corren en segundos y sin internet.
"""
import hashlib
import json
import os
import sys
import types

import numpy as np
import pandas as pd
import pytest

DIM = 768
CATEGORIAS = ["cultura", "economia", "politica", "sociedad"]
VOCAB = {
    "cultura": "película cine libro obra artista festival música museo teatro novela".split(),
    "economia": "empresa mercado banco euros inversión precio bolsa deuda crecimiento sector".split(),
    "politica": "gobierno partido psoe elecciones congreso investidura votación ministro coalición senado".split(),
    "sociedad": "víctima tribunal policía mujer salud educación escuela hospital juez violencia".split(),
}


# ------------------------------------------------------------------ codificador falso
def _vector_palabra(palabra: str) -> np.ndarray:
    semilla = int(hashlib.md5(palabra.lower().encode()).hexdigest()[:8], 16)
    return np.random.default_rng(semilla).normal(size=DIM)


class SentenceTransformerFalso:
    def __init__(self, *args, **kwargs):
        pass

    def encode(self, textos, normalize_embeddings=True, convert_to_numpy=True, **kwargs):
        vectores = []
        for texto in textos:
            v = sum((_vector_palabra(p) for p in texto.split()), np.zeros(DIM)) + 1e-6
            vectores.append(v / np.linalg.norm(v) if normalize_embeddings else v)
        return np.array(vectores, dtype=np.float32)

    def get_sentence_embedding_dimension(self):
        return DIM


sys.modules["sentence_transformers"] = types.SimpleNamespace(SentenceTransformer=SentenceTransformerFalso)


# ------------------------------------------------------------------ recursos simulados
def _crear_recursos(carpeta):
    from gensim.models import Word2Vec
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    import joblib

    rng = np.random.default_rng(0)
    modelos, nubes = carpeta / "models", carpeta / "figuras" / "nubes"
    modelos.mkdir(parents=True)
    nubes.mkdir(parents=True)

    filas = []
    for i in range(80):
        cat = CATEGORIAS[i % 4]
        titulo = " ".join(rng.choice(VOCAB[cat], 5))
        contenido = " ".join(rng.choice(VOCAB[cat] + VOCAB[CATEGORIAS[(i + 1) % 4]][:2], 200))
        filas.append({"id": str(i + 1), "titulo": titulo.capitalize(), "descripcion": f"Descripción {i}",
                      "contenido": contenido, "categoria": f"{cat} actualidad", "categoria_corta": cat,
                      "fecha": pd.Timestamp("2019-07-01") + pd.Timedelta(days=i), "fuente": "El País",
                      "url": f"http://elpais.com/{cat}/{i}.html"})
    df = pd.DataFrame(filas)
    df.to_parquet(modelos / "metadatos_noticias.parquet", index=False)

    config = {"modelo": "falso", "dimension": DIM, "max_seq_length": 128, "normalizados": True,
              "contenidos": {"estrategia": "promedio de fragmentos", "palabras_por_fragmento": 80,
                             "max_fragmentos": 12}}
    (modelos / "config_embeddings.json").write_text(json.dumps(config), encoding="utf-8")

    # Embeddings generados con las MISMAS funciones que usa la API (equivalentes a la libreta)
    from app.procesamiento import embedding_contenido, embedding_titulo
    modelo = SentenceTransformerFalso()
    emb_t = np.vstack([embedding_titulo(modelo, t) for t in df["titulo"]])
    emb_c = np.vstack([embedding_contenido(modelo, c, 80, 12) for c in df["contenido"]])
    np.save(modelos / "emb_titulos.npy", emb_t)
    np.save(modelos / "emb_contenidos.npy", emb_c)

    terminos = {cat: [{"termino": p, "importancia": round(0.05 - 0.004 * k, 5)} for k, p in enumerate(VOCAB[cat])]
                for cat in CATEGORIAS}
    (modelos / "terminos_por_categoria.json").write_text(json.dumps(terminos, ensure_ascii=False), encoding="utf-8")

    frases = [c.split() for c in df["contenido"]] * 3
    Word2Vec(frases, vector_size=100, min_count=1, seed=1, workers=1).wv.save(str(modelos / "word2vec_noticias.kv"))

    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(emb_c)
    kmeans = KMeans(n_clusters=4, n_init=5, random_state=42).fit(emb_c)
    grupos_por_algoritmo = {"kmeans": kmeans.labels_, "jerarquico": (kmeans.labels_ + 1) % 4}
    for nombre, grupos in grupos_por_algoritmo.items():
        centroides = np.vstack([emb_c[grupos == g].mean(axis=0) for g in range(4)])
        datos = {
            "algoritmo": nombre, "representacion": "Embeddings contenidos", "n_clusters": 4,
            "metricas": {"silhouette": 0.1, "ARI": 0.4, "NMI": 0.4}, "varianza_pca_%": [12.6, 8.8],
            "categorias": CATEGORIAS,
            "grupos": [{"cluster": g, "noticias": int((grupos == g).sum()), "terminos": ["a", "b"],
                        "centro_2d": [float(c) for c in pca.transform(centroides[[g]])[0]]} for g in range(4)],
            "noticias": [{"indice": i, "id": df["id"][i], "titulo": df["titulo"][i], "categoria": df["categoria_corta"][i],
                          "cluster": int(g), "x": float(x), "y": float(y)}
                         for i, (g, (x, y)) in enumerate(zip(grupos, coords))],
        }
        (modelos / f"clusters_{nombre}.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
        np.save(modelos / f"centroides_{nombre}.npy", centroides.astype(np.float32))
    joblib.dump(pca, modelos / "pca_2d.joblib")
    joblib.dump(kmeans, modelos / "kmeans_final.joblib")
    (modelos / "umbrales_similitud.json").write_text(json.dumps({"Embeddings contenidos": {"p95": 0.68}}))

    from PIL import Image
    for cat in CATEGORIAS:
        Image.new("RGB", (40, 20), "white").save(nubes / f"nube_{cat}.png")
    return df


@pytest.fixture(scope="session")
def datos(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("recursos")
    return carpeta, _crear_recursos(carpeta)


@pytest.fixture(scope="session")
def cliente(datos):
    carpeta, _ = datos
    os.environ["CARPETA_RECURSOS"] = str(carpeta)
    os.environ["MODELO_SPACY"] = os.getenv("MODELO_SPACY_PRUEBAS", "no_existe")   # sin spaCy en las pruebas
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:      # "with" ejecuta la carga de recursos al arrancar
        yield c


@pytest.fixture(scope="session")
def df(datos):
    return datos[1]
