
#!/usr/bin/env python3
"""
CuatrIAada - Programa principal
Version del prototipo: 0.1.0

Conecta los tres modulos:
    deteccion.py
    puntuacion.py
    marcador.py

Ejemplos:

    python src/main.py --caso 006

    python src/main.py --caso 003

    python src/main.py --caso nuevo \
        --inicio 1919 \
        --fin 1925 \
        --semilla 1922 \
        --x 271 \
        --y 287

La puntuacion es provisional:
todavia no se verifica automaticamente
la entrada reglamentaria en la caja,
el biche ni todas las causas de nulidad.
"""

import argparse
import json
from pathlib import Path

import deteccion
import puntuacion
import marcador


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

VERSION = "0.1.0"

BASE = Path(__file__).resolve().parent.parent

RESULTADOS = BASE / "resultados"
CALIBRACIONES = BASE / "calibraciones"

# Intervalos y semillas obtenidos durante
# la fase experimental del prototipo.
#
# NO contienen puntuaciones ni resultados
# deportivos introducidos manualmente.

CASOS = {
    "003": {
        "inicio": 4880,
        "fin": 4886,
        "semilla": 4883.5,
        "x": 417,
        "y": 267,
    },

    "004": {
        "inicio": 5207,
        "fin": 5212,
        "semilla": 5209.8333,
        "x": 283,
        "y": 281,
    },

    "005": {
        "inicio": 1883,
        "fin": 1889,
        "semilla": 1885.8667,
        "x": 363,
        "y": 292,
    },

    "006": {
        "inicio": 1919,
        "fin": 1925,
        "semilla": 1922,
        "x": 271,
        "y": 287,
    },
}


# ==========================================
# COMPROBACIONES
# ==========================================

def comprobar_archivos():
    """
    Comprueba las calibraciones esenciales.

    Durante esta fase de consolidacion,
    deteccion.py sigue leyendo los archivos
    originales de resultados/.

    En el siguiente paso migraremos las rutas
    a calibraciones/ sin tocar los algoritmos.
    """

    necesarios = [
        CALIBRACIONES / "puntos_castro.json",
        CALIBRACIONES / "siluetas_bolos.json",
        CALIBRACIONES / "alambres_v104.json",
        CALIBRACIONES / "zonas_cuatreada_v10.json",
        CALIBRACIONES / "posiciones_bolos.json",
        CALIBRACIONES / "posicion_biche_mano.json",
        CALIBRACIONES / "fotograma_115_segundos.jpg",
        CALIBRACIONES / "tirada_59_39.jpg",
    ]

    faltantes = [
        str(ruta)
        for ruta in necesarios
        if not ruta.exists()
    ]

    if faltantes:
        raise FileNotFoundError(
            "Faltan archivos de calibracion:\n"
            + "\n".join(faltantes)
        )

    if not deteccion.VIDEO.exists():
        raise FileNotFoundError(
            f"No se encuentra el video: "
            f"{deteccion.VIDEO}"
        )

    RESULTADOS.mkdir(
        parents=True,
        exist_ok=True,
    )


def guardar_json(ruta, datos):
    with open(
        ruta,
        "w",
        encoding="utf-8"
    ) as archivo:
        json.dump(
            datos,
            archivo,
            indent=4,
            ensure_ascii=False
        )


def preparar_configuracion(args):
    """
    Utiliza un caso conocido o recibe
    los datos de una tirada nueva.
    """

    config = dict(
        CASOS.get(args.caso, {})
    )

    for nombre in (
        "inicio",
        "fin",
        "semilla",
        "x",
        "y",
    ):
        valor = getattr(args, nombre)

        if valor is not None:
            config[nombre] = valor

    faltantes = [
        nombre
        for nombre in (
            "inicio",
            "fin",
            "semilla",
            "x",
            "y",
        )
        if nombre not in config
    ]

    if faltantes:
        raise ValueError(
            "Faltan parametros: "
            + ", ".join(faltantes)
        )

    if config["fin"] <= config["inicio"]:
        raise ValueError(
            "El final debe ser posterior "
            "al inicio de la tirada."
        )

    if not (
        config["inicio"]
        <= config["semilla"]
        <= config["fin"]
    ):
        raise ValueError(
            "La semilla debe estar dentro "
            "del intervalo de la tirada."
        )

    return config


