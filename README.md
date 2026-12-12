# LogiAndes · Asistente de despacho para Quito

Proyecto final del Semillero de Inteligencia Artificial 2026, Equipo 1. El asistente consulta la normativa de LogiAndes, ubica mercados, interpreta notas de pedido y planifica despachos sobre el grafo de OpenStreetMap incluido. La interfaz está disponible en consola y en un notebook.

**Integrantes confirmados**

- Alex Tumbaco
- Erick Vazques
- Carlos Paredes
- Cristhian Ochoa

## Instalación en Windows

Abre PowerShell en la carpeta donde están `main.py` y `requirements.txt`. La versión verificada es **Python 3.14.8**. Crea el entorno en una ruta corta para evitar errores de Windows al instalar archivos de JupyterLab en carpetas anidadas.

```powershell
$venv = Join-Path $env:USERPROFILE 'logi-venv'
python --version
python -m venv $venv
& "$venv\Scripts\python.exe" -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
notepad .env
```

Si `python` abre Microsoft Store o apunta a otro intérprete, usa la ruta del Python instalado para crear el entorno. En el equipo de Alex, el comando que funcionó fue:

```powershell
& 'C:\Users\pc\AppData\Local\Programs\Python\Python314\python.exe' -m venv $venv
```

Guarda tu clave de Google AI Studio en `.env`, en la línea `GOOGLE_API_KEY=`. Gemini se usa para el chat, la lectura de imágenes y los embeddings, por lo que esos flujos requieren conexión a internet. En el primer uso de cada colección, Chroma crea el índice local en `chroma_db/`. El grafo se carga desde el archivo incluido.

## Ejecutar el proyecto

Si abriste otra sesión de PowerShell, vuelve a asignar `$venv = Join-Path $env:USERPROFILE 'logi-venv'` antes de ejecutar estos comandos.

**Chat de consola**

```powershell
& "$venv\Scripts\python.exe" main.py
```

Para lanzar la demostración guiada, usa `& "$venv\Scripts\python.exe" main.py --demo`. La demo calcula la ruta del enunciado y solicita guardar un despacho de ejemplo.

**Notebook en VS Code**

Abre `chat_logiandes_zhack.ipynb` en la carpeta del proyecto con las extensiones **Python** y **Jupyter**, selecciona `%USERPROFILE%\logi-venv\Scripts\python.exe` como kernel. Si no aparece en la lista, selecciona el intérprete por ruta y ejecuta la celda de código. La celda inicializa un chat nuevo cada vez que se ejecuta. El botón **Abrir último mapa** está disponible después del primer cálculo guardado.

**Notebook en el navegador**

```powershell
& "$venv\Scripts\python.exe" -m notebook chat_logiandes_zhack.ipynb
```

## Ejemplos

- «¿Cuánto cuesta la multa por parquear en doble fila en la Amazonas?»
- «Lee la nota de pedido `imagenes/nota_pedido_san_roque.png`. Para el 15 de diciembre de 2026 añade 120 cajas para Central, 60 para Santa Clara y 90 para Iñaquito. Salgo a las 05:15 con el LA-02».
- «Abre el mapa» después de calcular un despacho.
- «Registra el despacho. El conductor es Carlos Mena». Si calculaste en modo flota, indica también cuál camión quieres registrar.
- «El 15 de diciembre de 2026 a las 05:15 tengo disponibles LA-01, LA-02 y LA-03. Usa los necesarios para repartir 80 cajas a San Roque, 120 al Central, 60 a Santa Clara y 90 a Iñaquito».

El mapa se guarda en `salidas/mapa_ruta.html` y se actualiza con cada cálculo. El registro se agrega en `salidas/registro_despachos.txt`. Sus duraciones se guardan en horas y el plan de ruta también presenta minutos.

## Arquitectura

```mermaid
flowchart TD
    Chat["Consola o notebook"] --> O["Orquestador con memoria por conversación"]
    O --> N["Normativa · RAG en Chroma"]
    O --> L["Lugares · Chroma y búsqueda léxica"]
    O --> I["Lectura de notas · Gemini"]
    O --> R["Planificador · OpenStreetMap"]
    O --> A["Registro en texto"]
    R --> M["Mapa Folium"]
    R --> A
```

- **Normativa.** Indexa un fragmento por sección y recupera tres resultados para responder con citas.
- **Lugares.** Indexa una ficha por mercado, con las coordenadas en los metadatos. Recupera cinco candidatos y combina la búsqueda vectorial con coincidencias léxicas y desambiguación.
- **Rutas.** Dijkstra calcula distancias sobre el grafo. Clarke-Wright, 2-opt y búsqueda local agrupan y ordenan las visitas. En casos pequeños, la herramienta individual compara la heurística con fuerza bruta. En el escenario de 350 cajas, ambas obtuvieron 39,27 km en la comparación por distancia. El despacho con horarios y prioridades dio 40,38 km, 280 minutos y USD 88,70 estimados.
- **Modelos.** El proyecto usa `gemini-3.5-flash-lite` para el chat y visión, y `gemini-embedding-2-preview` para los embeddings. La generación usa la configuración de muestreo predeterminada del modelo. El prompt recibe resultados recuperados y resúmenes de ruta. Las fichas completas y el grafo se procesan fuera del prompt.
- **Registro.** Usa la fecha, las paradas, la carga y las métricas del plan apto de la conversación. El conductor debe aportarlo el usuario. La asignación y escritura de IDs se protege entre hilos de un mismo proceso.
- **Errores del chat.** Si falla la inicialización o una consulta, la interfaz muestra un mensaje y permite intentarlo de nuevo.

