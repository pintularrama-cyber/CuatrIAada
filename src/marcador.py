
"""
CuatrIAada - Marcador dinamico.

Responsabilidad:
- Dibujar el campo y sus calibraciones.
- Mostrar la trayectoria progresivamente.
- Mostrar los bolos segun van cayendo.
- Sumar puntos cuando se detectan eventos.
- Crear el video y una imagen final.

NO detecta bolos.
NO calcula reglas de puntuacion.
NO depende de versiones experimentales.

Recibe los resultados de deteccion.py
y puntuacion.py.
"""

from pathlib import Path

import cv2
import numpy as np


# ==========================================
# CONFIGURACION DE LA INTERFAZ
# ==========================================

ANCHO = 1060
ALTO = 480

CAMPO_X = 18
CAMPO_Y = 64

PANEL_X = 684
PANEL_DERECHA = 1042

# Colores BGR para OpenCV.
FONDO = (19, 25, 35)
PANEL = (31, 40, 54)
TARJETA = (44, 55, 72)

BLANCO = (245, 245, 245)
GRIS = (173, 185, 203)
VERDE = (100, 220, 130)
AMARILLO = (80, 210, 255)
ROJO = (100, 110, 240)

ZONAS_COLORES = {
    "caja_bolos": (0, 255, 255),
    "cuatreada_izquierda": (255, 0, 0),
    "cuatreada_derecha": (0, 0, 255),
}


# ==========================================
# UTILIDADES GRAFICAS
# ==========================================

def escribir(
    imagen,
    contenido,
    x,
    y,
    escala=0.5,
    color=BLANCO,
    grosor=1,
):
    cv2.putText(
        imagen,
        str(contenido),
        (int(x), int(y)),
        cv2.FONT_HERSHEY_SIMPLEX,
        escala,
        color,
        grosor,
        cv2.LINE_AA,
    )


def rectangulo(
    imagen,
    x1,
    y1,
    x2,
    y2,
    color,
):
    cv2.rectangle(
        imagen,
        (x1, y1),
        (x2, y2),
        color,
        -1,
    )


def texto_centrado(
    imagen,
    mensaje,
    centro_x,
    y,
    escala=0.5,
    color=BLANCO,
    grosor=1,
):
    dimensiones, _ = cv2.getTextSize(
        str(mensaje),
        cv2.FONT_HERSHEY_SIMPLEX,
        escala,
        grosor,
    )

    ancho_texto = dimensiones[0]

    escribir(
        imagen,
        mensaje,
        centro_x - ancho_texto // 2,
        y,
        escala,
        color,
        grosor,
    )


def numero_bolo(nombre):
    if isinstance(nombre, int):
        return nombre

    return int(
        str(nombre).removeprefix("bolo_")
    )