# ==========================================
# ANALIZAR UNA TIRADA
# ==========================================

def analizar_tirada(caso, config):
    """
    Ejecuta todo el proceso:

    1. Leer fotogramas
    2. Detectar lado
    3. Detectar bolos y orden
    4. Seguir la bola
    5. Detectar cuatreada
    6. Clasificar PARADA/PASADA
    7. Calcular puntuacion
    8. Generar marcador dinamico
    9. Guardar informe
    """

    print()
    print("=" * 58)
    print(f"CuatrIAada v{VERSION}")
    print(f"TIRADA {caso}")
    print("=" * 58)

    print()
    print("1. Leyendo video...")

    frames, fps = deteccion.leer_video(
        config["inicio"],
        config["fin"],
    )

    print(
        f"   Fotogramas: {len(frames)}"
    )

    print(
        f"   FPS: {fps:.2f}"
    )

    print()
    print("2. Cargando calibraciones...")

    siluetas = deteccion.cargar_siluetas()

    castro = deteccion.poligono(
        deteccion.leer_json(
            deteccion.CASTRO
        )
    )

    zonas = deteccion.cargar_zonas()

    alambres = deteccion.cargar_alambres()

    print()
    print("3. Detectando MANO/PULGAR...")

    resultado_lado = deteccion.detectar_lado(
        frames[0][1]
    )

    lado = resultado_lado["lado"]

    print(
        f"   Lado: {lado}"
    )

    print()
    print("4. Analizando bolos y orden...")

    prefijo = f"caso{caso}_definitivo"

    resultado_bolos, _ = (
        deteccion.analizar_bolos(
            frames,
            siluetas,
            fps,
            prefijo,
        )
    )

    print(
        "   Candidatos:",
        resultado_bolos[
            "cantidad_candidatos"
        ]
    )

    print(
        "   Orden:",
        resultado_bolos[
            "orden_estimado"
        ]
    )

    print()
    print("5. Siguiendo la bola...")

    trayectoria, semilla = (
        deteccion.trayectoria_bola(
            frames,
            fps,
            config,
            castro,
        )
    )

    print(
        f"   Posiciones: {len(trayectoria)}"
    )

    print()
    print("6. Evaluando la cuatreada...")

    if trayectoria:
        resultado_cuatreada = (
            deteccion.detectar_cuatreada(
                trayectoria,
                lado,
                alambres,
                zonas,
            )
        )

        print()
        print("7. Clasificando PARADA/PASADA...")

        resultado_bola = (
            deteccion.clasificar_parada_pasada(
                trayectoria,
                castro,
                fps,
                frames[0][1].shape[0],
            )
        )

    else:
        resultado_cuatreada = {
            "resultado": "NO DETERMINADA",
            "motivo": (
                "No se ha podido "
                "seguir la bola."
            ),
        }

        resultado_bola = {
            "resultado": "NO DETERMINADA",
            "motivo": (
                "No se ha podido "
                "seguir la bola."
            ),
        }

    print(
        "   Cuatreada:",
        resultado_cuatreada["resultado"]
    )

    print(
        "   Bola:",
        resultado_bola["resultado"]
    )

    print()
    print("8. Calculando puntuacion...")

    resultado_puntuacion = (
        puntuacion.calcular_puntuacion(
            lado=lado,
            orden_derribos=resultado_bolos[
                "orden_estimado"
            ],
            cuatreada=resultado_cuatreada[
                "resultado"
            ],
            estado_bola=resultado_bola[
                "resultado"
            ],
            entrada_caja_valida=None,
        )
    )

    if resultado_puntuacion["calculable"]:
        print(
            "   Total provisional:",
            resultado_puntuacion["total"]
        )
    else:
        print(
            "   Puntuacion pendiente:",
            resultado_puntuacion["motivo"]
        )

    # ======================================
    # CREAR MARCADOR DINAMICO
    # ======================================

    print()
    print("9. Generando marcador dinamico...")

    ruta_video = (
        RESULTADOS
        / f"{prefijo}_marcador.mp4"
    )

    ruta_imagen = (
        RESULTADOS
        / f"{prefijo}_final.jpg"
    )

    resultado_marcador = marcador.generar_video(
        caso=caso,
        frames=frames,
        fps=fps,
        trayectoria=trayectoria,
        castro=castro,
        zonas=zonas,
        alambres=alambres,
        lado=lado,
        bolos=resultado_bolos,
        cuatreada=resultado_cuatreada,
        bola=resultado_bola,
        puntuacion=resultado_puntuacion,
        ruta_video=ruta_video,
        ruta_imagen=ruta_imagen,
    )

    # ======================================
    # INFORME COMPLETO
    # ======================================

    informe = {
        "programa": "CuatrIAada",
        "version": VERSION,
        "caso": caso,
        "configuracion": config,
        "fps": fps,
        "lado": resultado_lado,
        "bolos": resultado_bolos,
        "cuatreada": resultado_cuatreada,
        "bola": resultado_bola,
        "seguimiento": {
            "semilla": semilla,
            "posiciones": len(trayectoria),
        },
        "puntuacion": resultado_puntuacion,
        "marcador": resultado_marcador,
        "limitaciones": [
            (
                "La entrada valida en la caja "
                "se presupone, no se detecta."
            ),
            (
                "Las oclusiones de los bolos "
                "pueden generar falsos positivos."
            ),
            (
                "No se detecta automaticamente "
                "el biche derribado."
            ),
            (
                "No se comprueban todas las "
                "causas reglamentarias de nulidad."
            ),
        ],
    }

    ruta_informe = (
        RESULTADOS
        / f"{prefijo}_informe.json"
    )

    guardar_json(
        ruta_informe,
        informe,
    )

    # ======================================
    # RESULTADO EN TERMINAL
    # ======================================

    print()
    print("=" * 58)
    print("RESULTADO FINAL")
    print("=" * 58)

    print(
        "LADO:",
        lado
    )

    print(
        "BOLOS:",
        resultado_bolos[
            "cantidad_candidatos"
        ]
    )

    print(
        "ORDEN:",
        resultado_bolos[
            "orden_estimado"
        ]
    )

    print(
        "CUATREADA:",
        resultado_cuatreada["resultado"]
    )

    print(
        "TIPO:",
        resultado_puntuacion.get(
            "tipo_cuatreada",
            "NO DETERMINADO"
        )
    )

    print(
        "BOLA:",
        resultado_bola["resultado"]
    )

    print()

    if resultado_puntuacion["calculable"]:
        print("DESGLOSE DE PUNTOS")

        for concepto, valor in (
            resultado_puntuacion[
                "desglose"
            ].items()
        ):
            print(
                f"   {concepto.upper():12s}: "
                f"{valor}"
            )

        print()
        print(
            "TOTAL PROVISIONAL:",
            resultado_puntuacion["total"]
        )

    else:
        print(
            "PUNTUACION:",
            "PENDIENTE"
        )

        print(
            "MOTIVO:",
            resultado_puntuacion["motivo"]
        )

    print()
    print("ARCHIVOS GENERADOS")
    print("-" * 40)

    print(
        "VIDEO:",
        ruta_video
    )

    print(
        "IMAGEN:",
        ruta_imagen
    )

    print(
        "INFORME:",
        ruta_informe
    )

    print()
    print("Analisis finalizado.")

    return informe


