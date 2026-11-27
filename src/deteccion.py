
#!/usr/bin/env python3
"""CuatrIAada V12.1: analizador integral, con referencia local de bolos.

Uso caso 006:
  ./.venv/bin/python src/analizar_tirada_v121.py --caso 006

No escribe ni modifica calibraciones. No codifica resultados reales.
"""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parent.parent
RESULTADOS = BASE / "resultados"
CALIBRACIONES = BASE / "calibraciones"
VIDEO = BASE / "videos" / "bolos raw.mp4"
REFERENCIA_ANTIGUA = CALIBRACIONES / "tirada_59_39.jpg"
SILUETAS = CALIBRACIONES / "siluetas_bolos.json"
CASTRO = CALIBRACIONES / "puntos_castro.json"
ALAMBRES = CALIBRACIONES / "alambres_v104.json"
ZONAS = CALIBRACIONES / "zonas_cuatreada_v10.json"

CASOS = {
    "003": dict(inicio=4880, fin=4886, semilla=4883.5, x=417, y=267),
    "006": dict(inicio=1919, fin=1925, semilla=1922, x=271, y=287),
}

# BOLOS: referencia anterior al impacto.
# No utilizamos informacion del resultado real.
REFERENCIA_FRAMES = 10
UMBRAL_PIXEL = 25
UMBRAL_EVENTO = 20.0
UMBRAL_FINAL = 32.0
CONSECUTIVOS_EVENTO = 3
CONSECUTIVOS_FINAL = 8
FRACTION_POST = 0.60
SEGUNDOS_POST = 1.0

# BOLA: mantener la logica V12/V11.10.
UMBRAL_MOVIMIENTO = 18
AREA_MIN = 4
AREA_MAX = 180
RADIO_SEMILLA = 35
MAX_PASO = 28
MAX_PERDIDOS = 3
MARGEN_EXTERIOR = 50
MAX_PASO_SALIDA = 18
MAX_PASO_FIABLE = 9


# ==========================================
# UTILIDADES
# ==========================================

