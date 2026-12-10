"""Junta los horas.csv de varios bloques de medición en una sola tabla por hora."""

import csv
import glob
import sys

filas = {}
for archivo in sorted(glob.glob(f"{sys.argv[1]}/**/horas.csv", recursive=True)):
    with open(archivo) as f:
        for r in csv.DictReader(f):
            # Una hora partida entre dos bloques: se queda la que tenga más buses medidos.
            if r["hora"] not in filas or int(r["buses"] or 0) > int(filas[r["hora"]]["buses"] or 0):
                filas[r["hora"]] = r

print("# Medición de todo el día: TransMilenio, hora por hora\n")
print("| Día y hora | Buses | Edad del reporte | Entre reportes | Error quieto | Error Paradero (p90) | Pérdidas en vía |")
print("|---|---|---|---|---|---|---|")
n = lambda x: f"{float(x):.0f}" if x not in ("", "nan") else "–"
for h in sorted(filas):
    r = filas[h]
    print(f"| {h} | {r['buses']} | {n(r['edad_s'])} s | {n(r['hueco_s'])} s | {n(r['err_quieto_m'])} m | {n(r['err_app_m'])} m ({n(r['err_app_p90_m'])}) | {r['perdidas']} |")
print("\nCada bloque tiene además su propio resumen (zonas donde se pierde la señal) en su artefacto.")
