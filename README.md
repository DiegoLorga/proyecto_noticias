# Proyecto de noticias: API (sección 6) y aplicación web (sección 7) con Docker

Sistema para explorar relaciones semánticas entre 1,200 noticias de El País (MLSUM). La **libreta** (sección 5)
entrena y exporta los modelos; esta carpeta los **sirve** mediante dos contenedores:

| Contenedor | Qué hace | Dirección |
|---|---|---|
| `noticias-api` | API REST con FastAPI (servicios 6.1 a 6.8) | http://localhost:8000/docs |
| `noticias-web` | Aplicación web (sección 7) servida con nginx | http://localhost:8080 |

```
proyecto_noticias/
├── docker-compose.yml          ← levanta los dos contenedores (CPU, funciona en cualquier equipo)
├── docker-compose.gpu.yml      ← complemento opcional para usar una GPU NVIDIA
├── api/
│   ├── Dockerfile              ← imagen de la API (Python 3.12, PyTorch CPU, modelo incluido)
│   ├── requirements.txt        ← mismas versiones que Colab (requirements_modelos.txt de 5.7)
│   ├── app/
│   │   ├── main.py             ← servicios (endpoints)
│   │   ├── recursos.py         ← carga de modelos y datos al arrancar
│   │   ├── procesamiento.py    ← limpieza, embeddings y métricas (idénticos a la libreta)
│   │   └── esquemas.py         ← formato de entradas y salidas
│   ├── tests/                  ← pruebas automáticas (36)
│   └── recursos/               ← AQUÍ va el contenido de resultados_5_7.zip
└── web/
    ├── Dockerfile, nginx.conf  ← nginx entrega la web y reenvía /api/ al contenedor de la API
    ├── index.html              ← estructura de la aplicación (4 pestañas)
    ├── css/estilos.css
    ├── js/
    │   ├── app.js              ← pestañas, estado de la API y navegación entre secciones
    │   ├── api.js              ← llamadas a la API, colores y utilidades compartidas
    │   ├── busqueda.js         ← 7.1 búsqueda de noticias similares
    │   ├── agrupamiento.js     ← 7.2 exploración de agrupamientos (Plotly)
    │   ├── grafo.js            ← 7.3 grafo de relaciones (Cytoscape.js)
    │   └── vocabulario.js      ← términos, nubes y palabras similares (6.1, 6.2, 6.5, 6.6)
    └── lib/                    ← Plotly 4.3.1 y Cytoscape 3.35.1 incluidos (la web funciona sin internet)
```

## Cómo funciona con Docker

- **Imagen**: una "plantilla" con Python, las librerías y el modelo de Sentence Transformers ya descargado.
  Se construye una vez con `docker compose build`.
- **Contenedor**: la imagen en ejecución. Al arrancar, la API carga los archivos de `recursos/` una sola vez y queda
  respondiendo en el puerto 8000.
- **Volumen**: la carpeta `api/recursos/` de tu computadora se ve dentro del contenedor como `/app/recursos`.
  Los datos no se copian a la imagen: si vuelves a exportar desde Colab, basta con reiniciar el contenedor.
- **Red interna**: los contenedores se ven entre sí por su nombre. nginx reenvía `http://localhost:8080/api/...`
  a `http://api:8000/...`.

## Paso a paso