def leer_json(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        return json.load(f)


def guardar_json(ruta, objeto):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(
            objeto,
            f,
            indent=2,
            ensure_ascii=False
        )


def poligono(datos):
    if isinstance(datos, dict):
        for clave in (
            "puntos",
            "puntos_castro",
            "poligono",
            "vertices",
            "coordenadas",
            "silueta"
        ):
            if clave in datos:
                return poligono(datos[clave])

    arr = np.asarray(datos, dtype=np.int32)

    if (
        arr.ndim != 2
        or arr.shape[1] != 2
        or len(arr) < 3
    ):
        raise ValueError(
            f"Poligono no reconocido: {str(datos)[:120]}"
        )

    return arr


def cargar_siluetas():
    datos = leer_json(SILUETAS)

    for nombre in (
        "siluetas",
        "siluetas_bolos",
        "poligonos",
        "mascaras"
    ):
        if isinstance(datos, dict) and nombre in datos:
            datos = datos[nombre]
            break

    return {
        f"bolo_{i}": poligono(datos[f"bolo_{i}"])
        for i in range(1, 10)
    }


def cargar_zonas():
    datos = leer_json(ZONAS)

    if isinstance(datos, dict) and "zonas" in datos:
        datos = datos["zonas"]

    return {
        k: poligono(v)
        for k, v in datos.items()
    }


def cargar_alambres():
    datos = leer_json(ALAMBRES)

    if isinstance(datos, dict) and "alambres" in datos:
        datos = datos["alambres"]

    return {
        k: np.asarray(v, dtype=float)
        for k, v in datos.items()
    }


def gris(imagen):
    return cv2.GaussianBlur(
        cv2.cvtColor(
            imagen,
            cv2.COLOR_BGR2GRAY
        ),
        (3, 3),
        0
    )


# ==========================================
# LECTURA DEL VIDEO
# ==========================================

def leer_video(inicio, fin):
    if not VIDEO.exists():
        raise FileNotFoundError(
            f"No existe el video: {VIDEO}"
        )

    cap = cv2.VideoCapture(str(VIDEO))

    if not cap.isOpened():
        raise RuntimeError(
            "No se puede abrir el video"
        )

    fps = cap.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        cap.release()
        raise RuntimeError("FPS incorrectos")

    primero = round(inicio * fps)
    ultimo = round(fin * fps)

    cap.set(
        cv2.CAP_PROP_POS_FRAMES,
        primero - 1
    )

    ok, anterior = cap.read()

    if not ok:
        cap.release()
        raise RuntimeError(
            "No se puede leer el intervalo"
        )

    frames = []

    for n in range(primero, ultimo + 1):
        ok, actual = cap.read()

        if not ok:
            break

        frames.append(
            (n, actual.copy(), anterior.copy())
        )

        anterior = actual

    cap.release()

    if not frames:
        raise RuntimeError(
            "No hay fotogramas en el intervalo"
        )

    return frames, fps


# ==========================================
# ANALISIS DE BOLOS - REFERENCIA LOCAL
# ==========================================

def crear_mascaras(siluetas, shape):
    mascaras = {}

    for nombre, puntos in siluetas.items():
        mascara = np.zeros(
            shape[:2],
            dtype=np.uint8
        )

        cv2.fillPoly(
            mascara,
            [puntos],
            255
        )

        mascaras[nombre] = mascara.astype(bool)

    return mascaras


def referencia_local(frames):
    """
    Mediana de los primeros N fotogramas.

    No presupone que los bolos esten en pie.
    Esa condicion debe comprobarse visualmente.
    """
    n = min(
        len(frames),
        REFERENCIA_FRAMES
    )

    pila = np.stack(
        [
            gris(imagen)
            for _, imagen, _ in frames[:n]
        ],
        axis=0
    )

    return np.median(
        pila,
        axis=0
    ).astype(np.uint8)


def fila_cambios(
    imagen_gris,
    referencia,
    mascaras
):
    diferencia = cv2.absdiff(
        imagen_gris,
        referencia
    )

    activados = (
        diferencia >= UMBRAL_PIXEL
    )

    return {
        k: round(
            100.0
            * float(
                np.count_nonzero(
                    activados & mascara
                )
            )
            / max(
                1,
                int(np.count_nonzero(mascara))
            ),
            2
        )
        for k, mascara in mascaras.items()
    }


def racha_confirmada(
    valores,
    umbral,
    cantidad
):
    """
    Devuelve el primer indice de una
    racha consecutiva de cambios.
    """
    consecutivos = 0

    for i, valor in enumerate(valores):
        if valor >= umbral:
            consecutivos += 1
        else:
            consecutivos = 0

        if consecutivos >= cantidad:
            return i - cantidad + 1

    return None


def analizar_bolos(
    frames,
    siluetas,
    fps,
    prefijo
):
    """
    Un candidato a derribo necesita:
      1. Cambio sostenido.
      2. Cambio persistente al final.

    Todavia no prueba que el bolo este
    tumbado. Una oclusion persistente
    puede producir un falso positivo.
    """

    mascaras = crear_mascaras(
        siluetas,
        frames[0][1].shape
    )

    base = referencia_local(frames)

    referencia_ruta = (
        RESULTADOS
        / f"{prefijo}_referencia_local.jpg"
    )

    cv2.imwrite(
        str(referencia_ruta),
        base
    )

    series = {
        nombre: []
        for nombre in siluetas
    }

    csv_ruta = (
        RESULTADOS
        / f"{prefijo}_variaciones_bolos.csv"
    )

    with open(
        csv_ruta,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        escritor = csv.writer(f)

        escritor.writerow(
            ["frame", "segundos"]
            + list(siluetas)
        )

        for numero, imagen, _ in frames:
            valores = fila_cambios(
                gris(imagen),
                base,
                mascaras
            )

            escritor.writerow(
                [
                    numero,
                    round(numero / fps, 4)
                ]
                + [
                    valores[k]
                    for k in siluetas
                ]
            )

            for k, v in valores.items():
                series[k].append(v)

    longitud_post = max(
        CONSECUTIVOS_FINAL,
        round(SEGUNDOS_POST * fps)
    )

    longitud_post = min(
        longitud_post,
        len(frames)
    )

    indices_post = range(
        len(frames) - longitud_post,
        len(frames)
    )

    detalles = {}
    posibles = []

    for nombre, valores in series.items():

        comienzo = racha_confirmada(
            valores,
            UMBRAL_EVENTO,
            CONSECUTIVOS_EVENTO
        )

        post = [
            valores[i]
            for i in indices_post
        ]

        fraccion = (
            sum(
                v >= UMBRAL_FINAL
                for v in post
            )
            / len(post)
        )

        maximo = max(valores)

        post_mediana = float(
            statistics.median(post)
        )

        persistente = (
            fraccion >= FRACTION_POST
        )

        cambio_previo = (
            comienzo is not None
            and comienzo >= min(
                REFERENCIA_FRAMES,
                len(frames)
            )
        )

        candidato = bool(
            persistente and cambio_previo
        )

        inicio_frame = (
            frames[comienzo][0]
            if comienzo is not None
            else None
        )

        detalles[nombre] = {
            "cambio_inicial_pct": valores[0],
            "cambio_maximo_pct": maximo,
            "mediana_ventana_final_pct": round(
                post_mediana,
                2
            ),
            "fraccion_final_modificada": round(
                fraccion,
                3
            ),
            "frame_inicio_cambio": inicio_frame,
            "candidato_derribo": candidato,
            "advertencia": (
                "Confirmacion visual aconsejada: "
                "una oclusion persistente puede "
                "simular derribo"
            )
        }

        if candidato:
            posibles.append(
                (inicio_frame, nombre)
            )

    posibles.sort(
        key=lambda t: (
            t[0],
            int(t[1].split("_")[1])
        )
    )

    orden = [
        nombre
        for _, nombre in posibles
    ]

    frames_eventos = [
        frame
        for frame, _ in posibles
    ]

    orden_sin_empates = (
        len(set(frames_eventos))
        == len(frames_eventos)
    )

    return {
        "metodo": (
            "referencia_local_mediana_"
            "y_cambio_temporal_persistente"
        ),
        "referencia_local": str(referencia_ruta),
        "csv_variaciones": str(csv_ruta),
        "candidatos": orden,
        "cantidad_candidatos": len(orden),
        "orden_estimado": (
            orden
            if orden_sin_empates
            else None
        ),
        "orden_por_revisar": (
            not orden_sin_empates
        ),
        "por_bolo": detalles,
        "nota": (
            "Candidatos, no derribos infalibles. "
            "Validar oclusiones y estado inicial."
        )
    }, base


# ==========================================
# DETECCION DEL LADO: MANO / PULGAR
# ==========================================

def extraer_xy(datos, preferencia=None):
    if isinstance(datos, dict):
        if "x" in datos and "y" in datos:
            return (
                int(datos["x"]),
                int(datos["y"])
            )

        claves = (
            [preferencia] if preferencia else []
        ) + [
            "biche",
            "posicion",
            "punto",
            "coordenadas",
            "base",
            "posicion_biche"
        ]

        for k in claves:
            if k in datos:
                try:
                    return extraer_xy(
                        datos[k]
                    )
                except (
                    ValueError,
                    KeyError,
                    TypeError
                ):
                    pass

    if (
        isinstance(datos, (list, tuple))
        and len(datos) == 2
        and all(
            isinstance(v, (int, float))
            for v in datos
        )
    ):
        return (
            int(datos[0]),
            int(datos[1])
        )

    raise ValueError(
        "Coordenadas del biche no reconocidas"
    )


def contraste_biche(
    imagen,
    referencia,
    xy
):
    x, y = xy
    h, w = imagen.shape[:2]

    x1 = max(0, x - 6)
    x2 = min(w, x + 7)

    y1 = max(0, y - 19)
    y2 = min(h, y)

    roi = cv2.absdiff(
        gris(imagen),
        gris(referencia)
    )[y1:y2, x1:x2]

    return (
        100 * np.mean(roi >= 22)
        if roi.size
        else 0
    )


def detectar_lado(imagen):
    try:
        referencia = cv2.imread(
            str(
                RESULTADOS
                / "fotograma_115_segundos.jpg"
            )
        )

        if (
            referencia is None
            or imagen.shape != referencia.shape
        ):
            raise ValueError(
                "Referencia de biche ausente "
                "o dimension incorrecta"
            )

        pulgar = extraer_xy(
            leer_json(
                CALIBRACIONES / "posiciones_bolos.json"
            ),
            "biche"
        )

        mano = extraer_xy(
            leer_json(
                CALIBRACIONES / "posicion_biche_mano.json"
            )
        )

        a = contraste_biche(
            imagen,
            referencia,
            pulgar
        )

        b = contraste_biche(
            imagen,
            referencia,
            mano
        )

        if a >= 11.94 and b < 10.53:
            lado = "PULGAR"

        elif b >= 10.53 and a < 11.94:
            lado = "MANO"

        else:
            lado = "NO DETERMINADO"

        return {
            "lado": lado,
            "cambio_pulgar": round(a, 2),
            "cambio_mano": round(b, 2)
        }

    except (
        ValueError,
        KeyError,
        TypeError
    ) as error:

        return {
            "lado": "NO DETERMINADO",
            "motivo": str(error)
        }


# ==========================================
# DETECCION DE MOVIMIENTO DE LA BOLA
# ==========================================

def punto_castro(castro, x, y):
    return cv2.pointPolygonTest(
        castro,
        (float(x), float(y)),
        True
    )


def candidatos_movimiento(
    anterior,
    actual,
    castro
):
    diff = cv2.absdiff(
        gris(anterior),
        gris(actual)
    )

    _, mascara = cv2.threshold(
        diff,
        UMBRAL_MOVIMIENTO,
        255,
        cv2.THRESH_BINARY
    )

    mascara = cv2.dilate(
        mascara,
        np.ones(
            (3, 3),
            np.uint8
        ),
        iterations=1
    )

    contornos, _ = cv2.findContours(
        mascara,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    ret = []

    for contorno in contornos:
        area = cv2.contourArea(
            contorno
        )

        if not (
            AREA_MIN <= area <= AREA_MAX
        ):
            continue

        x, y, w, h = cv2.boundingRect(
            contorno
        )

        px = x + w // 2
        py = y + h // 2

        dist = punto_castro(
            castro,
            px,
            py
        )

        if dist < -MARGEN_EXTERIOR:
            continue

        ret.append({
            "x": px,
            "y": py,
            "ancho": w,
            "alto": h,
            "area": round(float(area), 2),
            "distancia_castro": round(
                float(dist),
                2
            )
        })

    return ret


def buscar_semilla(
    candidatos,
    n,
    x,
    y
):
    mejor = None

    for delta in (
        0, -1, 1, -2, 2,
        -3, 3, -4, 4
    ):
        for c in candidatos.get(
            n + delta,
            []
        ):
            d = math.hypot(
                x - c["x"],
                y - c["y"]
            )

            if d > RADIO_SEMILLA:
                continue

            coste = d + 2 * abs(delta)

            if (
                mejor is None
                or coste < mejor[0]
            ):
                mejor = (
                    coste,
                    {
                        "frame": n + delta,
                        **c
                    }
                )

    return (
        mejor[1]
        if mejor
        else None
    )


def estimar_velocidad(historial):
    difs = []
    recientes = historial[-6:]

    for a, b in zip(
        recientes[:-1],
        recientes[1:]
    ):
        dt = (
            b["frame"] - a["frame"]
        )

        if abs(dt) == 1:
            difs.append((
                (b["x"] - a["x"]) / dt,
                (b["y"] - a["y"]) / dt
            ))

    if len(difs) < 2:
        return np.array(
            [0.0, 0.0]
        )

    return np.median(
        np.asarray(difs),
        axis=0
    )


def escoger(
    opciones,
    historial,
    numero
):
    ultimo = historial[-1]

    origen = np.array(
        [
            ultimo["x"],
            ultimo["y"]
        ],
        dtype=float
    )

    dt = numero - ultimo["frame"]

    prediccion = (
        origen
        + dt * estimar_velocidad(historial)
    )

    mejor = None

    for c in opciones:
        p = np.array(
            [c["x"], c["y"]],
            dtype=float
        )

        distancia = np.linalg.norm(
            p - origen
        )

        if distancia > MAX_PASO * abs(dt):
            continue

        coste = (
            0.7 * np.linalg.norm(
                p - prediccion
            )
            + 0.3 * distancia
        )

        if (
            mejor is None
            or coste < mejor[0]
        ):
            mejor = (
                coste,
                c
            )

    return (
        mejor[1]
        if mejor
        else None
    )


def seguir(
    candidatos,
    inicial,
    limite,
    paso
):
    historia = [inicial]
    perdidos = 0

    for n in range(
        inicial["frame"] + paso,
        limite + paso,
        paso
    ):
        c = escoger(
            candidatos.get(n, []),
            historia,
            n
        )

        if c is None:
            perdidos += 1

            if perdidos > MAX_PERDIDOS:
                break

        else:
            perdidos = 0

            historia.append({
                "frame": n,
                **c
            })

    return historia


def trayectoria_bola(
    frames,
    fps,
    config,
    castro
):
    candidatos = {
        n: candidatos_movimiento(
            previo,
            actual,
            castro
        )
        for n, actual, previo in frames
    }

    inicial = buscar_semilla(
        candidatos,
        round(
            config["semilla"] * fps
        ),
        config["x"],
        config["y"]
    )

    if inicial is None:
        return [], None

    atras = seguir(
        candidatos,
        inicial,
        frames[0][0],
        -1
    )

    adelante = seguir(
        candidatos,
        inicial,
        frames[-1][0],
        +1
    )

    puntos = sorted(
        atras[1:] + adelante,
        key=lambda p: p["frame"]
    )

    return puntos, inicial


# ==========================================
# GEOMETRIA DE CRUCES
# ==========================================

def cruz(a, b):
    return float(
        a[0] * b[1]
        - a[1] * b[0]
    )


def interseccion(p, q, a, b):
    r = q - p
    s = b - a

    den = cruz(r, s)

    if abs(den) < 1e-9:
        return None

    t = cruz(a - p, s) / den
    u = cruz(a - p, r) / den

    if 0 <= t <= 1 and 0 <= u <= 1:
        return p + t * r

    return None


# ==========================================
# DETECTAR CUATREADA
# ==========================================

def detectar_cuatreada(
    trayectoria,
    lado,
    alambres,
    zonas
):
    if lado not in (
        "PULGAR",
        "MANO"
    ):
        return {
            "resultado": "NO DETERMINADA",
            "motivo": "Lado desconocido"
        }

    nombre = (
        "alambre_izquierdo"
        if lado == "PULGAR"
        else "alambre_derecho"
    )

    a, b = alambres[nombre]

    m = cv2.moments(
        zonas["caja_bolos"].astype(
            np.float32
        )
    )

    if abs(m["m00"]) < 1e-9:
        return {
            "resultado": "NO DETERMINADA",
            "motivo": "Caja no valida"
        }

    centro = np.array([
        m["m10"] / m["m00"],
        m["m01"] / m["m00"]
    ])

    signo_caja = cruz(
        b - a,
        centro - a
    )

    for p0, p1 in zip(
        trayectoria[:-1],
        trayectoria[1:]
    ):
        if (
            p1["frame"] - p0["frame"]
            != 1
        ):
            continue

        p = np.array(
            [p0["x"], p0["y"]],
            dtype=float
        )

        q = np.array(
            [p1["x"], p1["y"]],
            dtype=float
        )

        punto = interseccion(
            p,
            q,
            a,
            b
        )

        if punto is None:
            continue

        condicion_antes = (
            cruz(b - a, p - a)
            * signo_caja > 1e-6
        )

        condicion_despues = (
            cruz(b - a, q - a)
            * signo_caja < -1e-6
        )

        if (
            condicion_antes
            and condicion_despues
        ):
            return {
                "resultado": "SI",
                "alambre": nombre,
                "frame": p1["frame"],
                "punto": [
                    round(float(v), 2)
                    for v in punto
                ]
            }

    return {
        "resultado": "NO DETECTADA",
        "alambre": nombre,
        "motivo": (
            "No se detecto cruce valido "
            "en la trayectoria disponible"
        )
    }


# ==========================================
# DETECTAR SALIDA OBSERVADA DEL CASTRO
# ==========================================

def salida_observada(
    trayectoria,
    castro
):
    for a, b, c in zip(
        trayectoria[:-2],
        trayectoria[1:-1],
        trayectoria[2:]
    ):
        if not (
            b["frame"] - a["frame"]
            == c["frame"] - b["frame"]
            == 1
        ):
            continue

        p = np.array(
            [a["x"], a["y"]],
            dtype=float
        )

        q = np.array(
            [b["x"], b["y"]],
            dtype=float
        )

        r = np.array(
            [c["x"], c["y"]],
            dtype=float
        )

        if (
            np.linalg.norm(q - p)
            > MAX_PASO_SALIDA
            or np.linalg.norm(r - q)
            > MAX_PASO_SALIDA
        ):
            continue

        if (
            punto_castro(castro, *p) < 0
            or punto_castro(castro, *q) >= 0
            or punto_castro(castro, *r) >= 0
        ):
            continue

        for i in range(len(castro)):
            u = castro[i].astype(float)

            v = castro[
                (i + 1) % len(castro)
            ].astype(float)

            cruce = interseccion(
                p, q, u, v
            )

            if cruce is not None:
                return {
                    "detectada": True,
                    "frame": b["frame"],
                    "punto": [
                        round(float(x), 2)
                        for x in cruce
                    ]
                }

    return {
        "detectada": False
    }


# ==========================================
# SEPARAR TRAMOS FIABLES
# ==========================================

def tramos_fiables(trayectoria):
    if not trayectoria:
        return []

    todos = []
    tramo = [trayectoria[0]]

    for punto in trayectoria[1:]:
        anterior = tramo[-1]

        d = math.hypot(
            punto["x"] - anterior["x"],
            punto["y"] - anterior["y"]
        )

        if (
            punto["frame"]
            - anterior["frame"] != 1
            or d > MAX_PASO_FIABLE
        ):
            todos.append(tramo)
            tramo = [punto]

        else:
            tramo.append(punto)

    todos.append(tramo)

    return todos


# ==========================================
# SALIDA PROBABLE POR EXTRAPOLACION
# ==========================================

def salida_probable(
    trayectoria,
    castro,
    fps,
    alto
):
    tramos = tramos_fiables(trayectoria)
    elegibles = []

    for indice, tramo in enumerate(
        tramos[:-1]
    ):
        if len(tramo) < 12:
            continue

        dy = (
            tramo[-1]["y"]
            - tramo[0]["y"]
        )

        dx = (
            tramo[-1]["x"]
            - tramo[0]["x"]
        )

        duracion = (
            tramo[-1]["frame"]
            - tramo[0]["frame"]
        ) / fps

        avances = [
            b["y"] >= a["y"]
            for a, b in zip(
                tramo[:-1],
                tramo[1:]
            )
        ]

        if (
            duracion > 0
            and dy >= 15
            and math.hypot(dx, dy)
            / duracion >= 30
            and sum(avances)
            / len(avances) >= 0.8
        ):
            elegibles.append(tramo)

    for tramo in sorted(
        elegibles,
        key=len,
        reverse=True
    ):
        ultimo = tramo[-1]

        if (
            alto - ultimo["y"]
            > 45
        ):
            continue

        vel = []
        ventana = tramo[-15:]

        for a, b in zip(
            ventana[:-1],
            ventana[1:]
        ):
            dt = (
                b["frame"]
                - a["frame"]
            ) / fps

            if dt > 0:
                vel.append((
                    (b["x"] - a["x"]) / dt,
                    (b["y"] - a["y"]) / dt
                ))

        if not vel:
            continue

        vx, vy = np.median(
            np.array(vel),
            axis=0
        )

        if vy <= 0:
            continue

        for t in np.arange(
            0.01,
            1.201,
            0.01
        ):
            x = ultimo["x"] + vx * t
            y = ultimo["y"] + vy * t

            if (
                punto_castro(
                    castro,
                    x,
                    y
                ) < 0
                or y >= alto
            ):
                return {
                    "detectada": True,
                    "punto": [
                        round(float(x), 2),
                        round(float(y), 2)
                    ],
                    "tramo": [
                        tramo[0]["frame"],
                        tramo[-1]["frame"]
                    ],
                    "tiempo_estimado": round(
                        float(t),
                        2
                    )
                }

    return {
        "detectada": False
    }


# ==========================================
# CLASIFICAR PARADA / PASADA
# ==========================================

def clasificar_parada_pasada(
    trayectoria,
    castro,
    fps,
    alto
):
    if not trayectoria:
        return {
            "resultado": "NO DETERMINADA",
            "motivo": "Sin trayectoria"
        }

    salida = salida_observada(
        trayectoria,
        castro
    )

    # La salida real tiene prioridad.
    if salida["detectada"]:
        return {
            "resultado": "PASADA",
            "motivo": (
                "Cruce observado del "
                "perimetro del castro"
            ),
            "salida": salida
        }

    prediccion = salida_probable(
        trayectoria,
        castro,
        fps,
        alto
    )

    if prediccion["detectada"]:
        return {
            "resultado": "PASADA PROBABLE",
            "motivo": (
                "Extrapolacion de tramo fiable"
            ),
            "prediccion": prediccion
        }

    for tramo in tramos_fiables(
        trayectoria
    ):
        for i in range(
            len(tramo) - 4
        ):
            ventana = tramo[
                i:i + 5
            ]

            xs = [
                p["x"]
                for p in ventana
            ]

            ys = [
                p["y"]
                for p in ventana
            ]

            cx = statistics.mean(xs)
            cy = statistics.mean(ys)

            radio = max(
                math.hypot(
                    p["x"] - cx,
                    p["y"] - cy
                )
                for p in ventana
            )

            if radio <= 5:
                return {
                    "resultado": "PARADA",
                    "motivo": (
                        "Inmovilidad de "
                        "cinco fotogramas"
                    ),
                    "frame": (
                        ventana[-1]["frame"]
                    ),
                    "requiere_revision": True
                }

    return {
        "resultado": "NO DETERMINADA",
        "motivo": (
            "Sin salida ni parada fiable"
        )
    }


# ==========================================
# VIDEO DE DIAGNOSTICO
# ==========================================

def escribir_video(
    frames,
    siluetas,
    zonas,
    alambres,
    castro,
    trayectoria,
    resultados,
    ruta,
    fps
):
    alto, ancho = frames[0][1].shape[:2]

    escritor = cv2.VideoWriter(
        str(ruta),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (ancho, alto)
    )

    if not escritor.isOpened():
        raise RuntimeError(
            "No se puede escribir el video "
            "de diagnostico"
        )

    por_frame = {
        p["frame"]: p
        for p in trayectoria
    }

    salida = resultados["bola"].get(
        "salida",
        {}
    )

    corte = (
        salida.get(
            "frame",
            float("inf")
        )
        if salida.get("detectada")
        else float("inf")
    )

    for n, imagen, _ in frames:
        visual = imagen.copy()
        capa = visual.copy()

        # Zonas coloreadas para visualizar.
        for nombre, area in zonas.items():
            color = {
                "caja_bolos": (0, 255, 255),
                "cuatreada_izquierda": (255, 0, 0),
                "cuatreada_derecha": (0, 0, 255)
            }.get(nombre)

            if color is not None:
                cv2.fillPoly(
                    capa,
                    [area],
                    color
                )

        visual = cv2.addWeighted(
            capa,
            0.12,
            visual,
            0.88,
            0
        )

        # Perimetro del castro.
        cv2.polylines(
            visual,
            [castro],
            True,
            (0, 255, 255),
            1
        )

        # Alambres.
        for nombre, extremos in alambres.items():
            color = (
                (255, 0, 0)
                if nombre == "alambre_izquierdo"
                else (0, 0, 255)
            )

            cv2.line(
                visual,
                tuple(
                    extremos[0].astype(int)
                ),
                tuple(
                    extremos[1].astype(int)
                ),
                color,
                2
            )

        # Mascaras originales.
        for nombre, puntos in siluetas.items():
            cv2.polylines(
                visual,
                [puntos],
                True,
                (245, 245, 100),
                1
            )

        # Trayectoria de bola.
        for p, q in zip(
            trayectoria[:-1],
            trayectoria[1:]
        ):
            if (
                q["frame"] > n
                or q["frame"] > corte
            ):
                break

            if (
                q["frame"]
                - p["frame"] == 1
            ):
                cv2.line(
                    visual,
                    (p["x"], p["y"]),
                    (q["x"], q["y"]),
                    (0, 255, 0),
                    1
                )

        if (
            n in por_frame
            and n <= corte
        ):
            p = por_frame[n]

            cv2.circle(
                visual,
                (p["x"], p["y"]),
                6,
                (0, 255, 255),
                2
            )

        textos = [
            "CuatrIAada V12.1",
            (
                "LADO: "
                f"{resultados['lado']['lado']}"
            ),
            (
                "BOLOS CANDIDATOS: "
                f"{resultados['bolos']['cantidad_candidatos']}"
            ),
            (
                "ORDEN ESTIMADO: "
                f"{resultados['bolos']['orden_estimado']}"
            ),
            (
                "CUATREADA: "
                f"{resultados['cuatreada']['resultado']}"
            ),
            (
                "BOLA: "
                f"{resultados['bola']['resultado']}"
            )
        ]

        cv2.rectangle(
            visual,
            (4, 4),
            (min(ancho - 1, 560), 126),
            (0, 0, 0),
            -1
        )

        for i, texto in enumerate(textos):
            cv2.putText(
                visual,
                texto[:78],
                (10, 22 + 19 * i),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.38,
                (255, 255, 255),
                1,
                cv2.LINE_AA
            )

        escritor.write(visual)

    escritor.release()


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "CuatrIAada V12.1 - "
            "referencia local de bolos"
        )
    )

    parser.add_argument(
        "--caso",
        default="006"
    )

    for arg in (
        "inicio",
        "fin",
        "semilla"
    ):
        parser.add_argument(
            "--" + arg,
            type=float
        )

    for arg in (
        "x",
        "y"
    ):
        parser.add_argument(
            "--" + arg,
            type=int
        )

    args = parser.parse_args()

    config = dict(
        CASOS.get(
            args.caso,
            {}
        )
    )

    for k in (
        "inicio",
        "fin",
        "semilla",
        "x",
        "y"
    ):
        v = getattr(args, k)

        if v is not None:
            config[k] = v

    faltantes = [
        k
        for k in (
            "inicio",
            "fin",
            "semilla",
            "x",
            "y"
        )
        if k not in config
    ]

    if faltantes:
        parser.error(
            "Faltan parametros: "
            + ", ".join(faltantes)
        )

    RESULTADOS.mkdir(
        parents=True,
        exist_ok=True
    )

    frames, fps = leer_video(
        config["inicio"],
        config["fin"]
    )

    siluetas = cargar_siluetas()
    castro = poligono(
        leer_json(CASTRO)
    )
    zonas = cargar_zonas()
    alambres = cargar_alambres()

    prefijo = (
        f"caso{args.caso}_v121"
    )

    # 1. Detectar lado.
    resultado_lado = detectar_lado(
        frames[0][1]
    )

    # 2. Detectar bolos con referencia local.
    resultado_bolos, _ = analizar_bolos(
        frames,
        siluetas,
        fps,
        prefijo
    )

    # 3. Seguir bola.
    trayectoria, semilla = trayectoria_bola(
        frames,
        fps,
        config,
        castro
    )

    # 4. Cuatreada.
    # 5. PARADA / PASADA.
    if trayectoria:
        cuatreada = detectar_cuatreada(
            trayectoria,
            resultado_lado["lado"],
            alambres,
            zonas
        )

        bola = clasificar_parada_pasada(
            trayectoria,
            castro,
            fps,
            frames[0][1].shape[0]
        )

    else:
        cuatreada = {
            "resultado": "NO DETERMINADA",
            "motivo": "Sin trayectoria"
        }

        bola = {
            "resultado": "NO DETERMINADA",
            "motivo": "Sin trayectoria"
        }

    informe = {
        "caso": args.caso,
        "version": "V12.1",
        "lado": resultado_lado,
        "bolos": resultado_bolos,
        "cuatreada": cuatreada,
        "bola": bola,
        "seguimiento": {
            "semilla": semilla,
            "posiciones": len(trayectoria)
        },
        "parametros": config,
        "advertencia": (
            "Los derribos son candidatos sujetos "
            "a revision; referencia inicial y "
            "ventana final pueden estar ocluidas."
        )
    }

    ruta_informe = (
        RESULTADOS
        / f"{prefijo}_informe.json"
    )

    guardar_json(
        ruta_informe,
        informe
    )

    ruta_bola = (
        RESULTADOS
        / f"{prefijo}_trayectoria.csv"
    )

    if trayectoria:
        with open(
            ruta_bola,
            "w",
            newline="",
            encoding="utf-8"
        ) as f:

            cols = [
                "frame",
                "tiempo",
                "x",
                "y",
                "ancho",
                "alto",
                "area",
                "distancia_castro"
            ]

            escritor = csv.DictWriter(
                f,
                fieldnames=cols
            )

            escritor.writeheader()

            for p in trayectoria:
                escritor.writerow({
                    **p,
                    "tiempo": round(
                        p["frame"] / fps,
                        4
                    )
                })

    ruta_video = (
        RESULTADOS
        / f"{prefijo}_informe.mp4"
    )

    escribir_video(
        frames,
        siluetas,
        zonas,
        alambres,
        castro,
        trayectoria,
        informe,
        ruta_video,
        fps
    )

    print()
    print("=" * 55)
    print(
        f"CuatrIAada V12.1 - CASO {args.caso}"
    )
    print("=" * 55)

    print(
        "LADO:",
        resultado_lado["lado"]
    )

    print(
        "CANDIDATOS A DERRIBO:",
        resultado_bolos["cantidad_candidatos"]
    )

    print(
        "BOLOS:",
        resultado_bolos["candidatos"]
    )

    print(
        "ORDEN ESTIMADO:",
        resultado_bolos["orden_estimado"]
    )

    print(
        "CUATREADA:",
        cuatreada["resultado"]
    )

    print(
        "PARADA/PASADA:",
        bola["resultado"]
    )

    print(
        "POSICIONES DE BOLA:",
        len(trayectoria)
    )

    print()
    print(
        "CAMBIO POR BOLO (referencia local):"
    )

    print(
        "Bolo  Inicio  Mediana final  "
        "Fraccion final  Candidato"
    )

    for k, d in resultado_bolos[
        "por_bolo"
    ].items():

        print(
            f"{k:8s} "
            f"{str(d['frame_inicio_cambio']):>6s}  "
            f"{d['mediana_ventana_final_pct']:>9.2f}%  "
            f"{d['fraccion_final_modificada']:>8.2f}  "
            f"{'SI' if d['candidato_derribo'] else 'NO'}"
        )

    print()
    print(
        "INFORME:",
        ruta_informe
    )

    print(
        "VARIACIONES:",
        resultado_bolos["csv_variaciones"]
    )

    print(
        "REFERENCIA LOCAL:",
        resultado_bolos["referencia_local"]
    )

    print(
        "VIDEO:",
        ruta_video
    )

    if trayectoria:
        print(
            "TRAYECTORIA:",
            ruta_bola
        )

    print()
    print(
        "ATENCION: revisar visualmente "
        "candidatos y orden."
    )


if __name__ == "__main__":
    main()