def tiempo_video(frame, fps):
    segundos = frame / fps

    minutos = int(segundos // 60)
    resto = segundos % 60

    return f"{minutos:02d}:{resto:05.2f}"


# ==========================================
# CONSTRUIR EVENTOS DEL MARCADOR
# ==========================================

def construir_eventos(
    bolos,
    cuatreada,
    bola,
    puntuacion,
    ultimo_frame,
):
    """
    Construye la cronologia visual
    utilizando las detecciones.

    No modifica la puntuacion calculada.

    El bonus de PARADA se muestra al final,
    porque el detector actual no garantiza
    el instante exacto de la parada.

    La entrada en caja se representa como
    supuesto provisional, no como una
    deteccion real.
    """

    eventos = []

    if not puntuacion.get(
        "calculable",
        False,
    ):
        return eventos

    orden = puntuacion.get(
        "orden",
        [],
    )

    if not orden:
        return eventos

    detalles = bolos.get(
        "por_bolo",
        {},
    )

    primero = orden[0]

    nombre_primero = (
        f"bolo_{primero}"
    )

    datos_primero = detalles.get(
        nombre_primero,
        {},
    )

    frame_primero = datos_primero.get(
        "frame_inicio_cambio"
    )

    if frame_primero is None:
        return eventos

    frame_primero = int(
        frame_primero
    )

    # La cinca primera anula todo.
    if puntuacion.get(
        "tirada_nula",
        False,
    ):
        return [{
            "frame": frame_primero,
            "prioridad": 0,
            "tipo": "CINCA",
            "descripcion": (
                f"CINCA: bolo {primero}"
            ),
            "puntos": 0,
            "bolo": primero,
        }]

    desglose = puntuacion.get(
        "desglose",
        {},
    ) or {}

    # Puntos de caja:
    # todavia son un supuesto provisional.
    puntos_caja = int(
        desglose.get("caja", 0)
    )

    if puntos_caja:
        eventos.append({
            "frame": frame_primero,
            "prioridad": 0,
            "tipo": "CAJA",
            "descripcion": (
                f"Caja supuesta: +{puntos_caja}"
            ),
            "puntos": puntos_caja,
        })

    # Cada bolo aparece al alcanzar
    # su propio fotograma de cambio.
    for indice, numero in enumerate(orden):
        nombre = f"bolo_{numero}"

        datos = detalles.get(
            nombre,
            {},
        )

        frame = datos.get(
            "frame_inicio_cambio"
        )

        if frame is None:
            continue

        puntos = (
            2
            if indice == 0 and numero == 5
            else 1
        )

        eventos.append({
            "frame": int(frame),
            "prioridad": 1,
            "tipo": "BOLO",
            "descripcion": (
                f"Bolo {numero}: +{puntos}"
            ),
            "puntos": puntos,
            "bolo": numero,
        })

    # Cuatreada valida.
    puntos_cuatreada = int(
        desglose.get(
            "cuatreada",
            0,
        )
    )

    if (
        puntos_cuatreada > 0
        and cuatreada.get("resultado") == "SI"
    ):
        frame_cruce = cuatreada.get(
            "frame"
        )

        if frame_cruce is not None:
            # La bonificacion no aparece
            # antes del primer bolo.
            frame_evento = max(
                frame_primero,
                int(frame_cruce),
            )

            tipo = puntuacion.get(
                "tipo_cuatreada",
                "NO DETERMINADA",
            )

            eventos.append({
                "frame": frame_evento,
                "prioridad": 2,
                "tipo": "CUATREADA",
                "descripcion": (
                    f"Cuatreada {tipo}: "
                    f"+{puntos_cuatreada}"
                ),
                "puntos": puntos_cuatreada,
                "valor": tipo,
            })

    # Estado final de bola.
    estado = bola.get(
        "resultado",
        "NO DETERMINADA",
    )

    if estado == "PASADA":
        salida = bola.get(
            "salida",
            {},
        )

        frame_estado = salida.get(
            "frame",
            ultimo_frame,
        )

        if frame_estado is None:
            frame_estado = ultimo_frame

        eventos.append({
            "frame": int(frame_estado),
            "prioridad": 3,
            "tipo": "BOLA",
            "descripcion": "PASADA",
            "puntos": 0,
            "valor": estado,
        })

    else:
        puntos_parada = int(
            desglose.get(
                "parada",
                0,
            )
        )

        eventos.append({
            "frame": int(ultimo_frame),
            "prioridad": 3,
            "tipo": "BOLA",
            "descripcion": (
                f"{estado}: +{puntos_parada}"
                if puntos_parada
                else estado
            ),
            "puntos": puntos_parada,
            "valor": estado,
        })

    eventos.sort(
        key=lambda e: (
            e["frame"],
            e["prioridad"],
        )
    )

    return eventos


# ==========================================
# ESTADO DEL MARCADOR POR FOTOGRAMA
# ==========================================

def estado_en_fotograma(
    eventos,
    frame_actual,
    puntuacion,
):
    estado = {
        "puntos": 0,
        "bolos": [],
        "cuatreada": "PENDIENTE",
        "bola": "EN JUEGO",
        "evento_reciente": None,
        "frame_evento": None,
    }

    if not puntuacion.get(
        "calculable",
        False,
    ):
        estado["cuatreada"] = (
            "NO DETERMINADA"
        )
        return estado

    if not eventos:
        estado["cuatreada"] = (
            "PENDIENTE"
        )
        return estado

    for evento in eventos:
        if evento["frame"] > frame_actual:
            break

        tipo = evento["tipo"]

        if tipo == "CINCA":
            estado["puntos"] = 0
            estado["bolos"] = [
                evento["bolo"]
            ]
            estado["cuatreada"] = "CINCA"
            estado["bola"] = "TIRADA NULA"

        elif tipo == "CAJA":
            estado["puntos"] += (
                evento["puntos"]
            )

        elif tipo == "BOLO":
            estado["puntos"] += (
                evento["puntos"]
            )
            estado["bolos"].append(
                evento["bolo"]
            )

        elif tipo == "CUATREADA":
            estado["puntos"] += (
                evento["puntos"]
            )
            estado["cuatreada"] = (
                evento["valor"]
            )

        elif tipo == "BOLA":
            estado["puntos"] += (
                evento["puntos"]
            )
            estado["bola"] = (
                evento["valor"]
            )

            if (
                estado["cuatreada"]
                == "PENDIENTE"
            ):
                estado["cuatreada"] = (
                    "SIN CUATREADA"
                )

        estado["evento_reciente"] = (
            evento["descripcion"]
        )

        estado["frame_evento"] = (
            evento["frame"]
        )

    return estado


# ==========================================
# DIBUJAR EL CAMPO
# ==========================================

def dibujar_campo(
    imagen,
    frame_actual,
    trayectoria,
    castro,
    zonas,
    alambres,
    cuatreada,
    bola,
):
    campo = imagen.copy()
    capa = campo.copy()

    # Zonas de la cuatreada.
    for nombre, poligono in zonas.items():
        color = ZONAS_COLORES.get(
            nombre
        )

        if color is not None:
            cv2.fillPoly(
                capa,
                [poligono],
                color,
            )

    campo = cv2.addWeighted(
        capa,
        0.13,
        campo,
        0.87,
        0,
    )

    # Perimetro del castro.
    cv2.polylines(
        campo,
        [castro],
        True,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )

    # Alambres izquierdo y derecho.
    for nombre, extremos in alambres.items():
        color = (
            (255, 0, 0)
            if nombre == "alambre_izquierdo"
            else (0, 0, 255)
        )

        cv2.line(
            campo,
            tuple(
                extremos[0].astype(int)
            ),
            tuple(
                extremos[1].astype(int)
            ),
            color,
            2,
            cv2.LINE_AA,
        )

    salida = bola.get(
        "salida",
        {},
    )

    frame_salida = (
        salida.get("frame")
        if salida.get("detectada")
        else None
    )

    # Trayectoria progresiva.
    for a, b in zip(
        trayectoria[:-1],
        trayectoria[1:],
    ):
        if b["frame"] > frame_actual:
            break

        if (
            frame_salida is not None
            and b["frame"] > frame_salida
        ):
            break

        if (
            b["frame"] - a["frame"]
            != 1
        ):
            continue

        cv2.line(
            campo,
            (a["x"], a["y"]),
            (b["x"], b["y"]),
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

    # Posicion actual de la bola.
    for punto in trayectoria:
        if punto["frame"] != frame_actual:
            continue

        if (
            frame_salida is None
            or frame_actual <= frame_salida
        ):
            cv2.circle(
                campo,
                (punto["x"], punto["y"]),
                6,
                (0, 255, 255),
                2,
                cv2.LINE_AA,
            )

        break

    # Cruce de cuatreada.
    if (
        cuatreada.get("resultado") == "SI"
        and frame_actual >= cuatreada.get(
            "frame", float("inf")
        )
    ):
        punto = cuatreada["punto"]

        cv2.circle(
            campo,
            (
                round(punto[0]),
                round(punto[1]),
            ),
            9,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

    # Salida del castro.
    if (
        salida.get("detectada")
        and frame_salida is not None
        and frame_actual >= frame_salida
    ):
        punto = salida["punto"]

        cv2.circle(
            campo,
            (
                round(punto[0]),
                round(punto[1]),
            ),
            9,
            BLANCO,
            2,
            cv2.LINE_AA,
        )

    return campo


# ==========================================
# DIBUJAR PANEL DE PUNTUACION
# ==========================================

def dibujar_panel(
    lienzo,
    caso,
    lado,
    estado,
    puntuacion,
    frame_actual,
    fps,
):
    x = PANEL_X

    rectangulo(
        lienzo,
        x,
        64,
        PANEL_DERECHA,
        457,
        PANEL,
    )

    escribir(
        lienzo,
        f"TIRADA {caso}",
        x + 17,
        91,
        0.47,
        GRIS,
    )

    escribir(
        lienzo,
        lado,
        x + 17,
        127,
        0.86,
        BLANCO,
        2,
    )

    # Estado de la bola.
    rectangulo(
        lienzo,
        x + 182,
        105,
        PANEL_DERECHA - 14,
        138,
        TARJETA,
    )

    escribir(
        lienzo,
        estado["bola"][:18],
        x + 192,
        126,
        0.36,
        VERDE,
    )

    # Contador de bolos.
    escribir(
        lienzo,
        "BOLOS DERRIBADOS",
        x + 17,
        166,
        0.42,
        GRIS,
    )

    escribir(
        lienzo,
        len(estado["bolos"]),
        x + 17,
        211,
        1.18,
        BLANCO,
        2,
    )

    # Secuencia de derribo.
    escribir(
        lienzo,
        "ORDEN DE CAIDA",
        x + 17,
        242,
        0.43,
        GRIS,
    )

    for i, bolo in enumerate(
        estado["bolos"][:8]
    ):
        bx = x + 17 + 40 * i

        rectangulo(
            lienzo,
            bx,
            252,
            bx + 34,
            285,
            TARJETA,
        )

        texto_centrado(
            lienzo,
            bolo,
            bx + 17,
            275,
            0.56,
            AMARILLO,
            2,
        )

    # Tipo de cuatreada.
    escribir(
        lienzo,
        "CUATREADA",
        x + 17,
        315,
        0.43,
        GRIS,
    )

    escribir(
        lienzo,
        estado["cuatreada"],
        x + 17,
        341,
        0.63,
        VERDE,
        2,
    )

    # Recuadro de puntuacion.
    rectangulo(
        lienzo,
        x + 15,
        365,
        PANEL_DERECHA - 15,
        437,
        TARJETA,
    )

    escribir(
        lienzo,
        "PUNTOS",
        x + 28,
        390,
        0.47,
        GRIS,
    )

    if puntuacion.get("calculable"):
        valor = str(estado["puntos"])
    else:
        valor = "--"

    escribir(
        lienzo,
        valor,
        x + 27,
        426,
        1.18,
        AMARILLO,
        3,
    )

    escribir(
        lienzo,
        (
            "PROVISIONAL"
            if puntuacion.get("provisional")
            else "RESULTADO"
        ),
        x + 149,
        421,
        0.39,
        GRIS,
    )

    # Notificacion temporal del ultimo evento.
    ultimo = estado["frame_evento"]

    if (
        ultimo is not None
        and 0 <= frame_actual - ultimo <= round(
            0.65 * fps
        )
    ):
        rectangulo(
            lienzo,
            20,
            433,
            655,
            470,
            (36, 77, 53),
        )

        escribir(
            lienzo,
            estado["evento_reciente"][:58],
            30,
            458,
            0.51,
            BLANCO,
        )


# ==========================================
# GENERAR VIDEO DINAMICO
# ==========================================

def generar_video(
    *,
    caso,
    frames,
    fps,
    trayectoria,
    castro,
    zonas,
    alambres,
    lado,
    bolos,
    cuatreada,
    bola,
    puntuacion,
    ruta_video,
    ruta_imagen,
):
    """
    Genera el marcador dinamico.

    frames:
        Lista de tuplas:
        (numero_frame, imagen, frame_anterior)

    Devuelve la lista de eventos y
    la puntuacion alcanzada al final.
    """

    if not frames:
        raise ValueError(
            "No hay fotogramas para dibujar"
        )

    if fps <= 0:
        raise ValueError(
            "FPS no validos"
        )

    ruta_video = Path(ruta_video)
    ruta_imagen = Path(ruta_imagen)

    ruta_video.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    ruta_imagen.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    ultimo_frame = frames[-1][0]

    eventos = construir_eventos(
        bolos,
        cuatreada,
        bola,
        puntuacion,
        ultimo_frame,
    )

    escritor = cv2.VideoWriter(
        str(ruta_video),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (ANCHO, ALTO),
    )

    if not escritor.isOpened():
        raise RuntimeError(
            "No se pudo crear el video "
            "del marcador dinamico"
        )

    ultima_imagen = None

    for numero, imagen, _ in frames:
        estado = estado_en_fotograma(
            eventos,
            numero,
            puntuacion,
        )

        lienzo = np.full(
            (ALTO, ANCHO, 3),
            FONDO,
            dtype=np.uint8,
        )

        # Cabecera.
        escribir(
            lienzo,
            "CUATRIAADA",
            20,
            39,
            0.87,
            BLANCO,
            2,
        )

        escribir(
            lienzo,
            "MARCADOR DINAMICO",
            350,
            37,
            0.46,
            GRIS,
        )

        # Imagen original del castro.
        campo = dibujar_campo(
            imagen,
            numero,
            trayectoria,
            castro,
            zonas,
            alambres,
            cuatreada,
            bola,
        )

        alto_campo, ancho_campo = (
            campo.shape[:2]
        )

        if (
            CAMPO_Y + alto_campo > ALTO
            or CAMPO_X + ancho_campo > PANEL_X
        ):
            escritor.release()

            raise ValueError(
                "El video no cabe en el "
                "area reservada al campo"
            )

        lienzo[
            CAMPO_Y:CAMPO_Y + alto_campo,
            CAMPO_X:CAMPO_X + ancho_campo,
        ] = campo

        # Panel derecho.
        dibujar_panel(
            lienzo,
            caso,
            lado,
            estado,
            puntuacion,
            numero,
            fps,
        )

        # Informacion del fotograma.
        escribir(
            lienzo,
            "VIDEO " + tiempo_video(
                numero, fps
            ),
            20,
            458,
            0.43,
            GRIS,
        )

        escribir(
            lienzo,
            f"FRAME {numero}",
            484,
            458,
            0.43,
            GRIS,
        )

        escritor.write(lienzo)

        ultima_imagen = lienzo

    escritor.release()

    if ultima_imagen is not None:
        cv2.imwrite(
            str(ruta_imagen),
            ultima_imagen,
        )

    estado_final = estado_en_fotograma(
        eventos,
        ultimo_frame,
        puntuacion,
    )

    return {
        "eventos": eventos,
        "estado_final": estado_final,
        "video": str(ruta_video),
        "imagen": str(ruta_imagen),
    }
