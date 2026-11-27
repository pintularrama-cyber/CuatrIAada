
"""
CuatrIAada - Motor de puntuacion.

Reglas definidas para MANO y PULGAR.

Este modulo no procesa imagenes.
Recibe los resultados de deteccion
y devuelve la puntuacion desglosada.

La entrada valida en la caja sigue
siendo un supuesto, no una deteccion.
"""

REGLAS_CUATREADA = {
    "MANO": {
        "CINCA": 9,
        "GRANDE": (1, 4, 7),
        "MEDIA": (2, 5, 8),
        "PEQUENA": (3, 6),
    },
    "PULGAR": {
        "CINCA": 7,
        "GRANDE": (9, 6, 3),
        "MEDIA": (2, 5, 8),
        "PEQUENA": (1, 4),
    },
}

PUNTOS_CUATREADA = {
    "GRANDE": 10,
    "MEDIA": 5,
    "PEQUENA": 7,
}

PUNTOS_CAJA = 3
PUNTOS_PARADA = 3


def numero_bolo(bolo):
    """
    Acepta 8, '8' o 'bolo_8'.
    """
    if isinstance(bolo, bool):
        raise ValueError("Identificador de bolo no valido")

    if isinstance(bolo, int):
        numero = bolo
    elif isinstance(bolo, str):
        numero = int(
            bolo.removeprefix("bolo_")
        )
    else:
        raise ValueError("Identificador de bolo no valido")

    if not 1 <= numero <= 9:
        raise ValueError("El numero de bolo debe ser 1-9")

    return numero


def tipo_cuatreada(lado, primer_bolo):
    if lado not in REGLAS_CUATREADA:
        return None

    reglas = REGLAS_CUATREADA[lado]

    if primer_bolo == reglas["CINCA"]:
        return "CINCA"

    for tipo in ("GRANDE", "MEDIA", "PEQUENA"):
        if primer_bolo in reglas[tipo]:
            return tipo

    return None


def resultado_pendiente(motivo):
    return {
        "calculable": False,
        "total": None,
        "provisional": True,
        "motivo": motivo,
        "desglose": None,
    }


def calcular_puntuacion(
    lado,
    orden_derribos,
    cuatreada,
    estado_bola,
    entrada_caja_valida=None,
):
    """
    Devuelve un informe de puntuacion.

    lado:
        'MANO' o 'PULGAR'

    orden_derribos:
        ['bolo_8', 'bolo_5', ...]
        [] si no cayo ninguno.
        None si el orden es desconocido.

    cuatreada:
        'SI', 'NO DETECTADA'
        o 'NO DETERMINADA'

    estado_bola:
        'PARADA', 'PASADA',
        'PARADA PROBABLE',
        'PASADA PROBABLE'
        o 'NO DETERMINADA'

    entrada_caja_valida:
        True  -> entrada comprobada valida
        False -> entrada comprobada no valida
        None  -> entrada no verificada;
                 se suponen +3 provisionalmente
    """

    if lado not in REGLAS_CUATREADA:
        return resultado_pendiente(
            "Lado MANO/PULGAR no determinado"
        )

    if orden_derribos is None:
        return resultado_pendiente(
            "Orden de derribo no determinado"
        )

    try:
        orden = [
            numero_bolo(bolo)
            for bolo in orden_derribos
        ]
    except (ValueError, TypeError):
        return resultado_pendiente(
            "Identificadores de bolos no validos"
        )

    if len(orden) != len(set(orden)):
        return resultado_pendiente(
            "Hay bolos repetidos en el orden"
        )

    if entrada_caja_valida is False:
        return resultado_pendiente(
            "Entrada en caja no valida: "
            "pendiente de evaluar la nulidad "
            "reglamentaria completa"
        )

    reglas = REGLAS_CUATREADA[lado]

    # Primera comprobacion: CINCA.
    # Anula toda la puntuacion.
    if orden and orden[0] == reglas["CINCA"]:
        return {
            "calculable": True,
            "total": 0,
            "provisional": False,
            "tirada_nula": True,
            "motivo": "Cinca derribada primero",
            "lado": lado,
            "orden": orden,
            "primer_bolo": orden[0],
            "tipo_cuatreada": "CINCA",
            "desglose": {
                "caja": 0,
                "bolos": 0,
                "cuatreada": 0,
                "parada": 0,
            },
            "advertencias": [],
        }

    if cuatreada not in ("SI", "NO DETECTADA"):
        return resultado_pendiente(
            "Cuatreada no determinada"
        )

    if estado_bola not in (
        "PARADA",
        "PASADA",
        "PARADA PROBABLE",
        "PASADA PROBABLE",
    ):
        return resultado_pendiente(
            "Estado de la bola no determinado"
        )

    if cuatreada == "SI" and not orden:
        return resultado_pendiente(
            "Se detecto cuatreada pero "
            "no hay primer bolo identificado"
        )

    # Puntos por bolos derribados.
    puntos_bolos = len(orden)

    if orden and orden[0] == 5:
        puntos_bolos += 1

    # Clasificacion de cuatreada.
    tipo = "SIN CUATREADA"
    puntos_cuatreada = 0

    if cuatreada == "SI":
        tipo = tipo_cuatreada(
            lado, orden[0]
        )

        if tipo is None or tipo == "CINCA":
            return resultado_pendiente(
                "Tipo de cuatreada no clasificable"
            )

        puntos_cuatreada = PUNTOS_CUATREADA[tipo]

    # PARADA suma tres puntos.
    puntos_parada = (
        PUNTOS_PARADA
        if estado_bola in (
            "PARADA",
            "PARADA PROBABLE",
        )
        else 0
    )

    # La caja aun no tiene detector propio.
    puntos_caja = PUNTOS_CAJA

    desglose = {
        "caja": puntos_caja,
        "bolos": puntos_bolos,
        "cuatreada": puntos_cuatreada,
        "parada": puntos_parada,
    }

    total = sum(desglose.values())

    advertencias = [
        "No se comprueban todas las causas "
        "reglamentarias de nulidad.",
        "No se ha implementado la deteccion "
        "de biche derribado.",
    ]

    if entrada_caja_valida is None:
        advertencias.append(
            "Entrada en caja no verificada: "
            "se presupone valida (+3)."
        )

    if "PROBABLE" in estado_bola:
        advertencias.append(
            "El estado de la bola es probable."
        )

    if cuatreada == "NO DETECTADA":
        advertencias.append(
            "No se observo cruce valido "
            "del alambre en la trayectoria."
        )

    return {
        "calculable": True,
        "total": total,
        "provisional": True,
        "tirada_nula": False,
        "motivo": "Calculo provisional",
        "lado": lado,
        "orden": orden,
        "primer_bolo": (
            orden[0] if orden else None
        ),
        "tipo_cuatreada": tipo,
        "desglose": desglose,
        "advertencias": advertencias,
    }


if __name__ == "__main__":
    # Comprobacion independiente del motor.
    # Caso 006: no son valores insertados
    # en el algoritmo de deteccion.
    prueba = calcular_puntuacion(
        lado="PULGAR",
        orden_derribos=[
            "bolo_8",
            "bolo_5",
            "bolo_2",
            "bolo_4",
            "bolo_7",
        ],
        cuatreada="SI",
        estado_bola="PARADA",
    )

    print("PRUEBA DEL MOTOR DE PUNTUACION")
    print("-" * 40)

    print(
        "Tipo de cuatreada:",
        prueba.get("tipo_cuatreada")
    )

    print(
        "Desglose:",
        prueba.get("desglose")
    )

    print(
        "Total provisional:",
        prueba["total"]
    )
