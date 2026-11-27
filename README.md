
# CuatrIAada 🎳

### Análisis de bolos cuatreada mediante visión artificial

CuatrIAada es un proyecto gratuito y experimental desarrollado en Python para analizar tiradas de bolos de la modalidad asturiana de cuatreada.

Utiliza técnicas de visión artificial para detectar bolos derribados, seguir la trayectoria de la bola y generar un marcador dinámico con la puntuación estimada.

**Versión actual: 0.1.0 — Prototipo funcional**

## Características

- Análisis de tiradas a partir de vídeo.
- Identificación de la modalidad MANO o PULGAR.
- Detección de bolos derribados.
- Estimación del orden de caída.
- Seguimiento de la trayectoria de la bola.
- Detección de cruces válidos de cuatreada.
- Clasificación de PARADA y PASADA.
- Cálculo de puntuación provisional.
- Generación de un vídeo con marcador dinámico.
- Exportación de imágenes e informes JSON.

Todo el procesamiento se realiza localmente, sin servicios de pago ni conexiones obligatorias a Internet.

## Tecnologías

- Python
- OpenCV
- NumPy

## Estructura del proyecto

```text
CuatrIAda/
├── src/
│   ├── main.py
│   ├── deteccion.py
│   ├── puntuacion.py
│   └── marcador.py
├── calibraciones/
├── videos/
├── resultados/
├── .gitignore
├── requirements.txt
└── README.md
```

### Módulos principales

- `main.py`: coordina el análisis completo.
- `deteccion.py`: procesa las imágenes y detecta los acontecimientos de la tirada.
- `puntuacion.py`: aplica las reglas de puntuación implementadas.
- `marcador.py`: genera la representación visual y el marcador dinámico.

La carpeta `calibraciones/` contiene los datos geométricos y visuales del escenario utilizado durante el desarrollo.

## Instalación

Se recomienda utilizar Python 3.10 o posterior.

Clonar el repositorio:

```bash
git clone URL_DEL_REPOSITORIO
cd CuatrIAda
```

Crear un entorno virtual:

```bash
python3 -m venv .venv
```

Activarlo en macOS o Linux:

```bash
source .venv/bin/activate
```

Instalar las dependencias:

```bash
python -m pip install -r requirements.txt
```

## Preparación del vídeo

Crear una carpeta `videos/` en la raíz del proyecto y colocar en ella el vídeo utilizado para el análisis.

El prototipo utiliza actualmente el archivo:

```text
videos/bolos raw.mp4
```

**El vídeo original no se distribuye con el repositorio.**

Las calibraciones actuales corresponden a una cámara y un escenario concretos. Para trabajar con otras grabaciones puede ser necesario adaptar las coordenadas, las siluetas y las zonas de referencia.

## Ejecución

Desde la raíz del proyecto:

```bash
python src/main.py --caso 006
```

También pueden ejecutarse otros intervalos de prueba previamente configurados:

```bash
python src/main.py --caso 003
python src/main.py --caso 004
python src/main.py --caso 005
```

El caso 005 se conserva como ejemplo de una limitación conocida: la oclusión de bolos por personas puede provocar falsos positivos.

### Analizar otro intervalo

El programa permite indicar un nuevo intervalo y una posición inicial de la bola:

```bash
python src/main.py \
    --caso nuevo \
    --inicio 1919 \
    --fin 1925 \
    --semilla 1922 \
    --x 271 \
    --y 287
```

Parámetros:

- `--caso`: identificador de la tirada.
- `--inicio`: instante inicial, en segundos.
- `--fin`: instante final, en segundos.
- `--semilla`: instante donde se identifica la bola.
- `--x`: coordenada horizontal de la bola.
- `--y`: coordenada vertical de la bola.

Por ahora, la selección automática de todas las tiradas de un vídeo completo no está implementada.

## Resultados

CuatrIAada genera los siguientes archivos en `resultados/`:

- Vídeo MP4 con marcador dinámico.
- Imagen JPG con el estado final.
- Informe JSON con detecciones y puntuación.

Los resultados generados se excluyen del repositorio mediante `.gitignore`.

## Reglas de puntuación implementadas

El motor de puntuación utiliza las siguientes reglas:

| Concepto | Puntos |
|---|---:|
| Cada bolo derribado | 1 |
| Bolo central (5), si cae primero | 2 en lugar de 1 |
| Cuatreada GRANDE | +10 |
| Cuatreada MEDIA | +5 |
| Cuatreada PEQUEÑA | +7 |
| PARADA | +3 |
| Entrada válida en caja | +3 |
| Cinca derribada primero | 0 en toda la tirada |

La clasificación de cuatreada depende del lado de juego (MANO o PULGAR) y del primer bolo derribado.

**Importante:** los tres puntos por entrada en caja se asignan actualmente como supuesto provisional. El sistema todavía no comprueba de forma automática que se cumplan todas las condiciones reglamentarias.

La puntuación debe interpretarse como una estimación experimental, no como una decisión arbitral oficial.

## Caso de prueba validado

### Tirada 006

| Dato | Resultado |
|---|---|
| Modalidad | PULGAR |
| Bolos derribados | 5 |
| Orden de caída | 8 → 5 → 2 → 4 → 7 |
| Cuatreada | MEDIA |
| Estado de la bola | PARADA |
| Puntuación provisional | 16 |

Desglose:

- Caja supuesta: 3 puntos.
- Cinco bolos: 5 puntos.
- Cuatreada MEDIA: 5 puntos.
- PARADA: 3 puntos.

**Total provisional: 16 puntos.**

Este caso se utiliza como prueba de integración de los módulos del prototipo.

## Limitaciones conocidas

CuatrIAada se encuentra en fase experimental.

Actualmente:

1. Requiere calibraciones específicas para el escenario y la cámara.
2. Necesita seleccionar el intervalo de vídeo y proporcionar una semilla inicial de seguimiento de la bola.
3. Puede producir falsos positivos cuando una persona oculta los bolos.
4. No verifica automáticamente la entrada reglamentaria en caja.
5. No detecta todos los posibles acontecimientos asociados al biche.
6. No contempla automáticamente todas las causas reglamentarias de nulidad.
7. Puede clasificar algunos acontecimientos como probables cuando la trayectoria no aporta evidencia suficiente.
8. No permite todavía procesar una partida completa de principio a fin sin intervención.

Estas limitaciones se indican expresamente para evitar interpretar los resultados como puntuaciones oficiales.

## Próximos objetivos

- Automatizar la identificación de tiradas dentro de un vídeo completo.
- Mejorar el seguimiento ante oclusiones.
- Detectar el biche.
- Verificar automáticamente la entrada en caja.
- Ampliar la comprobación de las reglas de juego.
- Facilitar la calibración para otras cámaras y boleras.
- Incorporar más tiradas de prueba.

## Estado del proyecto

**CuatrIAada v0.1.0**

Prototipo funcional de investigación y desarrollo, orientado a explorar el uso de la visión artificial en los bolos asturianos.

El proyecto no sustituye al árbitro ni a las reglas oficiales de la modalidad.