# ==========================================
# ENTRADA DESDE TERMINAL
# ==========================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "CuatrIAada - Analisis y "
            "puntuacion de cuatreada"
        )
    )

    parser.add_argument(
        "--caso",
        default="006",
        help=(
            "Identificador de la tirada. "
            "Casos conocidos: 003, 004, "
            "005 y 006."
        )
    )

    parser.add_argument(
        "--inicio",
        type=float,
        help="Inicio del intervalo en segundos"
    )

    parser.add_argument(
        "--fin",
        type=float,
        help="Final del intervalo en segundos"
    )

    parser.add_argument(
        "--semilla",
        type=float,
        help=(
            "Tiempo de la semilla "
            "de bola en segundos"
        )
    )

    parser.add_argument(
        "--x",
        type=int,
        help="Coordenada X de la semilla"
    )

    parser.add_argument(
        "--y",
        type=int,
        help="Coordenada Y de la semilla"
    )

    args = parser.parse_args()

    try:
        config = preparar_configuracion(
            args
        )

        comprobar_archivos()

        analizar_tirada(
            args.caso,
            config,
        )

    except (
        ValueError,
        FileNotFoundError,
        RuntimeError,
    ) as error:
        parser.exit(
            1,
            f"\nERROR: {error}\n"
        )


if __name__ == "__main__":
    main()
