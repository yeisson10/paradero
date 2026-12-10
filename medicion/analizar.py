"""Mide qué tan viejo llega cada bus, cuánto tarda en reportar, dónde desaparece
y cuánto se equivoca la forma en que Paradero adivina su posición entre reportes.

Uso: python analizar.py carpeta_con_capturas [stops.txt]
Escribe un resumen en Markdown por la salida estándar y en carpeta/resumen.md,
y una fila por hora en carpeta/horas.csv (para juntar mediciones largas).
"""

import collections
import csv
import glob
import math
import os
import sys
from datetime import datetime, timedelta, timezone

import google.transit.gtfs_realtime_pb2 as g

BOG = timezone(timedelta(hours=-5))
carpeta = sys.argv[1]
archivos = sorted(glob.glob(os.path.join(carpeta, "*.pb")))

paradas = []
if len(sys.argv) > 2 and os.path.exists(sys.argv[2]):
    with open(sys.argv[2], encoding="utf-8-sig") as f:
        paradas = [(float(r["stop_lat"]), float(r["stop_lon"]), r["stop_name"]) for r in csv.DictReader(f)]


def metros(a, b):
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot((b[1] - a[1]) * 111_320 * math.cos(lat), (b[0] - a[0]) * 110_540)


def parada_cercana(p):
    if not paradas:
        return None, None
    best = min(paradas, key=lambda s: (s[0] - p[0]) ** 2 + (s[1] - p[1]) ** 2)
    return best[2], metros(p, best[:2])


CABECERA = ("portal", "regulaci", "cabecera", "patio", "alim plat", "terminal")


def en_cabecera(p):
    nombre, dist = parada_cercana(p)
    return bool(nombre) and dist < 300 and any(k in nombre.lower() for k in CABECERA)


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1)))] if xs else float("nan")


def hora(ts):
    return datetime.fromtimestamp(ts, BOG).strftime("%Y-%m-%d %H:00")


por_hora = collections.defaultdict(lambda: collections.defaultdict(list))
encabezados = []
reportes = collections.defaultdict(dict)  # bus -> {ts: (lat, lon, ruta, viaje)}
presencia = []  # (ts_encabezado, {bus: viaje})
for a in archivos:
    f = g.FeedMessage()
    try:
        f.ParseFromString(open(a, "rb").read())
    except Exception:
        continue
    h = f.header.timestamp
    if encabezados and h <= encabezados[-1]:
        continue
    if encabezados:
        por_hora[hora(h)]["refresco"].append(h - encabezados[-1])
    encabezados.append(h)
    vistos = {}
    for e in f.entity:
        if not e.HasField("vehicle"):
            continue
        v = e.vehicle
        bus = v.vehicle.id or e.id
        vistos[bus] = v.trip.trip_id
        if v.timestamp:
            por_hora[hora(h)]["edad"].append(h - v.timestamp)
            reportes[bus][v.timestamp] = (v.position.latitude, v.position.longitude, v.trip.route_id, v.trip.trip_id)
    por_hora[hora(h)]["buses"].append(len(vistos))
    presencia.append((h, vistos))

for bus, rs in reportes.items():
    ts = sorted(rs)
    for a, b in zip(ts, ts[1:]):
        por_hora[hora(b)]["hueco"].append(b - a)
    for a, b, c in zip(ts, ts[1:], ts[2:]):
        pa, pb, pc = rs[a][:2], rs[b][:2], rs[c][:2]
        dt_ab, dt = b - a, c - b
        if dt_ab <= 0 or dt <= 0 or dt > 300 or rs[b][3] != rs[c][3]:
            continue
        ab = metros(pa, pb)
        v = ab / dt_ab
        if v > 30:  # salto de GPS, no un bus
            continue
        # Paradero sigue a la última velocidad 30 s y luego frena en 15 s.
        recorrido = v * min(dt, 30) + (v * 15 * (1 - math.exp(-(dt - 30) / 15)) if dt > 30 else 0)
        frac = recorrido / ab if ab > 0 else 0
        pred = (pb[0] + (pb[0] - pa[0]) * frac, pb[1] + (pb[1] - pa[1]) * frac)
        por_hora[hora(c)]["err_app"].append(metros(pred, pc))
        por_hora[hora(c)]["err_quieto"].append(metros(pb, pc))