**1. Instalar Docker.** En Windows o Mac, Docker Desktop (https://www.docker.com/products/docker-desktop/); en
Windows requiere WSL 2, que el instalador activa. En Linux: `sudo apt install docker.io docker-compose-plugin`.
Comprueba con `docker --version`. Asigna al menos **4 GB de RAM** a Docker (Docker Desktop → Settings → Resources).

**2. Copiar los resultados de la libreta.** Descomprime `resultados_5_7.zip` dentro de `api/recursos/`:
```
api/recursos/
├── models/      (config_embeddings.json, emb_*.npy, metadatos_noticias.parquet, word2vec_noticias.kv,
│                 terminos_por_categoria.json, clusters_*.json, centroides_*.npy, pca_2d.joblib, ...)
├── figuras/nubes/nube_<categoria>.png
└── data/
```

**3. Construir y arrancar.** Desde la carpeta `proyecto_noticias/`:
```bash
docker compose up --build
```
La primera construcción tarda entre 5 y 15 minutos (descarga PyTorch, las librerías y el modelo de 1.1 GB) y la
imagen ocupa unos 3 GB. Las siguientes veces arranca en segundos. La API está lista cuando aparece en consola
`Listo: 1200 noticias...`; la web espera a que la API esté lista (healthcheck).

**4. Probar.**
- Documentación interactiva: http://localhost:8000/docs (cada servicio tiene un botón *Try it out*).
- Página de prueba: http://localhost:8080

### Opcional: usar la GPU NVIDIA

Por defecto la API usa la CPU, así funciona en cualquier computadora (incluida la de quien revise el proyecto).
Si tienes una GPU NVIDIA, puedes activarla con el archivo complementario `docker-compose.gpu.yml`.

**Qué se acelera:** solo el cálculo del embedding del texto que escribe el usuario. Los embeddings de las 1,200
noticias ya vienen calculados de Colab. La diferencia se nota sobre todo en 6.4 y en `/clusters/{algoritmo}/ubicar`
con textos largos (hasta 12 fragmentos por consulta). El resto de los servicios responde igual de rápido en CPU.

**Requisitos en Windows 11:**
1. Controlador NVIDIA actualizado (GeForce Experience o https://www.nvidia.com/drivers). **No** hace falta instalar
   CUDA ni nada dentro de WSL: Docker Desktop usa el controlador de Windows.
2. Docker Desktop con el motor WSL 2 (Settings → General → *Use the WSL 2 based engine*, activado por defecto).
3. En PowerShell, ejecuta `nvidia-smi` y mira **CUDA Version** (arriba a la derecha):
   - 13.0 o mayor → deja `TORCH_INDEX: cu130` en `docker-compose.gpu.yml`.
   - 12.8 o 12.9 → cámbialo a `cu128`.
   - Menor → actualiza el controlador.

**Arrancar con GPU:**
```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```
La primera construcción tarda más que la de CPU, porque PyTorch con CUDA pesa unos 3 GB más.

**Comprobar que la usa:** abre http://localhost:8000/salud; debe decir `"dispositivo": "cuda"` y el nombre de tu GPU.
También aparece en `docker compose logs api` (`... en cuda (NVIDIA GeForce RTX ...)`). Si dice `cpu`, el contenedor no
ve la GPU: revisa los requisitos anteriores.

Para volver a CPU, arranca solo con `docker compose up`.

**Comandos útiles**

| Acción | Comando |
|---|---|
| Arrancar en segundo plano | `docker compose up -d` |
| Ver mensajes de la API | `docker compose logs -f api` |
| Ver estado | `docker compose ps` |
| Reiniciar tras exportar de nuevo desde Colab | `docker compose restart api` |
| Reconstruir tras cambiar el código | `docker compose up --build` |
| Detener | `docker compose down` |

## Aplicación web (sección 7)

Abre http://localhost:8080. Tiene cuatro pestañas; desde cualquier resultado se puede saltar a las demás
("Ver en el mapa", "Explorar en el grafo", "Buscar similares").

### 7.1 Búsqueda de similares
- Cuadro de texto para el título o el contenido de una noticia, número N de resultados y métrica
  (coseno, producto punto, euclidiana o Manhattan).
- Dos columnas de resultados: **A. por títulos** (servicio 6.3) y **B. por contenidos** (servicio 6.4), que se
  consultan a la vez.
- Cada resultado muestra título (enlace a El País), categoría, fuente, fecha, descripción, el contenido completo
  (desplegable) y el porcentaje de similitud con una barra. En las métricas de distancia se muestra la distancia.

### 7.2 Agrupamientos
- Selector de algoritmo: K-means o jerárquico aglomerativo (servicios 6.7 y 6.8).
- **Gráfica 1**: noticias en las coordenadas PCA coloreadas por el grupo asignado; la leyenda muestra los
  términos de cada grupo. **Gráfica 2**: las mismas coordenadas coloreadas por categoría original.
- Se puede **seleccionar** una noticia del conjunto (buscador por título) o **introducir** una nueva: se ubica en el
  plano con el mismo PCA (★), se le asigna grupo y se marcan sus vecinas más cercanas (◯) en ambas gráficas.
- Al hacer clic en cualquier punto se muestran sus metadatos (título, categoría, fecha, fuente, grupo en ambos
  algoritmos, descripción y contenido).
- Panel de composición: qué categorías originales cayeron en cada grupo, y las métricas Silhouette, ARI y NMI.

### 7.3 Grafo de relaciones
1. Noticia inicial: se elige del conjunto o se introduce un texto (estrella; amarilla si es texto introducido).
2. Se agregan sus N noticias más similares como nodos y se redibuja el layout.
3. Se crea una arista entre **cada par** de nodos cuya similitud coseno supera el **umbral** (deslizador). El umbral
   inicial es el percentil 95 calculado en la 5.5 (0.681 en contenidos, 0.386 en títulos).
4. El peso de cada arista se muestra como etiqueta; el grosor y la intensidad del color crecen con la similitud.
5. Al hacer clic en un nodo se muestran su título, contenido, fuente, fecha y la lista de noticias relacionadas
   (enlaces que llevan a ese nodo), y se agregan sus N más similares. No se agregan nodos repetidos.
6. Los nodos se colorean por categoría original; los ya expandidos tienen borde oscuro.

Opciones: comparar por contenidos o títulos, "conectar siempre con la noticia que las trajo" (línea punteada si
la similitud no supera el umbral, para que ningún nodo quede suelto), mostrar u ocultar pesos, reordenar,
descargar el grafo como imagen PNG y limpiar.

### Términos y palabras
Gráfica de los términos más representativos y nube de palabras por categoría (6.1 y 6.2), palabras similares con
Word2Vec, gráfica del vector de la palabra y similitud entre dos palabras (6.5 y 6.6).

## Servicios de la API

| Sección | Método y ruta | Entrada | Salida |
|---|---|---|---|
| 6.1 | `GET /terminos/{categoria}?n=15` | categoría, cantidad (1–200) | términos e importancia TF-IDF |
| 6.2 | `GET /nube/{categoria}` | categoría (+ opcionales: `n_terminos`, `ancho`, `alto`, `colormap`, `precalculada`) | imagen PNG |
| 6.3 | `POST /similares/titulos` | `{"texto", "n", "metrica"}` | N noticias, de mayor a menor similitud |
| 6.4 | `POST /similares/contenidos` | `{"texto", "n", "metrica"}` | N noticias, de mayor a menor similitud |
| 6.5 | `GET /palabras/{palabra}/vector` | palabra | vector de 100 dimensiones |
| 6.6 | `GET /palabras/{palabra}/similares?n=10` | palabra, N | palabras y similitud |
| 6.7 | `GET /clusters/kmeans` | — | grupo y coordenadas PCA por noticia, grupos, métricas, ejes |
| 6.8 | `GET /clusters/jerarquico` | — | igual que 6.7 (jerárquico, Ward) |

Servicios adicionales para la sección 7:

| Ruta | Para qué |
|---|---|
| `POST /clusters/{algoritmo}/ubicar` | 7.2: ubica una noticia nueva en el plano PCA, le asigna grupo y devuelve sus vecinas |
| `GET /noticias/{indice}` | 7.2 y 7.3: metadatos de una noticia (al seleccionarla en la gráfica o el grafo) |
| `GET /noticias/{indice}/similares?n=5` | 7.3: N vecinas de un nodo del grafo |
| `POST /grafo/aristas` | 7.3: aristas entre los nodos del grafo cuya similitud supera el umbral |
| `GET /palabras/similitud?a=cine&b=película` | similitud entre dos palabras |
| `GET /categorias`, `/metricas`, `/umbrales`, `/salud` | información general |

### Métricas de similitud (6.3 y 6.4)

| `metrica` | Qué mide | Orden |
|---|---|---|
| `coseno` (predeterminada) | ángulo entre vectores | mayor = más similar |
| `producto_punto` | igual al coseno, porque los vectores tienen norma 1 | mayor = más similar |
| `euclidiana` | distancia en línea recta (mismo orden que el coseno con norma 1) | menor distancia = más similar |
| `manhattan` | suma de diferencias absolutas (orden distinto al coseno) | menor distancia = más similar |

Cada resultado trae `similitud` (siempre "mayor = más parecido", con la que se ordena) y, en las métricas de
distancia, también `distancia`. Para estas métricas, `similitud = 1 / (1 + distancia)`.

### Detalles de procesamiento

- **6.3:** el texto se codifica completo, igual que los títulos en la libreta.
- **6.4:** el texto se limpia con `quitar_ruido` y se divide en fragmentos de 80 palabras (máximo 12); se codifica cada
  fragmento, se promedian y se normaliza. Es exactamente el procedimiento de la libreta: hay una prueba que lo verifica.
- **6.5 y 6.6:** el vocabulario de Word2Vec son lemas. Si la palabra no existe tal cual, la API prueba con su lema
  usando spaCy ("películas" → "película"); el campo `palabra_usada` indica cuál se usó.
- **6.7 y 6.8:** los agrupamientos se calcularon en la libreta (5.6) y la API solo los lee: no se recalculan en cada
  consulta, como permite el enunciado.

### Ejemplos con curl

```bash
curl "http://localhost:8000/terminos/politica?n=5"
curl "http://localhost:8000/nube/cultura" --output nube_cultura.png
curl -X POST http://localhost:8000/similares/titulos -H "Content-Type: application/json" \
     -d '{"texto": "El gobierno anuncia una nueva inversión en infraestructura educativa", "n": 5, "metrica": "coseno"}'
curl -X POST http://localhost:8000/similares/contenidos -H "Content-Type: application/json" \
     -d '{"texto": "La Fiscalía pide prisión para los detenidos...", "n": 5, "metrica": "euclidiana", "max_caracteres_contenido": 300}'
curl "http://localhost:8000/palabras/gobierno/vector"
curl "http://localhost:8000/palabras/universidad/similares?n=5"
curl "http://localhost:8000/clusters/kmeans?incluir_noticias=false"
curl "http://localhost:8000/clusters/jerarquico"
```
En Windows (PowerShell), usa `curl.exe` en lugar de `curl`, o prueba directamente desde http://localhost:8000/docs.

## Pruebas automáticas

36 pruebas cubren todos los servicios, los errores de entrada y que el embedding de contenidos coincida con la libreta.
Usan datos y un modelo simulados, así que no necesitan `recursos/` ni descargar nada grande.

Dentro de Docker (no hace falta instalar Python en tu computadora):
```bash
docker compose run --rm --no-deps -v ./api/tests:/app/tests api sh -c "pip install -q pytest httpx && python -m pytest -q tests"
```
Fuera de Docker:
```bash
cd api
pip install -r tests/requirements-pruebas.txt
python -m pytest -q
```

## Problemas comunes

| Síntoma | Causa y solución |
|---|---|
| `No existe /app/recursos/models` | Falta descomprimir `resultados_5_7.zip` en `api/recursos/` (deben quedar `models/` y `figuras/` directamente ahí). |
| `could not select device driver "nvidia"` | Docker no ve la GPU: actualiza el controlador NVIDIA y Docker Desktop, y confirma que usa WSL 2. Mientras tanto, arranca sin `docker-compose.gpu.yml`. |
| `/salud` dice `"dispositivo": "cpu"` usando el archivo de GPU | La versión de CUDA de PyTorch es mayor que la que admite tu controlador: cambia `TORCH_INDEX` a `cu128` o actualiza el controlador. |
| El contenedor se reinicia o termina con código 137 | Falta memoria: asigna 4 GB o más a Docker. |
| `port is already allocated` | Otro programa usa el puerto 8000 u 8080: cambia el número de la izquierda en `docker-compose.yml` (por ejemplo `"8001:8000"`). |
| La web dice "No se pudo conectar con la API" | La API sigue cargando o falló: revisa `docker compose logs api`. |
| Error al cargar `word2vec_noticias.kv` o un `.joblib` | Versiones distintas a las de Colab: compara `requirements.txt` con `models/requirements_modelos.txt`. |
| La web no muestra los cambios tras actualizar los archivos | Reconstruye la web con `docker compose up --build web` y recarga el navegador con Ctrl + F5. |
| El grafo no muestra aristas | El umbral es más alto que la similitud entre los nodos: bájalo con el deslizador o deja activada la opción "conectar siempre con la noticia que las trajo". |
| `/palabras/...` responde 404 | La palabra no aparece al menos 5 veces en el corpus. Prueba otra forma (singular, infinitivo). |
