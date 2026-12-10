"""Mide qué tan viejo llega cada bus, cuánto tarda en reportar, dónde desaparece
y cuánto se equivoca la forma en que Paradero adivina su posición entre reportes.

Uso: python analizar.py carpeta_con_capturas
Escribe un resumen en Markdown por la salida estándar y en carpeta/resumen.md.
"""

import collections
import glob
import math
import os
import sys
from datetime import datetime, timedelta, timezone

import google.transit.gtfs_realtime_pb2 as g

BOG = timezone(timedelta(hours=-5))
carpeta = sys.argv[1]
# Opcional: stops.txt del GTFS estático, para nombrar las zonas y separar las cabeceras.
paradas = []
if len(sys.argv) > 2 and os.path.exists(sys.argv[2]):
    import csv
    with open(sys.argv[2], encoding="utf-8-sig") as f:
        paradas = [(float(r["stop_lat"]), float(r["stop_lon"]), r["stop_name"]) for r in csv.DictReader(f)]
CABECERA = ("portal", "regulaci", "cabecera", "patio", "alim plat")


def parada_cercana(p):
    if not paradas:
        return None, None
    best = min(paradas, key=lambda s: (s[0] - p[0]) ** 2 + (s[1] - p[1]) ** 2)
    return best[2], metros(p, best[:2])
archivos = sorted(glob.glob(os.path.join(carpeta, "*.pb")))


def metros(a, b):
    lat = math.radians((a[0] + b[0]) / 2)
    dx = (b[1] - a[1]) * 111_320 * math.cos(lat)
    dy = (b[0] - a[0]) * 110_540
    return math.hypot(dx, dy)


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1)))] if xs else float("nan")


def linea(nombre, xs, unidad):
    if not xs:
        return f"| {nombre} | sin datos | | | |"
    return f"| {nombre} | {pct(xs, .5):.0f} {unidad} | {pct(xs, .75):.0f} {unidad} | {pct(xs, .9):.0f} {unidad} | {len(xs)} |"


encabezados = []
edades = []
reportes = collections.defaultdict(dict)  # bus -> {ts: (lat, lon, ruta)}
presencia = []  # (ts_encabezado, set(buses))
for a in archivos:
    f = g.FeedMessage()
    try:
        f.ParseFromString(open(a, "rb").read())
    except Exception:
        continue
    h = f.header.timestamp
    encabezados.append(h)
    vistos = set()
    for e in f.entity:
        if not e.HasField("vehicle"):
            continue
        v = e.vehicle
        bus = v.vehicle.id or e.id
        vistos.add(bus)
        if v.timestamp:
            edades.append(h - v.timestamp)
            reportes[bus][v.timestamp] = (v.position.latitude, v.position.longitude, v.trip.route_id)
    presencia.append((h, vistos))

refrescos = [b - a for a, b in zip(encabezados, encabezados[1:]) if b > a]

huecos = []  # segundos entre reportes consecutivos del mismo bus
error_app = []  # lo que adivinaría Paradero (sigue 30 s y frena en 15 s)
error_quieto = []  # si el bus se dejara quieto en su último reporte
for bus, rs in reportes.items():
    ts = sorted(rs)
    huecos += [b - a for a, b in zip(ts, ts[1:])]
    for a, b, c in zip(ts, ts[1:], ts[2:]):
        pa, pb, pc = rs[a][:2], rs[b][:2], rs[c][:2]
        dt_ab, dt = b - a, c - b
        if dt_ab <= 0 or dt <= 0 or dt > 300:
            continue
        v = metros(pa, pb) / dt_ab
        if v > 30:  # salto de GPS, no un bus
            continue
        recorrido = v * min(dt, 30) + (v * 15 * (1 - math.exp(-(dt - 30) / 15)) if dt > 30 else 0)
        frac = recorrido / metros(pa, pb) if metros(pa, pb) > 0 else 0
        pred = (pb[0] + (pb[0] - pa[0]) * frac, pb[1] + (pb[1] - pa[1]) * frac)
        error_app.append(metros(pred, pc))
        error_quieto.append(metros(pb, pc))

# Desapariciones: un bus que estaba, deja de salir más de 2 minutos y vuelve.
desapariciones = []
ultimo = {}
fuera_desde = {}
for h, vistos in presencia:
    for bus in vistos:
        if bus in fuera_desde:
            dur = h - fuera_desde.pop(bus)
            if dur > 120 and bus in ultimo:
                desapariciones.append((dur, ultimo[bus]))
        rs = reportes.get(bus)
        if rs:
            ultimo[bus] = rs[max(rs)]
    for bus in list(ultimo):
        if bus not in vistos and bus not in fuera_desde:
            fuera_desde[bus] = h

def en_cabecera(p):
    nombre, dist = parada_cercana(p)
    return bool(nombre) and dist < 300 and any(k in nombre.lower() for k in CABECERA)


en_via = [(d, p) for d, p in desapariciones if not en_cabecera(p)]
zonas = collections.Counter((round(p[0], 3), round(p[1], 3)) for _, p in en_via)
rutas_perdidas = collections.Counter(p[2] for _, p in desapariciones)

inicio = datetime.fromtimestamp(encabezados[0], BOG).strftime("%Y-%m-%d %H:%M") if encabezados else "?"
fin = datetime.fromtimestamp(encabezados[-1], BOG).strftime("%H:%M") if encabezados else "?"
out = []
out.append(f"# Medición del tiempo real de TransMilenio\n\n{inicio} a {fin} (hora de Bogotá) · {len(archivos)} capturas · {len(reportes)} buses distintos\n")
out.append("| Qué se mide | Mediana | p75 | p90 | Casos |\n|---|---|---|---|---|")
out.append(linea("Cada cuánto cambia el archivo", refrescos, "s"))
out.append(linea("Edad del reporte al publicarse", edades, "s"))
out.append(linea("Tiempo entre reportes de un mismo bus", huecos, "s"))
out.append(linea("Error si el bus se deja quieto", error_quieto, "m"))
out.append(linea("Error de la estimación actual de Paradero", error_app, "m"))
out.append(f"\nHuecos de más de 2 minutos entre reportes: {sum(x > 120 for x in huecos)} de {len(huecos)}.")
out.append(f"\nBuses que desaparecen más de 2 minutos y vuelven: {len(desapariciones)}" + (f", de ellos {len(desapariciones) - len(en_via)} en portales o cabeceras (cambio de viaje) y {len(en_via)} en plena vía." if paradas else "."))
if zonas:
    out.append("\nZonas en vía donde más se pierden:\n")
    for (lat, lon), n in zonas.most_common(10):
        nombre, dist = parada_cercana((lat, lon))
        cerca = f" — cerca de {nombre} ({dist:.0f} m)" if nombre else ""
        out.append(f"- {lat}, {lon}: {n} veces{cerca} — https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}")
if rutas_perdidas:
    out.append("\nRutas (route_id) con más desapariciones: " + ", ".join(f"{r} ({n})" for r, n in rutas_perdidas.most_common(10)))
out.append("\nNota: los errores se miden en línea recta entre reportes, no sobre el trazado de la ruta; sirven para comparar, no como valor exacto.")

texto = "\n".join(out)
print(texto)
with open(os.path.join(carpeta, "resumen.md"), "w") as f:
    f.write(texto + "\n")
