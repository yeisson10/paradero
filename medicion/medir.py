"""Guarda el feed de posiciones de TransMilenio cada vez que cambia, durante N minutos.

Fuente abierta: https://gtfs.transmilenio.gov.co/positions.pb (se actualiza cada ~26 s).
No usa la API de Croma ni gasta créditos.
"""

import argparse
import hashlib
import os
import time
import urllib.request

URL = "https://gtfs.transmilenio.gov.co/positions.pb"

parser = argparse.ArgumentParser()
parser.add_argument("--minutos", type=float, default=60)
parser.add_argument("--salida", default="datos")
parser.add_argument("--cada", type=float, default=8, help="segundos entre consultas")
args = parser.parse_args()

os.makedirs(args.salida, exist_ok=True)
fin = time.time() + args.minutos * 60
anterior = None
guardados = fallos = 0
while time.time() < fin:
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "paradero-medicion (github.com/yeisson10/paradero)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            cuerpo = r.read()
        h = hashlib.sha1(cuerpo).hexdigest()
        if h != anterior:
            anterior = h
            nombre = os.path.join(args.salida, f"{int(time.time())}.pb")
            with open(nombre, "wb") as f:
                f.write(cuerpo)
            guardados += 1
    except Exception as e:  # la fuente a veces cae: se anota y se sigue
        fallos += 1
        print("fallo:", e, flush=True)
    time.sleep(args.cada)

print(f"capturas guardadas: {guardados}, fallos: {fallos}")