# Desapariciones de más de 2 minutos: si vuelve con el mismo viaje, se perdió la señal en plena vía;
# si vuelve con otro viaje, terminó un recorrido y empezó otro (normal en cabeceras).
senal, cambio, espera = [], 0, 0
ultimo, fuera = {}, {}
for h, vistos in presencia:
    for bus, viaje in vistos.items():
        if bus in fuera:
            desde, viaje_antes = fuera.pop(bus)
            if h - desde > 120 and bus in ultimo:
                if viaje == viaje_antes and en_cabecera(ultimo[bus][:2]):
                    espera += 1
                elif viaje == viaje_antes:
                    senal.append((h - desde, ultimo[bus]))
                    por_hora[hora(h)]["perdidas"].append(1)
                else:
                    cambio += 1
        rs = reportes.get(bus)
        if rs:
            ultimo[bus] = rs[max(rs)]
    for bus in list(ultimo):
        if bus not in vistos and bus not in fuera:
            fuera[bus] = (h, ultimo[bus][3])

total = collections.defaultdict(list)
for k in por_hora.values():
    for m, xs in k.items():
        total[m] += xs


def fila(nombre, xs, unidad):
    if not xs:
        return f"| {nombre} | sin datos | | | |"
    return f"| {nombre} | {pct(xs, .5):.0f} {unidad} | {pct(xs, .75):.0f} {unidad} | {pct(xs, .9):.0f} {unidad} | {len(xs)} |"


inicio = datetime.fromtimestamp(encabezados[0], BOG).strftime("%Y-%m-%d %H:%M") if encabezados else "?"
fin = datetime.fromtimestamp(encabezados[-1], BOG).strftime("%Y-%m-%d %H:%M") if encabezados else "?"
out = [f"# Medición del tiempo real de TransMilenio\n\n{inicio} a {fin} (hora de Bogotá) · {len(encabezados)} capturas · {len(reportes)} buses distintos\n"]
out.append("| Qué se mide | Mediana | p75 | p90 | Casos |\n|---|---|---|---|---|")
out.append(fila("Cada cuánto cambia el archivo", total["refresco"], "s"))
out.append(fila("Edad del reporte al publicarse", total["edad"], "s"))
out.append(fila("Tiempo entre reportes de un mismo bus", total["hueco"], "s"))
out.append(fila("Error si el bus se deja quieto", total["err_quieto"], "m"))
out.append(fila("Error de la estimación actual de Paradero", total["err_app"], "m"))
out.append(f"\nHuecos de más de 2 minutos entre reportes: {sum(x > 120 for x in total['hueco'])} de {len(total['hueco'])}.")
out.append(f"\nBuses que dejan de salir más de 2 minutos: {len(senal) + cambio + espera}. Vuelven con otro viaje (terminó un recorrido): {cambio}. Esperando en un portal, zona de regulación o terminal: {espera}. En plena vía: {len(senal)}.")
zonas = collections.Counter((round(p[0], 3), round(p[1], 3)) for _, p in senal)
if zonas:
    out.append("\nZonas donde más se pierde la señal en plena vía:\n")
    for (lat, lon), n in zonas.most_common(10):
        nombre, dist = parada_cercana((lat, lon))
        cerca = f" — cerca de {nombre} ({dist:.0f} m)" if nombre else ""
        out.append(f"- {lat}, {lon}: {n} veces{cerca} — https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}")
    rutas = collections.Counter(p[2] for _, p in senal)
    out.append("\nRutas (route_id) con más pérdidas en vía: " + ", ".join(f"{r} ({n})" for r, n in rutas.most_common(10)))

out.append("\n## Por hora\n\n| Hora | Buses | Edad del reporte | Entre reportes | Error quieto | Error Paradero | Pérdidas en vía |\n|---|---|---|---|---|---|---|")
filas_csv = []
for hh in sorted(por_hora):
    k = por_hora[hh]
    r = {
        "hora": hh,
        "buses": round(pct(k["buses"], .5)) if k["buses"] else 0,
        "edad_s": pct(k["edad"], .5),
        "hueco_s": pct(k["hueco"], .5),
        "err_quieto_m": pct(k["err_quieto"], .5),
        "err_app_m": pct(k["err_app"], .5),
        "err_app_p90_m": pct(k["err_app"], .9),
        "perdidas": len(k["perdidas"]),
    }
    filas_csv.append(r)
    out.append(f"| {hh[-5:]} | {r['buses']} | {r['edad_s']:.0f} s | {r['hueco_s']:.0f} s | {r['err_quieto_m']:.0f} m | {r['err_app_m']:.0f} m (p90 {r['err_app_p90_m']:.0f}) | {r['perdidas']} |")
out.append("\nNota: los errores se miden en línea recta entre reportes, no sobre el trazado de la ruta; sirven para comparar, no como valor exacto.")

texto = "\n".join(out)
print(texto)
with open(os.path.join(carpeta, "resumen.md"), "w") as f:
    f.write(texto + "\n")
with open(os.path.join(carpeta, "horas.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(filas_csv[0].keys()) if filas_csv else ["hora"])
    w.writeheader()
    w.writerows(filas_csv)
