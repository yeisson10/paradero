# Propuesta: que el bus del mapa esté donde va de verdad (tiempo real en dos capas)

Tomo el SITP todos los días (la 12 para ir al aeropuerto, la 621 por la 72) y esto es lo que más se siente en la app:

- Voy **montado en el bus** y la app lo dibuja adelante de mí. Otras veces lo deja atrás.
- A veces los buses **retroceden** en el mapa.
- En algunos tramos de ciertas rutas los buses **desaparecen** y luego vuelven a salir más adelante.
- Los minutos de llegada no cuadran con lo que se ve en el mapa.

Varios reportes ciudadanos van en la misma línea: #1109, #1110, #1113, #1117 (se cae el en vivo), #1111, #1115, #1116 y #1119 (tiempos que no cuadran o bus que no llega). Gracias a quienes los reportaron.

### Lo que medí en 25 horas (10–11 de diciembre de 2026, feed abierto de TransMilenio)

Guardé `positions.pb` de gtfs.transmilenio.gov.co cada vez que cambiaba, durante 25 horas seguidas: más de 2.800 capturas y más de 8.000 buses distintos. El código y las ejecuciones están en la rama `medicion/tiempo-real` de mi fork, para que cualquiera lo repita.

- **El dato ya llega viejo:** cuando se publica, el reporte de cada bus tiene 43–49 s en la mañana y 53–57 s en la tarde y la noche. El archivo cambia cada 30 s, y cada bus reporta cada 40 s en la mañana y cada 55–60 s en la tarde.
- **La estimación actual de Paradero ayuda, pero falla mucho:** en la mediana se equivoca 72–76 m en el pico de la tarde, 93–99 m durante el día y 120–158 m en la madrugada. 1 de cada 10 veces falla más de 260 m. Dejar el bus quieto fallaría entre un 30 y un 60 % más. Con calles vacías el error es mayor, porque el bus avanza más entre reportes.
- **Hay zonas donde los buses se pierden en plena vía** (más de 2 minutos sin salir, y vuelven con el mismo viaje). Las mismas zonas se repiten en los 5 bloques:
  - Br. San Bernardino XIX (Bosa)
  - Brisas Fontibón
  - Hospital de Engativá y alrededores
  - Br. Bilbao II Sector (Suba)
  - Br. Nueva Zelandia

  La ruta con más pérdidas es la BD237 (Unicentro – Engativá Centro), con unas 340 en el día.
- **El feed no trae rumbo, velocidad ni ocupación.** El 52 % de los buses va pegado a un viaje que según el horario arranca 15 min o más después, y el 41 % de los viajes está marcado como agregado, por fuera del horario.

### Lo que medí antes (8 de diciembre de 2026, festivo, con la API de Croma)

Esta muestra fue pequeña y sirvió como pista.

- **16-14 (Portal El Dorado – Aeropuerto), bus E0210:** pasó **3 minutos sin reportar** (de 6:41 a 6:44 p. m.) y avanzó 354 m en ese tiempo. En el reporte siguiente, 40 s después, había dado la vuelta y avanzado 277 m (~25 km/h). Calculado en línea recta, la app lo habría dibujado a **unos 340 m** de donde estaba.
- **16-14, bus E0200:** desapareció del feed entre una consulta y la siguiente.
- **621:** había 8 buses en vivo, todos **sin rumbo ni velocidad**. 7 de los 8 venían pegados a viajes cuya hora de salida era más tarde que la hora actual. En Br. Bella Vista Occidental solo 1 de los 8 aparecía como próximo, con `basis: estimated` y sin retraso calculado.
- **12 en festivo:** los 5 buses en vivo iban en la variante de domingos y festivos (sale de la Av. Chile, no de Porciúncula). La búsqueda solo mostraba la de entre semana. Eso ya va arreglado en el PR del #1130.

### Por qué pasa (en el código actual)

En `src/lib/moving-buses.ts`:

- Entre reportes, la app sigue moviendo el bus a la última velocidad medida durante 30 s (`COAST_MS`) y después lo frena en 15 s más (`SLOWING_MS`). Si el bus real paró en un semáforo o paradero, la app lo deja **adelante**. Si arrancó después de estar quieto, la app cree que sigue a 0 y lo deja **atrás**.
- A los 2 minutos sin reporte (`STALE_MS`), el bus queda **congelado** sin avisarle a nadie. Con huecos de 3 minutos, eso pasa seguido.
- Hay dos casos en que **retrocede**:
  - Si el reporte nuevo queda a más de 600 m (`SNAP_M`), el bus salta, también hacia atrás.
  - Si el GPS queda a más de 60 m de la línea (`ON_LINE_M`), el bus se mueve en línea recta, sin seguir la ruta. Pasa, por ejemplo, cuando se dibuja el recorrido de entre semana y el bus va por el de festivo.
- Los minutos de llegada salen tal cual de `stop-arrivals`. El mapa y los minutos son dos cálculos separados, por eso a veces se contradicen.

### Propuesta

**Capa 1: mejor estimación para todos, sin depender de nadie**

1. **Medir antes de tocar nada:** un script que grabe una hora de reportes de varias rutas y compare dónde dibuja la app cada bus contra el reporte siguiente. Así cada cambio se demuestra con números.
2. **Frenar en paraderos:** la ruta trae sus paradas. Si un bus se acerca a una, la estimación frena en vez de seguir derecho. Además, acortar el tiempo que se adivina.
3. **No congelar en silencio:** mostrar "sin reporte hace 2 min". Y registrar los tramos donde los buses se pierden, para seguir simulándolos ahí con el aviso "sin señal en este tramo".
4. **Dibujar el recorrido que el bus está haciendo de verdad:** usar el `route_id` que trae cada vehículo, para que en festivos o en variantes el bus no quede fuera de la línea.
5. **Mostrar la duda:** cuando la posición es estimada, dibujar una franja difusa sobre la ruta en vez de un bus exacto, igual que la app ya distingue entre en vivo y horario.
6. **Tiempo de llegada propio:** calcularlo con la posición del bus sobre la ruta y la velocidad típica de cada tramo a esa hora. Mostrarlo comparado con el de TransMilenio, o combinado con él.

**Capa 2: "Comparto mi bus" (opcional, apagado por defecto)**

Quien va montado le da el dato real a quien espera. Esto tapa los huecos de la fuente, que la Capa 1 no puede inventar.

1. La app detecta que vas montado: te mueves sobre la línea de una ruta, a velocidad de bus y pegado a un bus del feed. Entonces pregunta: "¿Vas en la 621? ¿Compartes para ayudar a quien la espera?"
2. Si aceptas, manda la posición cada ~10 s mientras la app esté abierta. La posición va ligada al bus, nunca a la persona.
3. Quien espera ve "Lo comparte alguien que va adentro · hace 8 s", separado del dato oficial.
4. **Antitrampa:** solo se acepta si el recorrido coincide con la ruta y con un bus real del feed. Si comparten varias personas del mismo bus, se promedia.
5. Todo se borra a los 2 minutos. Sin cuenta, sin historial y sin identificar a nadie.

### Preguntas para el equipo

- La Capa 2 cambia la promesa de "nada en segundo plano / tu ubicación no se guarda". ¿Les parece aceptable siendo opcional, solo con la app abierta y sin guardar a nadie?
- La Capa 2 necesita un lugar compartido para guardar posiciones por unos minutos. Hoy cada instancia del servidor tiene su propia caché. ¿Qué prefieren usar?
- Si les parece bien, empiezo por el punto 1 de la Capa 1 (la medición) y lo mando en un PR aparte.