## Alcance de las reglas

El calendario de feriados incorporado corresponde a Quito en 2026. La detección por tramo usa las avenidas y el túnel identificables en el grafo. Las solicitudes excepcionales para ingresar a Zona A se explican según la normativa y se planifican dentro del horario habitual. Las duraciones y costos son estimaciones del escenario según el contexto.

## Pruebas de recuperación y decisiones de ingeniería

### Comparación de `top_k`

En una prueba local con las 51 fichas originales se compararon `k=1` y `k=5` usando la parte léxica del buscador. Para cada consulta se comprobó si el mercado correcto aparecía primero o si había varias coincidencias cercanas que requerían aclaración.

| Consulta | Primer candidato con `k=1` | Resultado relevante con `k=5` |
|---|---|---|
| `San` | San Juan | San Juan, San Roque, San Antonio de Pichincha y San Francisco empatan en el puntaje léxico. |
| `san rroque` | San Roque | San Roque queda primero pese a la errata. |
| `Inaquito` | Iñaquito | Iñaquito queda primero pese a la falta de tilde. |

Para este conjunto, `k=5` conserva las alternativas de «San» y permite pedir una aclaración. En los otros dos casos, `k=1` ya recuperaba el mercado esperado. La configuración del proyecto usa `TOP_K_LUGARES=5` y `TOP_K_NORMATIVA=3`.

**Caso de fallo semántico simulado.** En una prueba de degradación con los embeddings deterministas de la suite y una colección Chroma temporal, la consulta `san rroque` recuperó **Alangasí** como primer resultado al ordenar solo por similitud vectorial. El ranking léxico del proyecto ubicó **San Roque** primero. En producción, el buscador combina ambos puntajes y el orquestador solicita aclaración cuando el resultado es ambiguo. La medición anterior corresponde a la parte léxica y a una simulación controlada.

### Prueba de búsqueda de lugares con embeddings de Gemini

El notebook compara la similitud entre los embeddings de cada consulta y los de los lugares registrados en Quito. Con `k=1`, la búsqueda devuelve el mejor candidato (el primero de cada fila). Con `k=5`, muestra los cinco primeros (la fila completa), ordenados de mayor a menor similitud.

| Consulta | 1.º | 2.º | 3.º | 4.º | 5.º |
| --- | --- | --- | --- | --- | --- |
| `San` | San Juan (0.718) | San Francisco (0.711) | San Antonio de Pichincha (0.709) | San Roque (0.708) | Solanda (0.300) |
| `san rroque` | San Roque (0.776) | San Francisco (0.567) | San Juan (0.552) | San Antonio de Pichincha (0.428) | Toctiuco (0.352) |
| `Inaquito` | Iñaquito (0.835) | Rumiñahui (0.590) | Quito Sur (0.587) | Ciudadela Ibarra (0.418) | Bellavista (0.412) |

La consulta `San` es ambigua: apenas 0.010 puntos separan al primer candidato del cuarto. Aunque San Juan encabeza la lista, conviene pedir una aclaración antes de elegir el lugar.

### Contexto, modelo y costo de la conversación

- **Contexto.** Las 51 fichas suman 19.783 caracteres y el grafo suma 24.382.781 caracteres. Como aproximación de escala, al dividir por cuatro serían unos 4.946 y 6,1 millones de tokens, respectivamente. El tokenizador real puede producir otros valores. El orquestador recibe únicamente el contexto recuperado y las salidas de las herramientas. El planificador procesa el grafo localmente.
- **Modelo y prompt.** Gemini 3.5 Flash-Lite coordina herramientas y lee notas con imagen. Se usa su configuración de muestreo predeterminada. El prompt incluye ejemplos de ruta individual y de flota, más instrucciones para pedir datos faltantes y conservar alertas del planificador.
- **Ejemplo de costo.** Con 10.000 tokens de entrada y 2.000 tokens de salida acumulados entre las llamadas de una conversación, la generación costaría **USD 0,008** en el nivel estándar de pago, usando USD 0,30 y USD 2,50 por millón de tokens, respectivamente. Los volúmenes son ilustrativos. Los embeddings, la indexación inicial y cualquier otra operación se calculan aparte. El gasto real depende del uso facturado. [Tarifas de Gemini API](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

