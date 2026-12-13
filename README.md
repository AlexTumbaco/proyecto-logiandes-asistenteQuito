# LogiAndes · Asistente de despacho para Quito

Proyecto final del Semillero de Inteligencia Artificial 2026, Equipo 1. El asistente consulta la normativa de LogiAndes, ubica mercados, interpreta notas de pedido y planifica despachos sobre el grafo de OpenStreetMap incluido. La interfaz está disponible en consola y en un notebook.

**Integrantes**

- Alex Tumbaco
- Erick Vazques
- Carlos Paredes

**Link del video** [Demostración de LogiAndes](https://drive.google.com/file/d/1x_z0vu_fjAC6wWLazEhPsHyv_U_69yr6/view?usp=sharing)

## Instalación y ejecución en Windows

### 1. Requisitos previos

Antes de iniciar, asegúrate de tener instalado:

- **Python 3.14.8 o 3.12.10 (version verificada)**, versión utilizada para verificar el funcionamiento del proyecto.
- **PowerShell**, disponible en Windows.
- **Visual Studio Code** y las extensiones Python y Jupyter, si deseas utilizar el notebook.
- Una clave de **Google AI Studio**, necesaria para utilizar los modelos Gemini.

Abre PowerShell desde la carpeta del proyecto, donde se encuentran `main.py` y `requirements.txt`.

### 2. Crear el entorno virtual (primera instalación)

Para evitar conflictos entre las bibliotecas de Python de otros proyectos, se utiliza un entorno virtual independiente. En este proyecto se crea en una ubicación externa a la carpeta del repositorio.

Primero, define la ruta del entorno:

```powershell
$venv = Join-Path $env:USERPROFILE 'logi-venv'
```

Comprueba qué versión de Python está utilizando PowerShell:

```powershell
python --version
```

Crea el entorno virtual:

```powershell
python -m venv $venv
```

Si el comando `python` no reconoce la versión deseada o abre Microsoft Store, puedes utilizar directamente la ruta del intérprete instalado. Por ejemplo, para Python 3.14:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe" -m venv $venv
```

Esta ruta utiliza la carpeta del usuario de Windows, por lo que no necesitas reemplazar manualmente el nombre del usuario.

Comprueba que el entorno se haya creado correctamente:

```powershell
& "$venv\Scripts\python.exe" --version
```

### 3. Instalar las dependencias

**Opcional: actualizar pip**, el administrador de paquetes de Python. No es obligatorio para instalar las dependencias del proyecto:

```powershell
& "$venv\Scripts\python.exe" -m pip install --upgrade pip
```

Instala las bibliotecas necesarias para el funcionamiento del proyecto:

```powershell
& "$venv\Scripts\python.exe" -m pip install -r requirements.txt
```

Comprueba que no existan dependencias incompatibles:

```powershell
& "$venv\Scripts\python.exe" -m pip check
```

Si la instalación fue correcta, aparecerá el mensaje:

```text
No broken requirements found.
```

También puedes comprobar que las principales bibliotecas se importen correctamente:

```powershell
& "$venv\Scripts\python.exe" -c "import langchain, langgraph, langchain_google_genai, chromadb, osmnx, networkx, numpy, sklearn, folium; print('Todas las bibliotecas principales se importaron correctamente')"
```

### 4. Configurar la clave de Gemini

El proyecto utiliza Gemini para el chat, la lectura de imágenes y la generación de embeddings, por lo que estos servicios requieren conexión a internet.

Si todavía no existe el archivo `.env`, créalo a partir de la plantilla:

```powershell
Copy-Item .env.example .env
```

Abre el archivo para configurarlo:

```powershell
notepad .env
```

Agrega tu clave de Google AI Studio en la variable correspondiente:

```text
GOOGLE_API_KEY=tu_clave_de_api
```

Guarda los cambios y cierra el editor. No compartas el archivo `.env` ni publiques tu clave en GitHub.

### 5. Iniciar el asistente en consola

Una vez instalado el entorno y configurada la clave, puedes iniciar el asistente.

Si cerraste PowerShell o abriste una terminal nueva, primero vuelve a definir la ruta del entorno:

```powershell
$venv = Join-Path $env:USERPROFILE 'logi-venv'
```

Después, ejecuta:

```powershell
& "$venv\Scripts\python.exe" main.py
```

Si todo se inicia correctamente, aparecerá:

```text
=== LogiAndes Asistente (escribe 'salir' para terminar) ===

Tú:
```

En ese momento puedes escribir tus consultas sobre normativa, mercados, notas de pedido y planificación de despachos.

Para finalizar la conversación, escribe:

```text
salir
```

**Demostración guiada**

También puedes ejecutar el modo de demostración:

```powershell
& "$venv\Scripts\python.exe" main.py --demo
```

Este modo permite ejecutar el escenario de demostración incluido en el proyecto.

### 6. Ejecutar el notebook 'chat_logiandes_interfaz'w en Visual Studio Code

Para utilizar la interfaz interactiva:

1. Abre la carpeta del proyecto en Visual Studio Code.
2. Abre el archivo `chat_logiandes_interfaz.ipynb`.
3. Comprueba que estén instaladas las extensiones **Python** y **Jupyter**.
4. Selecciona el kernel de Python correspondiente al entorno virtual:

   ```text
   %USERPROFILE%\logi-venv\Scripts\python.exe
   ```

5. Si no aparece en la lista, selecciona la opción para elegir un intérprete por su ruta y busca el ejecutable dentro de `logi-venv\Scripts`.
6. Ejecuta las celdas del notebook en orden.

La primera celda inicializa una conversación nueva cada vez que se ejecuta. Después de realizar un cálculo de ruta, estará disponible el botón **Abrir último mapa**.

### 7. Ejecutar el notebook en el navegador

Si prefieres utilizar Jupyter Notebook desde el navegador, abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
$venv = Join-Path $env:USERPROFILE 'logi-venv'
& "$venv\Scripts\python.exe" -m notebook chat_logiandes_interfaz.ipynb
```

Se iniciará el servidor de Jupyter y podrás acceder al notebook desde el navegador.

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
