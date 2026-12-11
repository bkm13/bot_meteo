#!/usr/bin/env python3
"""
Lluvia histórica - serie diaria desde el 01/10/1993
====================================================
Une la serie manual (lluvia_historica.csv, hasta el 05/08/2026) con el
registro de la estación (hoja Diario de registro_meteo.xlsx, desde el
06/08/2026). Si un día está en los dos sitios, manda la estación.

En el CSV, una celda vacía significa "sin dato" (no cuenta para medias ni
rachas) y un 0 significa "no llovió". Un mes, año o año hidrológico solo
entra en medias y rankings si tiene dato de todos sus días.

Este módulo no importa bot_meteo (evita importaciones circulares): quien lo
usa le pasa los días de la hoja Diario con cargar_serie(leer_diario()).
"""

import csv
import random
import calendar
from datetime import date, datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
HIST_CSV_PATH = BASE_DIR / "lluvia_historica.csv"
CABECERA_HIST = ["Fecha", "Lluvia (L/m²)", "Observaciones"]
MES_INICIO_HIDRO = 9

NOMBRES_MES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
ABREV_MES = ["", "Ene", "Feb", "Mar", "Abr", "May", "Jun",
             "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
NOTA_ESTACION = "Estación"   # marca automática de los días de la estación
NOTAS_AUTOMATICAS = {"estación", "estacion"}
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def plural_mes(m):
    return "abriles" if m == 4 else NOMBRES_MES[m] + "s"


def _mm(v):
    return f"{v:.1f}"


def _f(d):
    return d.strftime("%d/%m/%Y")


def _num(valor):
    """'12,5' / '12.5' / 12 -> float; vacío -> None."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip().replace(",", ".")
    if not s:
        return None
    return float(s)


def _fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    s = str(valor or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _ultimo_dia(a, m):
    return calendar.monthrange(a, m)[1]


def _barra(v, maximo, ancho=10):
    if not maximo or v is None:
        return ""
    n = round(v / maximo * ancho)
    return "▰" * n + "▱" * (ancho - n)


def detalle_estacion(det):
    """' · de 17:05 a 18:40 · intensidad máx 12.4 mm/h (17:20)' para días de la estación."""
    if not det:
        return ""
    ini, fin = det.get("lluvia_ini"), det.get("lluvia_fin")
    inten, hora = det.get("intensidad"), det.get("hora_intensidad")
    partes = []
    if ini and fin and ini != fin:
        partes.append(f"de {ini} a {fin}")
    elif ini:
        partes.append(f"a las {ini}")
    if inten is not None:
        partes.append(f"intensidad máx {inten:.1f} mm/h" + (f" ({hora})" if hora else ""))
    return "".join(f" · {p}" for p in partes)


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def leer_historico(path=HIST_CSV_PATH):
    """Devuelve ({fecha: mm o None}, {fecha: observación})."""
    valores, notas = {}, {}
    if not Path(path).exists():
        return valores, notas
    with open(path, newline="", encoding="utf-8-sig") as f:
        muestra = f.read(2048)
        f.seek(0)
        sep = ";" if muestra.count(";") > muestra.count(",") else ","
        filas = csv.reader(f, delimiter=sep)
        next(filas, None)
        for fila in filas:
            if not fila:
                continue
            d = _fecha(fila[0])
            if d is None:
                continue
            try:
                valores[d] = _num(fila[1]) if len(fila) > 1 else None
            except ValueError:
                valores[d] = None
            if len(fila) > 2 and fila[2].strip():
                notas[d] = fila[2].strip()
    return valores, notas


def _valor_csv(mm):
    if mm is None:
        return ""
    mm = round(mm, 1)
    return str(int(mm)) if mm == int(mm) else str(mm)


def escribir_historico(valores, notas, path=HIST_CSV_PATH):
    """Reescribe el CSV completo, ordenado por fecha (escritura atómica)."""
    tmp = Path(path).with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CABECERA_HIST)
        for d in sorted(valores):
            w.writerow([d.strftime("%d/%m/%Y"), _valor_csv(valores[d]), notas.get(d, "")])
    tmp.replace(path)


def volcar_estacion(dias_diario, path=HIST_CSV_PATH):
    """Copia la lluvia de cada día de la estación (hoja Diario) al histórico,
    para tener toda la serie desde 1993 en un solo archivo. Es idempotente:
    se puede ejecutar cada noche y solo cambia lo que haya cambiado.
    Devuelve cuántos días se han añadido o corregido."""
    valores, notas = leer_historico(path)
    cambios = 0
    for d in dias_diario or []:
        f = d.get("fecha")
        if f is None:
            continue
        mm = d.get("lluvia")
        mm = None if mm is None else round(mm, 1)
        if f not in valores or valores[f] != mm:
            valores[f] = mm
            cambios += 1
        if not notas.get(f):
            notas[f] = NOTA_ESTACION
    if cambios:
        escribir_historico(valores, notas, path)
    return cambios


def cargar_serie(dias_diario=None, path=HIST_CSV_PATH):
    """Serie completa: histórico + días de la estación (que mandan)."""
    valores, notas = leer_historico(path)
    detalle = {}
    for d in dias_diario or []:
        f = d.get("fecha")
        if f is None:
            continue
        valores[f] = d.get("lluvia") if d.get("lluvia") is not None else 0.0
        detalle[f] = d
    return SerieLluvia(valores, notas, detalle)


# ---------------------------------------------------------------------------
# Serie
# ---------------------------------------------------------------------------
class SerieLluvia:
    def __init__(self, valores, notas=None, detalle=None):
        self.notas = notas or {}
        self.detalle = detalle or {}
        conocidos = [d for d, v in valores.items() if v is not None]
        if not conocidos:
            self.inicio = self.fin = None
            self.v = {}
            self.conocidos = []
            return
        self.inicio, self.fin = min(conocidos), max(conocidos)
        self.v = {}
        d = self.inicio
        while d <= self.fin:
            self.v[d] = valores.get(d)
            d += timedelta(days=1)
        self.conocidos = [(d, v) for d, v in sorted(self.v.items()) if v is not None]
        self._cache = {}

    # -- básicos ------------------------------------------------------------
    def get(self, d):
        return self.v.get(d)

    def huecos(self):
        """Lista de (desde, hasta) sin dato dentro de la serie."""
        res, ini, prev = [], None, None
        for d, v in sorted(self.v.items()):
            if v is None:
                if ini is None:
                    ini = d
                prev = d
            elif ini is not None:
                res.append((ini, prev))
                ini = None
        if ini is not None:
            res.append((ini, prev))
        return res

    def periodo(self, desde, hasta):
        """Estadística de un periodo (incluye los dos extremos)."""
        total, con_dato, lluviosos, maximo, n = 0.0, 0, 0, None, 0
        d = desde
        while d <= hasta:
            n += 1
            v = self.v.get(d)
            if v is not None:
                con_dato += 1
                total += v
                if v > 0:
                    lluviosos += 1
                    if maximo is None or v > maximo[0]:
                        maximo = (v, d)
            d += timedelta(days=1)
        return {"total": round(total, 2), "con_dato": con_dato, "dias": n,
                "lluviosos": lluviosos, "max": maximo,
                "completo": con_dato == n and n > 0, "desde": desde, "hasta": hasta}

    def _agrupado(self, clave):
        if clave in self._cache:
            return self._cache[clave]
        grupos = {}
        if self.inicio:
            if clave == "mes":
                a, m = self.inicio.year, self.inicio.month
                while (a, m) <= (self.fin.year, self.fin.month):
                    grupos[(a, m)] = self.periodo(date(a, m, 1), date(a, m, _ultimo_dia(a, m)))
                    a, m = (a + 1, 1) if m == 12 else (a, m + 1)
            elif clave == "anio":
                for a in range(self.inicio.year, self.fin.year + 1):
                    grupos[a] = self.periodo(date(a, 1, 1), date(a, 12, 31))
            elif clave == "hidro":
                a0 = inicio_hidro(self.inicio).year
                a1 = inicio_hidro(self.fin).year
                for a in range(a0, a1 + 1):
                    grupos[a] = self.periodo(date(a, 9, 1), date(a + 1, 8, 31))
        self._cache[clave] = grupos
        return grupos

    def meses(self):
        return self._agrupado("mes")

    def anios(self):
        return self._agrupado("anio")

    def hidros(self):
        return self._agrupado("hidro")

    def meses_completos(self, m=None, excluir=None):
        return {k: p for k, p in self.meses().items()
                if p["completo"] and (m is None or k[1] == m) and k != excluir}

    def media_mes(self, m, excluir=None):
        tot = [p["total"] for p in self.meses_completos(m, excluir).values()]
        return (sum(tot) / len(tot), len(tot)) if tot else (None, 0)

    def media_anual(self):
        tot = [p["total"] for p in self.anios().values() if p["completo"]]
        return (sum(tot) / len(tot), len(tot)) if tot else (None, 0)

    def media_hidro(self):
        tot = [p["total"] for p in self.hidros().values() if p["completo"]]
        return (sum(tot) / len(tot), len(tot)) if tot else (None, 0)

    def media_hidro_a_fecha(self, fecha):
        """Media de lo acumulado desde el 1 de septiembre hasta el mismo día
        y mes de 'fecha', en los años hidrológicos completos."""
        sumas = []
        for a, p in self.hidros().items():
            if not p["completo"]:
                continue
            ini = date(a, 9, 1)
            anio_fin = a if fecha.month >= MES_INICIO_HIDRO else a + 1
            fin = date(anio_fin, fecha.month, min(fecha.day, _ultimo_dia(anio_fin, fecha.month)))
            sumas.append(self.periodo(ini, fin)["total"])
        return (sum(sumas) / len(sumas), len(sumas)) if sumas else (None, 0)

    def rachas(self, seca=True):
        """Lista de (longitud, desde, hasta) de días seguidos secos (o lluviosos)."""
        res, ini, n, prev = [], None, 0, None
        for d, v in sorted(self.v.items()):
            cumple = v is not None and ((v == 0) if seca else (v > 0))
            if cumple:
                if n == 0:
                    ini = d
                n += 1
                prev = d
            else:
                if n:
                    res.append((n, ini, prev))
                n = 0
        if n:
            res.append((n, ini, prev))
        return res

    def racha_seca_actual(self):
        n, d = 0, self.fin
        while d and self.v.get(d) == 0:
            n += 1
            d -= timedelta(days=1)
        return n

    def ranking_dia(self, mm, excluir=None):
        """Puesto que ocuparía un día con 'mm' entre todos los días de la serie."""
        return 1 + sum(1 for d, v in self.conocidos if v > mm and d != excluir)


def inicio_hidro(d):
    return date(d.year if d.month >= MES_INICIO_HIDRO else d.year - 1, MES_INICIO_HIDRO, 1)


def etiqueta_hidro(a):
    return f"{a}-{str(a + 1)[-2:]}"


def _rango_anios(claves):
    anios = sorted({k[0] if isinstance(k, tuple) else k for k in claves})
    return f"{anios[0]}-{anios[-1]}" if anios else ""


def _aviso_incompleto(p, hoy_fin=None):
    if p["completo"]:
        return None
    faltan = p["dias"] - p["con_dato"]
    if hoy_fin and p["hasta"] > hoy_fin:
        return f"<i>Periodo en curso, datos hasta el {hoy_fin.strftime('%d/%m/%Y')}</i>"
    return f"<i>⚠️ Faltan datos de {faltan} {'día' if faltan == 1 else 'días'}</i>"


def _pct(v, media):
    if not media:
        return ""
    return f"{v / media * 100:.0f}%"


# ---------------------------------------------------------------------------
# Comparaciones (resumen de las 21:00, registro, resumen mensual)
# ---------------------------------------------------------------------------
def comparar_dia(serie, mm, fecha, rnd=random, publico=False):
    """Líneas de 'en la historia' para un día con 'mm' litros.
    publico=True: frases explicadas para Facebook."""
    if mm is None or mm < 1 or not serie.conocidos:
        return []
    lineas = []
    otros = [(d, v) for d, v in serie.conocidos if v > 0 and d != fecha]
    tol = max(1.0, mm * 0.1)
    cercanos = [x for x in otros if abs(x[1] - mm) <= tol]
    iguales = [x for x in cercanos if abs(x[1] - mm) < 0.05]
    if iguales:
        d, v = rnd.choice(iguales)
        extra = f" (y {len(iguales) - 1} días más)" if len(iguales) > 1 else ""
        if publico:
            extra = (f". Ha pasado otras {len(iguales) - 1} veces más desde {serie.inicio.year}"
                     if len(iguales) > 1 else "")
            lineas.append(f"🔁 Ha caído exactamente lo mismo que el {_f(d)}: {_mm(v)} L/m²{extra}.")
        else:
            lineas.append(f"🔁 Lo mismo que el {_f(d)}: {_mm(v)} L/m²{extra}")
    elif cercanos:
        d, v = rnd.choice(cercanos)
        if publico:
            n = len(cercanos)
            lineas.append(f"🔁 Una lluvia parecida a la del {_f(d)}, cuando cayeron {_mm(v)} L/m². "
                          f"Desde {serie.inicio.year} ha habido "
                          f"{'1 día' if n == 1 else f'{n} días'} con una cantidad similar.")
        else:
            lineas.append(f"🔁 Parecido al {_f(d)}: {_mm(v)} L/m² "
                          f"({len(cercanos)} {'día parecido' if len(cercanos) == 1 else 'días parecidos'} en la serie)")
    elif otros:
        d, v = min(otros, key=lambda x: abs(x[1] - mm))
        if publico:
            lineas.append(f"🔁 El día más parecido desde {serie.inicio.year} fue el {_f(d)}, "
                          f"con {_mm(v)} L/m².")
        else:
            lineas.append(f"🔁 El día más parecido de la serie: {_f(d)} con {_mm(v)} L/m²")

    anteriores = [(d, v) for d, v in otros if v >= mm and d < fecha]
    if not [x for x in otros if x[1] >= mm]:
        lineas.append(f"🏆 <b>¡El día más lluvioso desde {serie.inicio.year}!</b>")
    elif anteriores:
        d, v = anteriores[-1]
        if (fecha - d).days > 60:
            if publico:
                lineas.append(f"📈 Es la mayor lluvia en un solo día desde el {_f(d)}, "
                              f"cuando cayeron {_mm(v)} L/m².")
            else:
                lineas.append(f"📈 No llovía tanto en un día desde el {_f(d)} ({_mm(v)} L/m²)")
    puesto = serie.ranking_dia(mm, excluir=fecha)
    if puesto <= 100:
        if publico:
            lineas.append(f"🥇 Es el día número {puesto} con más lluvia de todos los "
                          f"registrados desde {serie.inicio.year}.")
        else:
            lineas.append(f"🥇 Puesto {puesto} entre los días más lluviosos desde {serie.inicio.year}")
    return lineas


def _mes_parecido(serie, total, a, m):
    completos = serie.meses_completos(excluir=(a, m))
    if not completos:
        return None
    tol = max(2.0, total * 0.1)
    mismos = [(k, p) for k, p in completos.items() if k[1] == m and abs(p["total"] - total) <= tol]
    if mismos:
        return min(mismos, key=lambda x: abs(x[1]["total"] - total))
    return min(completos.items(), key=lambda x: abs(x[1]["total"] - total))


def comparar_mes(serie, total, a, m, en_curso=False, publico=False):
    """Compara la lluvia de un mes (terminado o en curso) con la serie."""
    lineas = []
    nombre = NOMBRES_MES[m]
    media, n = serie.media_mes(m, excluir=(a, m))
    if media:
        if en_curso:
            lineas.append(f"📊 {nombre.capitalize()} lleva el {_pct(total, media)} de lo que llueve "
                          f"de media en todo el mes ({_mm(media)} L/m², {n} años)")
        else:
            lineas.append(f"📊 Media de {nombre}: {_mm(media)} L/m² ({n} años) → "
                          f"este ha sido el {_pct(total, media)} de lo normal")
    completos = serie.meses_completos(m, excluir=(a, m))
    if completos:
        superados = sum(1 for p in completos.values() if total > p["total"])
        if en_curso:
            if superados and publico:
                lineas.append(f"📈 En lo que va de mes ya ha llovido más que en {superados} de los "
                              f"{len(completos)} meses de {nombre} registrados desde {serie.inicio.year}.")
            elif superados:
                lineas.append(f"📈 Ya ha llovido más que en {superados} de los {len(completos)} "
                              f"{plural_mes(m)} registrados")
        else:
            puesto = len(completos) - superados + 1
            if superados == len(completos):
                lineas.append(f"🏆 <b>¡El {nombre} más lluvioso desde {serie.inicio.year}!</b>")
            elif total < min(p["total"] for p in completos.values()):
                lineas.append(f"🏜 El {nombre} más seco de la serie")
            else:
                lineas.append(f"🏅 Puesto {puesto} de {len(completos) + 1} {plural_mes(m)} más lluviosos")
    if total >= 1:
        parecido = _mes_parecido(serie, total, a, m)
        if parecido:
            (pa, pm), p = parecido
            if publico and en_curso:
                lineas.append(f"🔁 Lo que llevamos de mes ya es parecido a lo que llovió en todo "
                              f"{NOMBRES_MES[pm]} de {pa} ({_mm(p['total'])} L/m²).")
            elif publico:
                lineas.append(f"🔁 Un mes parecido fue {NOMBRES_MES[pm]} de {pa}, "
                              f"con {_mm(p['total'])} L/m².")
            else:
                lineas.append(f"🔁 Un mes parecido: {NOMBRES_MES[pm]} de {pa} con {_mm(p['total'])} L/m²")
    return lineas


def comparar_hidro(serie, total, fecha, corto=False, publico=False):
    media, n = serie.media_hidro_a_fecha(fecha)
    if not media:
        return []
    if publico:
        pct = total / media * 100
        estado = ("por debajo de lo normal" if pct < 90 else
                  "por encima de lo normal" if pct > 110 else "dentro de lo normal")
        return [f"🪣 Desde el 1 de Septiembre (inicio del año hidrológico) lo normal a "
                f"estas alturas es haber recogido unos {_lit(media)}. Llevamos {_lit(total)}, "
                f"el {pct:.0f}% de lo que suele caer: vamos {estado}."]
    if corto:  # cuando el total ya se ha dicho en el mismo mensaje
        return [f"🪣 A {fecha.day} de {NOMBRES_MES[fecha.month]} lo normal es llevar "
                f"{_mm(media)} L/m² en el año hidrológico (vamos al {_pct(total, media)})"]
    ini = inicio_hidro(fecha)
    return [f"🪣 Año hidrológico {etiqueta_hidro(ini.year)}: {_mm(total)} L/m² — "
            f"a {fecha.day} de {NOMBRES_MES[fecha.month]} lo normal es llevar {_mm(media)} L/m² "
            f"(vamos al {_pct(total, media)})"]


# ---------------------------------------------------------------------------
# "En la historia" de un día de lluvia: candidatos y elección aleatoria
# ---------------------------------------------------------------------------
# Cada día de lluvia se generan todas las comparaciones posibles, cada una con
# una clave y un "interés" (peso). Se eligen 1 o 2 al azar, favoreciendo las
# más llamativas y evitando las que salieron el último día de lluvia, para que
# el mensaje no sea siempre el mismo. Los récords (peso >= RECORD) salen siempre.
RECORD = 50


def mes_cap(m):
    """Nombre del mes con mayúscula inicial ('Noviembre')."""
    return NOMBRES_MES[m].capitalize()


def fecha_larga(d):
    """'19 de Marzo de 2003'."""
    return f"{d.day} de {mes_cap(d.month)} de {d.year}"


def _litros(v):
    return f"{_mm(v)} L/m²"


def _veces(n):
    return "1 vez" if n == 1 else f"{n} veces"


def candidatos_dia(serie, mm, fecha, rnd=random):
    """Comparaciones de la lluvia de un día con la serie: [(clave, peso, texto)]."""
    if mm is None or mm < 1 or not serie.conocidos:
        return []
    c = []
    desde = serie.inicio.year
    otros = [(d, v) for d, v in serie.conocidos if v > 0 and d != fecha]
    if not otros:
        return c

    # Día parecido
    tol = max(1.0, mm * 0.1)
    cercanos = [x for x in otros if abs(x[1] - mm) <= tol]
    iguales = [x for x in cercanos if abs(x[1] - mm) < 0.05]
    if iguales:
        d, v = rnd.choice(iguales)
        extra = (f" Ha pasado {_veces(len(iguales) - 1)} más desde {desde}."
                 if len(iguales) > 1 else " Es la única vez desde " + str(desde) + ".")
        c.append(("dia_igual", 4,
                  f"🔁 Ha caído exactamente lo mismo que el {fecha_larga(d)}: {_litros(v)}.{extra}"))
    elif cercanos:
        d, v = rnd.choice(cercanos)
        n = len(cercanos)
        c.append(("dia_parecido", 4 if n <= 10 else 2,
                  f"🔁 Ha sido una lluvia parecida a la del {fecha_larga(d)}, cuando cayeron "
                  f"{_litros(v)}. Desde {desde} ha habido "
                  f"{'1 día' if n == 1 else f'{n} días'} con una cantidad similar."))
    else:
        d, v = min(otros, key=lambda x: abs(x[1] - mm))
        c.append(("dia_parecido", 3,
                  f"🔁 El día más parecido desde {desde} fue el {fecha_larga(d)}, "
                  f"con {_litros(v)}."))

    # Récord o "no llovía tanto desde..."
    anteriores = [(d, v) for d, v in otros if v >= mm and d < fecha]
    if not [x for x in otros if x[1] >= mm]:
        c.append(("dia_record", RECORD + 50,
                  f"🏆 <b>¡Es el día más lluvioso registrado desde {desde}!</b>"))
    elif anteriores:
        d, v = anteriores[-1]
        dias = (fecha - d).days
        if dias > 60:
            c.append(("dia_desde", 3 + min(dias / 365 * 2, 10),
                      f"📈 Es la mayor lluvia en un solo día desde el {fecha_larga(d)}, "
                      f"cuando cayeron {_litros(v)}."))

    # Puesto entre los días más lluviosos
    puesto = serie.ranking_dia(mm, excluir=fecha)
    if 1 < puesto <= 100:
        n_lluvia = len(otros) + 1
        c.append(("dia_puesto", 9 if puesto <= 10 else 5 if puesto <= 30 else 2,
                  f"🥇 Es el día número {puesto} con más lluvia de los {_miles(n_lluvia)} "
                  f"días de lluvia registrados desde {desde}."))

    # Tal día como hoy en años anteriores
    mismos = []
    for a in range(desde, fecha.year):
        try:
            v = serie.get(date(a, fecha.month, fecha.day))
        except ValueError:
            continue
        if v is not None:
            mismos.append((a, v))
    con_lluvia = [(a, v) for a, v in mismos if v >= 1]
    if len(mismos) >= 10:
        dia_txt = f"{fecha.day} de {mes_cap(fecha.month)}"
        if not con_lluvia:
            c.append(("tal_dia", 6, f"📅 En los {len(mismos)} años anteriores no había llovido "
                                    f"nunca un {dia_txt}."))
        else:
            a, v = max(con_lluvia, key=lambda x: x[1])
            if mm > v:
                txt = (f"📅 Es el {dia_txt} más lluvioso desde {desde}: el anterior máximo "
                       f"fue en {a}, con {_litros(v)}.")
                peso = 6
            else:
                txt = (f"📅 Un {dia_txt} ha llovido {_veces(len(con_lluvia))} en los "
                       f"{len(mismos)} años anteriores. El más lluvioso fue el de {a}, "
                       f"con {_litros(v)}.")
                peso = 3
            c.append(("tal_dia", peso, txt))

    # Fin de una racha seca / varios días seguidos lloviendo
    secos, d = 0, fecha - timedelta(days=1)
    while serie.get(d) == 0:
        secos += 1
        d -= timedelta(days=1)
    if secos >= 7:
        c.append(("racha_seca", 4 + min(secos / 7, 8),
                  f"☔ Se acaba una racha de {secos} días seguidos sin llover."))
    seguidos, d = 1, fecha - timedelta(days=1)
    while (serie.get(d) or 0) >= 1:
        seguidos += 1
        d -= timedelta(days=1)
    if seguidos >= 3:
        c.append(("racha_lluvia", 2 + min(seguidos, 8),
                  f"🌧 Ya son {seguidos} días seguidos con lluvia."))
    return c


def candidatos_mes(serie, total, a, m):
    """Comparaciones de lo que lleva llovido el mes en curso: [(clave, peso, texto)]."""
    c = []
    if total is None or total < 1:
        return c
    nombre = mes_cap(m)
    desde = serie.inicio.year
    media, n = serie.media_mes(m, excluir=(a, m))
    if media:
        pct = total / media * 100
        if pct >= 100:
            c.append(("mes_media", 4 + min((pct - 100) / 25, 6),
                      f"📊 En lo que va de {nombre} ya ha llovido el {pct:.0f}% de lo que llueve "
                      f"de media en todo el mes ({_litros(media)})."))
        else:
            c.append(("mes_media", 2,
                      f"📊 {nombre} lleva el {pct:.0f}% de lo que llueve de media en todo "
                      f"el mes ({_litros(media)}, media de {n} años)."))
    completos = serie.meses_completos(m, excluir=(a, m))
    if completos:
        superados = sum(1 for p in completos.values() if total > p["total"])
        if superados == len(completos):
            c.append(("mes_record", RECORD,
                      f"🏆 <b>¡Ya es el {nombre} más lluvioso desde {desde}!</b>"))
        elif superados:
            frac = superados / len(completos)
            c.append(("mes_superados", 2 + (8 * frac if frac >= 0.5 else 0),
                      f"📈 En lo que va de mes ya ha llovido más que en {superados} de los "
                      f"{len(completos)} meses de {nombre} registrados desde {desde}."))
    parecido = _mes_parecido(serie, total, a, m)
    if parecido:
        (pa, pm), p = parecido
        c.append(("mes_parecido", 2,
                  f"🔁 Lo que llevamos de mes ya se parece a lo que llovió en todo "
                  f"{mes_cap(pm)} de {pa} ({_litros(p['total'])})."))
    return c


def candidatos_hidro(serie, total, fecha):
    media, n = serie.media_hidro_a_fecha(fecha)
    if not media or total is None:
        return []
    pct = total / media * 100
    estado = ("por debajo de lo normal" if pct < 90 else
              "por encima de lo normal" if pct > 110 else "dentro de lo normal")
    peso = 6 if pct < 60 or pct > 140 else 3 if pct < 80 or pct > 120 else 2
    return [("hidro", peso,
             f"🪣 Desde el 1 de Septiembre, inicio del año hidrológico, lo normal a estas "
             f"alturas es haber recogido unos {_litros(media)}. Llevamos {_litros(total)}, "
             f"el {pct:.0f}% de esa cantidad: vamos {estado}.")]


def _grupo(clave):
    return clave.split("_")[0] if clave.split("_")[0] in ("mes", "hidro") else "dia"


def elegir_candidatos(cands, recientes=(), rnd=random, maximo=None):
    """Elige 1 o 2 comparaciones: los récords siempre; el resto al azar según su
    interés, sin repetir las 'recientes' (si queda alguna otra) y como mucho
    una por grupo (día / mes / año hidrológico)."""
    if not cands:
        return []
    maximo = maximo or rnd.choice((1, 2, 2))
    elegidos = [x for x in cands if x[1] >= RECORD]
    resto = [x for x in cands if x[1] < RECORD and x[0] not in recientes] \
        or [x for x in cands if x[1] < RECORD]
    while len(elegidos) < maximo and resto:
        grupos = {_grupo(k) for k, _, _ in elegidos}
        pool = [x for x in resto if _grupo(x[0]) not in grupos] or resto
        x = rnd.choices(pool, weights=[p for _, p, _ in pool])[0]
        elegidos.append(x)
        resto.remove(x)
    return elegidos


def cierre_periodo(serie, a, hidro=False):
    """Comparativa al terminar un año natural (dic) o hidrológico (ago)."""
    grupos = serie.hidros() if hidro else serie.anios()
    p = grupos.get(a)
    if not p:
        return []
    nombre = f"año hidrológico {etiqueta_hidro(a)}" if hidro else f"año {a}"
    media, n = serie.media_hidro() if hidro else serie.media_anual()
    lineas = [f"🎆 <b>Cierre del {nombre}: {_mm(p['total'])} L/m²</b> en {p['lluviosos']} días de lluvia"]
    if media:
        lineas.append(f"📊 Media ({n} años completos): {_mm(media)} L/m² → {_pct(p['total'], media)}")
    completos = sorted((x["total"] for k, x in grupos.items() if x["completo"] and k != a), reverse=True)
    if p["completo"] and completos:
        puesto = 1 + sum(1 for t in completos if t > p["total"])
        lineas.append(f"🏅 Puesto {puesto} de {len(completos) + 1}")
    return lineas


# ---------------------------------------------------------------------------
# Consultas bajo demanda (/lluvia, /efemerides)
# ---------------------------------------------------------------------------
def mensaje_dia(serie, d, hoy=None):
    hoy = hoy or date.today()
    if d >= hoy:
        return "El día de hoy aún no ha terminado: usa /hoy para ver lo que lleva."
    if not serie.inicio or d < serie.inicio:
        return f"La serie empieza el {_f(serie.inicio)}." if serie.inicio else "No hay datos de lluvia."
    v = serie.get(d)
    titulo = f"🌧 <b>Lluvia del {DIAS_SEMANA[d.weekday()]} {_f(d)}</b>"
    if v is None:
        return f"{titulo}\n\nNo hay dato de ese día (hueco en la serie)."
    lineas = [titulo, ""]
    if v > 0:
        lineas.append(f"Cayeron <b>{_mm(v)} L/m²</b>{detalle_estacion(serie.detalle.get(d))}")
    else:
        lineas.append("☀️ No llovió.")
    if d in serie.notas:
        lineas.append(f"📝 {serie.notas[d]}")

    mes = serie.meses().get((d.year, d.month))
    if mes:
        lineas += ["", f"🗓 {NOMBRES_MES[d.month].capitalize()} de {d.year}: {_mm(mes['total'])} L/m² "
                       f"en {mes['lluviosos']} días de lluvia"]
    if v > 0:
        puesto = serie.ranking_dia(v)
        if puesto <= 100:
            lineas.append(f"🥇 Puesto {puesto} entre los días más lluviosos de la serie")
    # Mismo día en otros años
    mismos = [(a, serie.get(date(a, d.month, d.day)))
              for a in range(serie.inicio.year, serie.fin.year + 1)
              if a != d.year and _existe(a, d.month, d.day)]
    mismos = [(a, x) for a, x in mismos if x is not None]
    if mismos:
        llovio = [(a, x) for a, x in mismos if x > 0]
        txt = f"📅 Un {d.day} de {NOMBRES_MES[d.month]} ha llovido en {len(llovio)} de {len(mismos)} años más"
        if llovio:
            a, x = max(llovio, key=lambda t: t[1])
            txt += f"; el que más, {a} ({_mm(x)} L/m²)"
        lineas.append(txt)
    return "\n".join(lineas)


def _existe(a, m, d):
    return d <= _ultimo_dia(a, m)


def mensaje_mes(serie, a, m):
    """Total del mes, comparativa y lista de días de lluvia."""
    p = serie.meses().get((a, m))
    nombre = f"{NOMBRES_MES[m].capitalize()} {a}"
    if not p or p["con_dato"] == 0:
        return f"No hay datos de lluvia de {NOMBRES_MES[m]} {a}."
    lineas = [f"🌧 <b>Lluvia — {nombre}</b>", ""]
    n = p["lluviosos"]
    lineas.append(f"Total: <b>{_mm(p['total'])} L/m²</b> en {n} {'día' if n == 1 else 'días'} de lluvia")
    aviso = _aviso_incompleto(p, serie.fin)
    if aviso:
        lineas.append(aviso)
    en_curso = p["hasta"] > serie.fin
    if p["completo"] or en_curso:
        lineas += comparar_mes(serie, p["total"], a, m, en_curso=en_curso)

    dias = [(d, v) for d, v in serie.conocidos if d.year == a and d.month == m and v > 0]
    if dias:
        lineas += ["", "<b>Días de lluvia:</b>"]
        maximo = max(v for _, v in dias)
        for d, v in dias:
            nota = f" 📝 {serie.notas[d]}" if d in serie.notas else ""
            marca = " ⭐" if v == maximo and len(dias) > 1 else ""
            lineas.append(f"• {d.strftime('%d/%m')}: <b>{_mm(v)}</b>{marca}"
                          f"{detalle_estacion(serie.detalle.get(d))}{nota}")
    return "\n".join(lineas)


def _bloque_meses(serie, claves):
    meses = serie.meses()
    datos = [(k, meses.get(k)) for k in claves]
    maximo = max((p["total"] for _, p in datos if p and p["con_dato"]), default=0)
    lineas = []
    for (a, m), p in datos:
        if not p or p["con_dato"] == 0:
            lineas.append(f"<code>{ABREV_MES[m]}</code>  sin datos")
            continue
        marca = "" if p["completo"] else " *"
        lineas.append(f"<code>{ABREV_MES[m]} {_barra(p['total'], maximo)}</code> {_mm(p['total'])}{marca}")
    return lineas


def _resumen_periodo(serie, p, titulo, claves_meses, grupos, media, n_media):
    if not p or p["con_dato"] == 0:
        return None
    lineas = [titulo, ""]
    lineas.append(f"Total: <b>{_mm(p['total'])} L/m²</b> en {p['lluviosos']} días de lluvia")
    aviso = _aviso_incompleto(p, serie.fin)
    if aviso:
        lineas.append(aviso)
    if media:
        lineas.append(f"📊 Media ({n_media} años completos): {_mm(media)} L/m² → {_pct(p['total'], media)}")
    completos = {k: x for k, x in grupos.items() if x["completo"]}
    if p["completo"] and len(completos) > 1:
        orden = sorted(completos.values(), key=lambda x: -x["total"])
        puesto = 1 + sum(1 for x in orden if x["total"] > p["total"])
        extra = " — ¡el más lluvioso!" if puesto == 1 else (" — el más seco" if puesto == len(orden) else "")
        lineas.append(f"🏅 Puesto {puesto} de {len(orden)}{extra}")
    if p["max"]:
        v, d = p["max"]
        lineas.append(f"🌊 Día más lluvioso: {_f(d)} ({_mm(v)} L/m²)")
    meses = serie.meses()
    con_dato = [(k, meses[k]) for k in claves_meses if k in meses and meses[k]["completo"]]
    if con_dato:
        k, x = max(con_dato, key=lambda t: t[1]["total"])
        lineas.append(f"📅 Mes más lluvioso: {NOMBRES_MES[k[1]]} ({_mm(x['total'])} L/m²)")
    lineas += [""] + _bloque_meses(serie, claves_meses)
    if any(k in meses and not meses[k]["completo"] and meses[k]["con_dato"] for k in claves_meses):
        lineas.append("<i>* mes incompleto</i>")
    return lineas


def mensaje_anio(serie, a):
    p = serie.anios().get(a)
    media, n = serie.media_anual()
    lineas = _resumen_periodo(serie, p, f"🌧 <b>Lluvia del año {a}</b>",
                              [(a, m) for m in range(1, 13)], serie.anios(), media, n)
    if not lineas:
        return f"No hay datos de lluvia de {a}.", None
    return "\n".join(lineas), teclado_meses_lluvia([(a, m) for m in range(1, 13)], serie)


def mensaje_hidro(serie, a):
    p = serie.hidros().get(a)
    media, n = serie.media_hidro()
    claves = [(a, m) for m in range(9, 13)] + [(a + 1, m) for m in range(1, 9)]
    lineas = _resumen_periodo(serie, p, f"🪣 <b>Año hidrológico {etiqueta_hidro(a)}</b> "
                                        f"(1/9/{a} – 31/8/{a + 1})",
                              claves, serie.hidros(), media, n)
    if not lineas:
        return f"No hay datos del año hidrológico {etiqueta_hidro(a)}.", None
    return "\n".join(lineas), teclado_meses_lluvia(claves, serie)


def teclado_meses_lluvia(claves, serie):
    meses = serie.meses()
    botones = [{"text": f"{ABREV_MES[m]} {str(a)[-2:]}", "callback_data": f"lm:{a}:{m}"}
               for a, m in claves if (a, m) in meses and meses[(a, m)]["con_dato"]]
    if not botones:
        return None
    return {"inline_keyboard": [botones[i:i + 4] for i in range(0, len(botones), 4)]}


def mensaje_general(serie, hoy=None):
    hoy = hoy or date.today()
    if not serie.inicio:
        return "No hay datos de lluvia."
    fin = serie.fin
    lineas = [f"🌧 <b>Lluvia — serie desde el {_f(serie.inicio)}</b>",
              f"<i>Datos hasta el {_f(fin)}</i>", ""]
    ini_h = inicio_hidro(fin)
    tot_h = serie.periodo(ini_h, fin)["total"]
    lineas += comparar_hidro(serie, tot_h, fin)
    p_mes = serie.periodo(fin.replace(day=1), fin)
    media_m, _ = serie.media_mes(fin.month, excluir=(fin.year, fin.month))
    txt = f"🗓 {NOMBRES_MES[fin.month].capitalize()} {fin.year}: {_mm(p_mes['total'])} L/m²"
    if media_m:
        txt += f" (media del mes completo: {_mm(media_m)})"
    lineas.append(txt)
    p_anio = serie.periodo(date(fin.year, 1, 1), fin)
    lineas.append(f"📅 Año {fin.year}: {_mm(p_anio['total'])} L/m²")
    seca = serie.racha_seca_actual()
    if seca:
        lineas.append(f"☀️ Días seguidos sin llover: {seca}")
    lineas += ["", "🏆 <b>Récords</b>"] + lineas_records(serie)
    lineas += ["", "<b>Consultas</b>",
               "/lluvia 2000 — un año",
               "/lluvia 2000-01 — año hidrológico",
               "/lluvia marzo 2000 — un mes",
               "/lluvia 15/03/2000 — un día (también: ayer)",
               "/lluvia top — rankings",
               "/efemerides — tal día como hoy",
               "/curiosidad — un dato curioso"]
    return "\n".join(lineas)


def lineas_records(serie):
    lineas = []
    if serie.conocidos:
        d, v = max(serie.conocidos, key=lambda x: x[1])
        lineas.append(f"🌊 Día más lluvioso: <b>{_mm(v)} L/m²</b> ({_f(d)})")
    meses = serie.meses_completos()
    if meses:
        (a, m), p = max(meses.items(), key=lambda x: x[1]["total"])
        lineas.append(f"🗓 Mes más lluvioso: <b>{_mm(p['total'])} L/m²</b> ({NOMBRES_MES[m]} {a})")
    anios = {a: p for a, p in serie.anios().items() if p["completo"]}
    if anios:
        a, p = max(anios.items(), key=lambda x: x[1]["total"])
        a2, p2 = min(anios.items(), key=lambda x: x[1]["total"])
        lineas.append(f"📅 Año más lluvioso: <b>{_mm(p['total'])} L/m²</b> ({a})")
        lineas.append(f"🏜 Año más seco: <b>{_mm(p2['total'])} L/m²</b> ({a2})")
    secas = serie.rachas(seca=True)
    if secas:
        n, d1, d2 = max(secas)
        lineas.append(f"☀️ Racha más larga sin llover: <b>{n} días</b> ({_f(d1)} – {_f(d2)})")
    return lineas


def mensaje_ranking(serie):
    if not serie.conocidos:
        return "No hay datos de lluvia."
    lineas = [f"🏆 <b>Rankings de lluvia desde {serie.inicio.year}</b>", "", "<b>Días más lluviosos</b>"]
    medallas = ["🥇", "🥈", "🥉"]
    for i, (d, v) in enumerate(sorted(serie.conocidos, key=lambda x: -x[1])[:10]):
        lineas.append(f"{medallas[i] if i < 3 else f'{i + 1}.'} {_f(d)}: <b>{_mm(v)}</b>")
    meses = sorted(serie.meses_completos().items(), key=lambda x: -x[1]["total"])
    lineas += ["", "<b>Meses más lluviosos</b>"]
    for i, ((a, m), p) in enumerate(meses[:5]):
        lineas.append(f"{i + 1}. {NOMBRES_MES[m].capitalize()} {a}: <b>{_mm(p['total'])}</b>")
    anios = sorted(((a, p) for a, p in serie.anios().items() if p["completo"]), key=lambda x: -x[1]["total"])
    if anios:
        lineas += ["", "<b>Años más lluviosos</b>"]
        lineas += [f"{i + 1}. {a}: <b>{_mm(p['total'])}</b>" for i, (a, p) in enumerate(anios[:5])]
        lineas += ["", "<b>Años más secos</b>"]
        lineas += [f"{i + 1}. {a}: <b>{_mm(p['total'])}</b>" for i, (a, p) in enumerate(anios[::-1][:5])]
    hidros = sorted(((a, p) for a, p in serie.hidros().items() if p["completo"]), key=lambda x: -x[1]["total"])
    if hidros:
        lineas += ["", "<b>Años hidrológicos</b>",
                   f"Más lluvioso: {etiqueta_hidro(hidros[0][0])} ({_mm(hidros[0][1]['total'])})",
                   f"Más seco: {etiqueta_hidro(hidros[-1][0])} ({_mm(hidros[-1][1]['total'])})"]
    secas = sorted(serie.rachas(seca=True), reverse=True)[:3]
    lluviosas = sorted(serie.rachas(seca=False), reverse=True)[:1]
    if secas:
        lineas += ["", "<b>Rachas</b>"]
        for n, d1, d2 in secas:
            lineas.append(f"☀️ {n} días sin llover ({_f(d1)} – {_f(d2)})")
        for n, d1, d2 in lluviosas:
            lineas.append(f"🌧 {n} días seguidos lloviendo ({_f(d1)} – {_f(d2)})")
    huecos = [h for h in serie.huecos() if (h[1] - h[0]).days >= 0]
    if huecos:
        lineas += ["", "<i>Sin datos: " + ", ".join(f"{_f(a)} – {_f(b)}" for a, b in huecos) + "</i>"]
    return "\n".join(lineas)


def mensaje_efemerides(serie, dia, mes):
    if not serie.inicio:
        return "No hay datos de lluvia."
    if not _existe(2000, mes, dia):
        return "Esa fecha no existe."
    datos = []
    for a in range(serie.inicio.year, serie.fin.year + 1):
        if _existe(a, mes, dia):
            v = serie.get(date(a, mes, dia))
            if v is not None:
                datos.append((a, v))
    titulo = f"📅 <b>Un {dia} de {NOMBRES_MES[mes]} en la serie</b>"
    if not datos:
        return f"{titulo}\n\nNo hay datos de ese día."
    llovio = [(a, v) for a, v in datos if v > 0]
    lineas = [titulo, "", f"Ha llovido en <b>{len(llovio)} de {len(datos)}</b> años"]
    if llovio:
        media = sum(v for _, v in llovio) / len(llovio)
        lineas.append(f"Cuando llueve, caen de media {_mm(media)} L/m²")
        lineas.append("")
        maximo = max(v for _, v in llovio)
        for a, v in llovio:
            nota = f" 📝 {serie.notas[date(a, mes, dia)]}" if date(a, mes, dia) in serie.notas else ""
            lineas.append(f"• {a}: <b>{_mm(v)}</b>{' ⭐' if v == maximo else ''}{nota}")
    # Lo más fuerte en ±3 días
    cerca = []
    for a in range(serie.inicio.year, serie.fin.year + 1):
        if not _existe(a, mes, dia):
            continue
        base = date(a, mes, dia)
        for k in range(-3, 4):
            d = base + timedelta(days=k)
            v = serie.get(d)
            if k and v:
                cerca.append((v, d))
    if cerca:
        v, d = max(cerca)
        lineas += ["", f"🌊 En los días de alrededor, lo más fuerte: {_f(d)} con {_mm(v)} L/m²"]
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Curiosidades aleatorias
# ---------------------------------------------------------------------------
# Textos pensados para la Página de Facebook (público amplio): frases
# completas, fechas con el mes escrito, números con coma decimal y nada de
# porcentajes raros ni jerga.
def _n(v):
    """12.0 -> '12'; 12.46 -> '12,5'."""
    v = round(v, 1)
    return f"{v:.0f}" if v == int(v) else f"{v:.1f}".replace(".", ",")


def _lit(v):
    return f"{_n(v) if v < 100 else _miles(v)} litros por m²"


def _rango(d1, d2):
    """'del 26 de Mayo al 25 de Noviembre de 2009' (o con los dos años)."""
    if d1.year == d2.year:
        return f"del {d1.day} de {mes_cap(d1.month)} al {fecha_larga(d2)}"
    return f"del {fecha_larga(d1)} al {fecha_larga(d2)}"


def _cada(veces, anios):
    """Frecuencia legible: 'unas 3 veces al año', 'una vez cada 4 años'..."""
    if not anios or not veces:
        return ""
    r = veces / anios
    if r >= 1.5:
        return f"unas {r:.0f} veces al año"
    if r >= 0.75:
        return "más o menos una vez al año"
    return f"más o menos una vez cada {1 / r:.0f} años"


def _cur_tal_dia(s, hoy, rnd):
    datos = [(a, s.get(date(a, hoy.month, hoy.day))) for a in range(s.inicio.year, hoy.year)
             if _existe(a, hoy.month, hoy.day)]
    datos = [(a, v) for a, v in datos if v is not None]
    if len(datos) < 5:
        return None
    llovio = [(a, v) for a, v in datos if v > 0]
    fecha_txt = f"{hoy.day} de {mes_cap(hoy.month)}"
    if not llovio:
        return (f"tal_dia-{hoy:%m-%d}",
                f"📅 Un {fecha_txt} como hoy <b>no ha llovido nunca</b> en los {len(datos)} años "
                f"que tenemos apuntados desde {s.inicio.year}.")
    a, v = max(llovio, key=lambda x: x[1])
    return (f"tal_dia-{hoy:%m-%d}",
            f"📅 Un día como hoy, el {fecha_txt} de {a}, cayeron <b>{_lit(v)}</b>. Es el "
            f"{fecha_txt} más lluvioso desde {s.inicio.year}. Este día ha llovido en "
            f"{len(llovio)} de los últimos {len(datos)} años.")


def _cur_semana(s, hoy, rnd):
    cand = []
    for a in range(s.inicio.year, hoy.year):
        if not _existe(a, hoy.month, hoy.day):
            continue
        base = date(a, hoy.month, hoy.day)
        for k in range(1, 8):
            v = s.get(base + timedelta(days=k))
            if v:
                cand.append((v, base + timedelta(days=k)))
    if not cand:
        return None
    v, d = max(cand)
    return (f"semana-{hoy:%m-%d}",
            f"🔮 ¿Qué ha pasado otros años en la semana que viene? El día que más llovió en "
            f"estas fechas fue el <b>{fecha_larga(d)}</b>, con <b>{_lit(v)}</b>.")


def _cur_racha_actual(s, hoy, rnd):
    n = s.racha_seca_actual()
    if n < 10:
        return None
    # Rachas ya terminadas (la actual sigue abierta)
    secas = [r for r in s.rachas(seca=True) if r[2] != s.fin]
    larga, d1, d2 = max(secas)
    iguales = sum(1 for r in secas if r[0] >= n)
    anios = (s.fin - s.inicio).days / 365.25
    txt = f"☀️ Ya llevamos <b>{n} días seguidos sin llover</b>. "
    if iguales == 0:
        txt += f"¡Es la temporada sin lluvia más larga desde {s.inicio.year}!"
        return (f"racha_actual-{n // 10}", txt)
    normal = "No es nada raro por aquí: d" if iguales >= anios else "D"
    txt += (f"{normal}esde {s.inicio.year} ha pasado {_veces(iguales)} que estuviéramos tanto "
            f"tiempo sin lluvia ({_cada(iguales, anios)}). ")
    if n > larga:
        txt += "¡Ya es la más larga de todas!"
    else:
        txt += f"La más larga de todas duró <b>{larga} días</b>, {_rango(d1, d2)}."
        if larga >= 150:
            txt += " ¡Casi medio año sin llover!"
    return (f"racha_actual-{n // 10}", txt)


def _cur_rachas(s, hoy, rnd):
    if rnd.random() < 0.5:
        n, d1, d2 = max(s.rachas(seca=True))
        txt = (f"☀️ El récord de días seguidos sin llover desde {s.inicio.year} es de "
               f"<b>{n} días</b>: {_rango(d1, d2)}.")
        if n >= 150:
            txt += " ¡Casi medio año sin caer una gota!"
        return ("racha_seca", txt)
    n, d1, d2 = max(s.rachas(seca=False))
    return ("racha_lluvia", f"🌧 El récord de días seguidos lloviendo desde {s.inicio.year} es de "
                            f"<b>{n} días</b>: {_rango(d1, d2)}.")


def _cur_top_dia(s, hoy, rnd):
    top = sorted(s.conocidos, key=lambda x: -x[1])[:10]
    i = rnd.randrange(len(top))
    d, v = top[i]
    puesto = (f"Es el día que más ha llovido desde {s.inicio.year}" if i == 0 else
              f"Es el {i + 1}º día que más ha llovido desde {s.inicio.year}")
    hace = hoy.year - d.year
    return (f"top-{d}", f"🌊 El {DIAS_SEMANA[d.weekday()]} <b>{fecha_larga(d)}</b> cayeron "
                        f"<b>{_lit(v)}</b> en un solo día. {puesto}"
                        + (f". ¡Ya han pasado {hace} años!" if hace > 1 else "."))


def _cur_anios(s, hoy, rnd):
    anios = {a: p for a, p in s.anios().items() if p["completo"]}
    if len(anios) < 3:
        return None
    a1, p1 = max(anios.items(), key=lambda x: x[1]["total"])
    a2, p2 = min(anios.items(), key=lambda x: x[1]["total"])
    txt = (f"📅 El año más lluvioso desde {s.inicio.year} fue <b>{a1}</b>, con "
           f"<b>{_lit(p1['total'])}</b>. El más seco fue {a2}, con solo {_lit(p2['total'])}.")
    if p2["total"]:
        txt += f" ¡En {a1} llovió {_n(p1['total'] / p2['total'])} veces más!"
    return ("anios", txt)


def _cur_mes_historia(s, hoy, rnd):
    m = hoy.month
    meses = s.meses_completos(m)
    if len(meses) < 5:
        return None
    (a1, _), p1 = max(meses.items(), key=lambda x: x[1]["total"])
    (a2, _), p2 = min(meses.items(), key=lambda x: x[1]["total"])
    media, n = s.media_mes(m)
    seco = (f"el de {a2}, en el que no cayó ni una gota" if p2["total"] == 0
            else f"el de {a2}, con {_lit(p2['total'])}")
    return (f"mes-{m}", f"🗓 En un mes de {mes_cap(m)} normal caen unos <b>{_lit(media)}</b>. "
                        f"El {mes_cap(m)} más lluvioso fue el de {a1}, con {_lit(p1['total'])}, "
                        f"y el más seco {seco}.")


def _cur_total(s, hoy, rnd):
    total = sum(v for _, v in s.conocidos)
    tejado = total * 100  # litros en 100 m²
    return ("total", f"💧 Desde {s.inicio.year} han caído en total <b>{_miles(total)} litros por m²</b>. "
                     f"Si toda esa agua se quedara en el suelo sin filtrarse ni evaporarse, "
                     f"llegaría a <b>{_n(total / 1000)} metros</b> de altura. En el tejado de una casa "
                     f"de 100 m² serían {_miles(tejado)} litros: ¡unas {_miles(tejado / 150)} "
                     f"bañeras llenas!")


def _miles(n):
    return f"{n:,.0f}".replace(",", ".")


def _cur_hace_anios(s, hoy, rnd):
    opciones = []
    for n in (5, 10, 15, 20, 25, 30):
        a = hoy.year - n
        p = s.meses().get((a, hoy.month))
        if p and p["completo"]:
            opciones.append((n, a, p))
    if not opciones:
        return None
    n, a, p = rnd.choice(opciones)
    mes = mes_cap(hoy.month)
    if p["total"] == 0:
        return (f"hace-{n}-{hoy.month}",
                f"⏳ Hace {n} años, en {mes} de {a}, <b>no llovió ni un solo día</b>.")
    media, _ = s.media_mes(hoy.month)
    comp = ""
    if media:
        comp = (", más de lo normal" if p["total"] > media * 1.2 else
                ", menos de lo normal" if p["total"] < media * 0.8 else ", lo normal para este mes")
    dias = "1 día de lluvia" if p["lluviosos"] == 1 else f"{p['lluviosos']} días de lluvia"
    txt = (f"⏳ Hace {n} años, en {mes} de {a}, cayeron <b>{_lit(p['total'])}</b> "
           f"en {dias}{comp}.")
    if p["max"] and p["lluviosos"] > 1:
        d = p["max"][1]
        txt += f" El día que más llovió fue el {d.day} de {mes}, con {_lit(p['max'][0])}."
    return (f"hace-{n}-{hoy.month}", txt)


def _cur_decadas(s, hoy, rnd):
    grupos = {}
    for a, p in s.anios().items():
        if p["completo"]:
            grupos.setdefault(a // 10 * 10, []).append(p["total"])
    grupos = {k: v for k, v in grupos.items() if len(v) >= 2}
    if len(grupos) < 2:
        return None

    def nombre(k):
        return f"los años {str(k)[-2:]}" if k < 2000 else f"los años {k}"

    partes = [f"en {nombre(k)}, <b>{_miles(sum(v) / len(v))} litros por m²</b>" for k, v in sorted(grupos.items())]
    return ("decadas", "📆 ¿Llueve ahora menos que antes? Esto es lo que ha llovido de media "
                       "cada año: " + "; ".join(partes) + ".")


def _cur_fuertes(s, hoy, rnd):
    fuertes = [(d, v) for d, v in s.conocidos if v >= 50]
    if not fuertes:
        return None
    d, v = fuertes[-1]
    return ("fuertes", f"⛈ Desde {s.inicio.year} ha habido <b>{len(fuertes)} días en los que cayeron "
                       f"50 litros por m² o más</b>, auténticos diluvios. El último fue el "
                       f"{fecha_larga(d)}, con {_lit(v)}.")


def _cur_hidro(s, hoy, rnd):
    fin = s.fin
    total = s.periodo(inicio_hidro(fin), fin)["total"]
    lineas = comparar_hidro(s, total, fin, publico=True)
    if not lineas:
        return None
    return (f"hidro-{fin.isocalendar()[1]}", lineas[0])


def _cur_climatologia(s, hoy, rnd):
    medias = [(m, s.media_mes(m)[0]) for m in range(1, 13)]
    medias = [(m, v) for m, v in medias if v is not None]
    if len(medias) < 12:
        return None
    m1, v1 = max(medias, key=lambda x: x[1])
    m2, v2 = min(medias, key=lambda x: x[1])
    seco = (f"El más seco es <b>{mes_cap(m2)}</b>, con solo {_lit(v2)}." if v2 >= 0.05
            else f"El más seco es <b>{mes_cap(m2)}</b>, en el que prácticamente no llueve nunca.")
    return ("climatologia", f"📊 El mes en el que más llueve, de media, es <b>{mes_cap(m1)}</b>, "
                            f"con unos {_lit(v1)}. {seco}")


def _cur_meses_secos(s, hoy, rnd):
    """Meses del año en los que nunca ha caído ni una gota."""
    nunca = []
    for m in range(1, 13):
        completos = s.meses_completos(m)
        if len(completos) >= 10 and all(p["total"] == 0 for p in completos.values()):
            nunca.append((m, len(completos)))
    if not nunca:
        return None
    m, n = rnd.choice(nunca)
    return (f"nunca-{m}", f"🏜 En los {n} meses de {mes_cap(m)} que tenemos apuntados desde "
                          f"{s.inicio.year}, <b>no ha llovido ni un solo día</b>.")


def _cur_frecuencia(s, hoy, rnd):
    total = len(s.conocidos)
    lluvia = sum(1 for _, v in s.conocidos if v > 0)
    if not lluvia:
        return None
    anios = [p["lluviosos"] for p in s.anios().values() if p["completo"]]
    txt = f"🎲 Aquí llueve más o menos <b>1 de cada {total / lluvia:.0f} días</b>"
    if anios:
        txt += f": unos {sum(anios) / len(anios):.0f} días de lluvia al año"
    return ("frecuencia", txt + ".")


def _cur_dia_semana(s, hoy, rnd):
    tot = [0.0] * 7
    for d, v in s.conocidos:
        tot[d.weekday()] += v
    i = max(range(7), key=lambda k: tot[k])
    j = min(range(7), key=lambda k: tot[k])
    finde = (tot[5] + tot[6]) / 2
    entre = sum(tot[:5]) / 5
    r = finde / entre if entre else 1
    if r > 1.1:
        rem = f"Y sí: los sábados y domingos llueve un {(r - 1) * 100:.0f}% más que entre semana."
    elif r < 0.9:
        rem = f"Pues no: los sábados y domingos llueve un {(1 - r) * 100:.0f}% menos que entre semana."
    else:
        rem = "En realidad, llueve más o menos lo mismo en fin de semana que entre semana."
    return ("dia_semana", f"🗓 ¿Llueve más los fines de semana? Desde {s.inicio.year}, el día de la "
                          f"semana que más agua ha recogido es el <b>{DIAS_SEMANA[i]}</b> y el que "
                          f"menos, el {DIAS_SEMANA[j]}. {rem}")


def _cur_estaciones(s, hoy, rnd):
    nombres = {"otoño": (9, 10, 11), "invierno": (12, 1, 2), "primavera": (3, 4, 5), "verano": (6, 7, 8)}
    medias = {}
    for nombre, meses in nombres.items():
        vals = [s.media_mes(m)[0] for m in meses]
        if None in vals:
            return None
        medias[nombre] = sum(vals)
    total = sum(medias.values())
    orden = sorted(medias.items(), key=lambda x: -x[1])
    partes = [f"el {v / total * 100:.0f}% en {k}" for k, v in orden]
    texto = ", ".join(partes[:-1]) + " y " + partes[-1]
    return ("estaciones", f"🍂 ¿En qué época del año llueve más? De toda la lluvia que cae en un año, "
                          f"{texto.replace('% en', '% cae en', 1)}.")


def _cur_nota(s, hoy, rnd):
    # Solo las notas escritas a mano (no la marca automática "Estación")
    notas = sorted(d for d, t in s.notas.items() if t and t.strip().lower() not in NOTAS_AUTOMATICAS)
    if not notas:
        return None
    d = rnd.choice(notas)
    v = s.get(d)
    nota = s.notas[d].strip()
    nota = nota[0].upper() + nota[1:]
    lluvia = f"cayeron {_lit(v)}" if v else "no llovió"
    return (f"nota-{d}", f"📝 El {fecha_larga(d)} {lluvia} y quedó apuntado: <i>«{nota}»</i>.")


# ---------------------------------------------------------------------------
# Más curiosidades de lluvia
# ---------------------------------------------------------------------------
FECHAS_SENALADAS = [
    (1, 1, "Año Nuevo"), (6, 1, "Reyes"), (14, 2, "San Valentín"), (19, 3, "San José"),
    (1, 5, "el 1 de Mayo"), (24, 6, "San Juan"), (15, 8, "el 15 de Agosto"),
    (12, 10, "el 12 de Octubre"), (1, 11, "Todos los Santos"),
    (6, 12, "el día de la Constitución"), (25, 12, "Navidad"), (31, 12, "Nochevieja"),
]


def _cur_fecha_senalada(s, hoy, rnd):
    """Una fiesta de las próximas dos semanas: ¿suele llover ese día?"""
    for k in range(0, 15):
        f = hoy + timedelta(days=k)
        for dia, mes, nombre in FECHAS_SENALADAS:
            if (f.day, f.month) != (dia, mes):
                continue
            datos = [(a, s.get(date(a, mes, dia))) for a in range(s.inicio.year, hoy.year + 1)
                     if date(a, mes, dia) < hoy]
            datos = [(a, v) for a, v in datos if v is not None]
            if len(datos) < 5:
                return None
            llovio = [(a, v) for a, v in datos if v > 0]
            txt = f"🎉 ¿Lloverá en {nombre}? Desde {s.inicio.year} ha llovido en "
            if not llovio:
                txt = (f"🎉 ¿Lloverá en {nombre}? Pues no suele: en los {len(datos)} años que "
                       f"tenemos apuntados desde {s.inicio.year}, <b>no ha llovido ni una vez</b>.")
            else:
                a, v = max(llovio, key=lambda x: x[1])
                txt += (f"<b>{len(llovio)} de {len(datos)} años</b>. El más pasado por agua fue "
                        f"{a}, con {_lit(v)}.")
            return (f"fiesta-{mes}-{dia}-{hoy.year}", txt)
    return None


def _cur_concentracion(s, hoy, rnd):
    """La mitad de la lluvia de un año cae en muy pocos días."""
    por_anio = {}
    for d, v in s.conocidos:
        if v > 0:
            por_anio.setdefault(d.year, []).append(v)
    cuantos = []
    for a, p in s.anios().items():
        if not p["completo"] or not p["total"]:
            continue
        acum, n = 0, 0
        for v in sorted(por_anio.get(a, []), reverse=True):
            acum += v
            n += 1
            if acum >= p["total"] / 2:
                break
        cuantos.append((n, p["lluviosos"]))
    if len(cuantos) < 5:
        return None
    n = sum(x for x, _ in cuantos) / len(cuantos)
    total = sum(y for _, y in cuantos) / len(cuantos)
    return ("concentracion", f"💦 La lluvia no se reparte nada bien: <b>la mitad de toda el agua de "
                             f"un año cae en solo {n:.0f} días</b>, de los unos {total:.0f} días en "
                             f"los que llueve. El resto son lluvias más flojas.")


def _cur_flojos(s, hoy, rnd):
    dias = [v for _, v in s.conocidos if v > 0]
    if len(dias) < 100:
        return None
    flojos = sum(1 for v in dias if v < 5) / len(dias) * 10
    fuertes = sum(1 for v in dias if v >= 20) / len(dias) * 100
    return ("flojos", f"🌦 De cada 10 días de lluvia, unos <b>{flojos:.0f} dejan menos de 5 litros "
                      f"por m²</b>, poco más que mojar el suelo. Solo {fuertes:.0f} de cada 100 pasan "
                      f"de 20 litros.")


def _cur_primera_otono(s, hoy, rnd):
    """Fecha de la primera lluvia de verdad (≥10 L/m²) tras el verano."""
    fechas = []
    for a, p in s.hidros().items():
        if not p["completo"]:
            continue
        ini = date(a, 9, 1)
        for k in range(0, 200):
            d = ini + timedelta(days=k)
            if (s.get(d) or 0) >= 10:
                fechas.append(d)
                break
    if len(fechas) < 5:
        return None
    dias = sorted((d - date(d.year if d.month >= 9 else d.year - 1, 9, 1)).days for d in fechas)
    mediana = dias[len(dias) // 2]
    tipica = date(2001, 9, 1) + timedelta(days=mediana)
    temprana = min(fechas, key=lambda d: (d - date(d.year if d.month >= 9 else d.year - 1, 9, 1)).days)
    tardia = max(fechas, key=lambda d: (d - date(d.year if d.month >= 9 else d.year - 1, 9, 1)).days)
    return ("primera_otono", f"🍁 Después del verano, la primera lluvia de verdad (10 litros o más "
                             f"en un día) suele llegar hacia el <b>{tipica.day} de "
                             f"{mes_cap(tipica.month)}</b>. La más madrugadora llegó el "
                             f"{fecha_larga(temprana)} y la que más se hizo esperar, el "
                             f"{fecha_larga(tardia)}.")


def _cur_mes_record(s, hoy, rnd):
    meses = s.meses_completos()
    if not meses:
        return None
    (a, m), p = max(meses.items(), key=lambda x: x[1]["total"])
    media, _ = s.media_mes(m)
    txt = (f"🌧 El mes más lluvioso desde {s.inicio.year} fue <b>{mes_cap(m)} de {a}</b>, con "
           f"<b>{_lit(p['total'])}</b> en {p['lluviosos']} días de lluvia.")
    if media:
        txt += f" Un {mes_cap(m)} normal deja unos {_lit(media)}."
    return ("mes_record", txt)


def _cur_hidro_records(s, hoy, rnd):
    h = {a: p for a, p in s.hidros().items() if p["completo"]}
    if len(h) < 5:
        return None
    a1, p1 = max(h.items(), key=lambda x: x[1]["total"])
    a2, p2 = min(h.items(), key=lambda x: x[1]["total"])
    return ("hidro_records", f"🪣 Contando de Septiembre a Agosto (lo que se llama año hidrológico), "
                             f"el más lluvioso fue el de <b>{a1}-{a1 + 1}</b>, con "
                             f"{_lit(p1['total'])}, y el más seco el de <b>{a2}-{a2 + 1}</b>, con "
                             f"solo {_lit(p2['total'])}.")


def _cur_dias_lluvia_anio(s, hoy, rnd):
    anios = {a: p for a, p in s.anios().items() if p["completo"]}
    if len(anios) < 5:
        return None
    a1, p1 = max(anios.items(), key=lambda x: x[1]["lluviosos"])
    a2, p2 = min(anios.items(), key=lambda x: x[1]["lluviosos"])
    return ("dias_lluvia_anio", f"☂️ El año en que más días llovió fue <b>{a1}</b>: "
                                f"{p1['lluviosos']} días de lluvia. El que menos, {a2}, con solo "
                                f"{p2['lluviosos']}.")


def _cur_proximo_mes(s, hoy, rnd):
    m = hoy.month % 12 + 1
    meses = s.meses_completos(m)
    if len(meses) < 5:
        return None
    media, _ = s.media_mes(m)
    dias = sum(p["lluviosos"] for p in meses.values()) / len(meses)
    secos = sum(1 for p in meses.values() if p["total"] == 0)
    txt = (f"🔭 ¿Qué suele traer {mes_cap(m)}? De media, <b>{_lit(media)}</b> repartidos en unos "
           f"{dias:.0f} días de lluvia.")
    if secos:
        txt += (f" Ojo: en {secos} de los {len(meses)} años no cayó ni una gota en todo el mes."
                if secos > 1 else f" Solo una vez en {len(meses)} años no llovió nada en todo el mes.")
    return (f"proximo_mes-{m}", txt)


def _cur_probabilidad_hoy(s, hoy, rnd):
    """Probabilidad de lluvia en estas fechas (±3 días) según la serie."""
    tot = llueve = 0
    for a in range(s.inicio.year, hoy.year):
        if not _existe(a, hoy.month, hoy.day):
            continue
        base = date(a, hoy.month, hoy.day)
        for k in range(-3, 4):
            v = s.get(base + timedelta(days=k))
            if v is not None:
                tot += 1
                llueve += v > 0
    if tot < 50:
        return None
    if not llueve:
        return None
    return (f"probabilidad-{hoy:%m-%d}",
            f"🎯 Según lo que ha llovido desde {s.inicio.year}, en estas fechas llueve más o menos "
            f"<b>1 de cada {tot / llueve:.0f} días</b>.")


def _cur_anio_pasado(s, hoy, rnd):
    fin = s.fin
    if fin.month == 2 and fin.day == 29:
        return None
    este = s.periodo(date(fin.year, 1, 1), fin)
    ant_fin = date(fin.year - 1, fin.month, fin.day)
    antes = s.periodo(date(fin.year - 1, 1, 1), ant_fin)
    if not antes["total"] or fin.month < 2:
        return None
    dif = este["total"] - antes["total"]
    comp = ("más o menos lo mismo" if abs(dif) < max(10, antes["total"] * 0.1) else
            f"{_lit(abs(dif))} {'más' if dif > 0 else 'menos'}")
    return (f"anio_pasado-{fin.isocalendar()[1]}",
            f"⚖️ En lo que va de {fin.year} han caído <b>{_lit(este['total'])}</b>. El año pasado, "
            f"a estas alturas, llevábamos {_lit(antes['total'])}: {comp}.")


def _cur_record_mes_dia(s, hoy, rnd):
    m = rnd.randint(1, 12)
    dias = [(d, v) for d, v in s.conocidos if d.month == m and v > 0]
    if not dias:
        return None
    d, v = max(dias, key=lambda x: x[1])
    return (f"record_mes_dia-{m}", f"📌 El día que más ha llovido en un mes de {mes_cap(m)} desde "
                                   f"{s.inicio.year} fue el <b>{fecha_larga(d)}</b>, con "
                                   f"<b>{_lit(v)}</b>.")


def _cur_cambio_anios(s, hoy, rnd):
    anios = {a: p["total"] for a, p in s.anios().items() if p["completo"]}
    pares = [(anios[a + 1] - anios[a], a) for a in anios if a + 1 in anios]
    if not pares:
        return None
    dif, a = max(pares, key=lambda x: abs(x[0]))
    sube = dif > 0
    return ("cambio_anios", f"🎢 El mayor cambio de un año para otro: en {a} cayeron "
                            f"{_lit(anios[a])} y en {a + 1}, <b>{_lit(anios[a + 1])}</b>. "
                            f"¡{_lit(abs(dif))} {'más' if sube else 'menos'} de un año a otro!")


def _cur_ultima_fuerte(s, hoy, rnd):
    fuertes = [(d, v) for d, v in s.conocidos if v >= 20]
    if not fuertes:
        return None
    d, v = fuertes[-1]
    dias = (s.fin - d).days
    if dias < 7:
        return None
    media = len(fuertes) / max(1, (s.fin - s.inicio).days / 365.25)
    return (f"ultima_fuerte-{d}", f"⏱ La última vez que cayeron 20 litros por m² o más en un día "
                                  f"fue el {fecha_larga(d)} ({_lit(v)}), hace {dias} días. "
                                  f"Pasa unas {media:.0f} veces al año.")


# ---------------------------------------------------------------------------
# Curiosidades de la estación (temperatura, viento, sol...). Solo hay datos
# desde que se instaló, así que se habla de "desde que tenemos la estación".
# ---------------------------------------------------------------------------
# Con pocos meses de estación, "el día más caluroso" no es un récord de
# verdad y daría una idea equivocada. Estas curiosidades se activan solas
# cuando la estación lleve 2 años de datos.
MIN_DIAS_ESTACION = 730


def _est(s, clave, minimo=10):
    """[(fecha, valor)] de la estación para 'clave'; None si hay pocos días
    o si la estación aún no tiene MIN_DIAS_ESTACION días de datos."""
    if not s.detalle or (max(s.detalle) - min(s.detalle)).days + 1 < MIN_DIAS_ESTACION:
        return None
    datos = [(d, x.get(clave)) for d, x in sorted(s.detalle.items())
             if isinstance(x.get(clave), (int, float))]
    return datos if len(datos) >= minimo else None


def _desde_est(s):
    d = min(s.detalle)
    return f"desde que tenemos la estación ({mes_cap(d.month)} de {d.year})"


def _t(v):
    return f"{_n(v)} °C"


def _cur_est_calor(s, hoy, rnd):
    datos = _est(s, "temp_max")
    if not datos:
        return None
    d, v = max(datos, key=lambda x: x[1])
    n40 = sum(1 for _, x in datos if x >= 40)
    txt = f"🔥 El día más caluroso {_desde_est(s)} fue el <b>{fecha_larga(d)}</b>: <b>{_t(v)}</b>."
    if n40 > 1:
        txt += f" Y no fue el único: hemos pasado de 40 °C en {n40} días."
    return (f"est_calor-{v}-{n40}", txt)


def _cur_est_frio(s, hoy, rnd):
    datos = _est(s, "temp_min")
    if not datos:
        return None
    d, v = min(datos, key=lambda x: x[1])
    return (f"est_frio-{v}", f"🥶 La noche más fría {_desde_est(s)} fue la del "
                             f"<b>{fecha_larga(d)}</b>, cuando el termómetro bajó a <b>{_t(v)}</b>.")


def _cur_est_tropicales(s, hoy, rnd):
    datos = _est(s, "temp_min")
    if not datos:
        return None
    n = sum(1 for _, x in datos if x >= 20)
    if n < 3:
        return None
    ult = max(d for d, x in datos if x >= 20)
    return (f"est_tropicales-{n}", f"🌙 Cuando de noche no se baja de 20 °C se llama "
                                   f"<b>noche tropical</b>. {_desde_est(s)[0].upper() + _desde_est(s)[1:]} hemos tenido "
                                   f"<b>{n}</b>; la última, el {fecha_larga(ult)}.")


def _cur_est_oscilacion(s, hoy, rnd):
    maxs = dict(_est(s, "temp_max") or [])
    mins = dict(_est(s, "temp_min") or [])
    difs = [(maxs[d] - mins[d], d) for d in maxs if d in mins]
    if len(difs) < 10:
        return None
    dif, d = max(difs)
    return (f"est_oscilacion-{d}", f"🌡 El mayor cambio de temperatura en un solo día "
                                   f"{_desde_est(s)} fue el {fecha_larga(d)}: de {_t(mins[d])} a "
                                   f"{_t(maxs[d])}. <b>¡{_n(dif)} grados de diferencia!</b>")


def _cur_est_viento(s, hoy, rnd):
    datos = _est(s, "racha")
    if not datos:
        return None
    d, v = max(datos, key=lambda x: x[1])
    n50 = sum(1 for _, x in datos if x >= 50)
    txt = (f"💨 La racha de viento más fuerte {_desde_est(s)} fue de <b>{_n(v)} km/h</b>, el "
           f"{fecha_larga(d)}.")
    if n50 > 1:
        txt += f" Rachas de más de 50 km/h ha habido en {n50} días."
    return (f"est_viento-{v}", txt)


def _cur_est_uv(s, hoy, rnd):
    datos = _est(s, "uv")
    if not datos:
        return None
    d, v = max(datos, key=lambda x: x[1])
    return (f"est_uv-{v}", f"😎 El índice UV más alto {_desde_est(s)} fue de <b>{_n(v)}</b>, el "
                           f"{fecha_larga(d)}. A partir de 11 se considera <b>extremo</b>: en "
                           f"pocos minutos al sol la piel se quema.")


def _cur_est_intensidad(s, hoy, rnd):
    datos = [(d, v) for d, v in (_est(s, "intensidad", minimo=1) or []) if v > 0]
    if not datos:
        return None
    d, v = max(datos, key=lambda x: x[1])
    return (f"est_intensidad-{v}", f"⛈ El chaparrón más fuerte {_desde_est(s)} fue el "
                                   f"{fecha_larga(d)}: llegó a caer a un ritmo de <b>{_n(v)} litros "
                                   f"por m² en una hora</b>.")


def _cur_est_humedad(s, hoy, rnd):
    datos = _est(s, "hum_min")
    if not datos:
        return None
    d, v = min(datos, key=lambda x: x[1])
    return (f"est_humedad-{v}", f"🏜 El aire más seco {_desde_est(s)} se midió el "
                                f"{fecha_larga(d)}: solo un <b>{_n(v)}% de humedad</b>. Para "
                                f"comparar, en un día de niebla está cerca del 100%.")


def _cur_est_presion(s, hoy, rnd):
    bajas = _est(s, "presion_min")
    altas = _est(s, "presion_max")
    if not bajas or not altas:
        return None
    d1, v1 = min(bajas, key=lambda x: x[1])
    d2, v2 = max(altas, key=lambda x: x[1])
    return (f"est_presion-{v1}-{v2}", f"🧭 Cuando la presión baja, suele venir mal tiempo. La más "
                                      f"baja {_desde_est(s)} fue de <b>{_n(v1)} hPa</b>, el "
                                      f"{fecha_larga(d1)}, y la más alta de {_n(v2)} hPa, el "
                                      f"{fecha_larga(d2)}.")


CURIOSIDADES = [
    _cur_tal_dia, _cur_semana, _cur_racha_actual, _cur_rachas, _cur_top_dia, _cur_anios,
    _cur_mes_historia, _cur_total, _cur_hace_anios, _cur_decadas, _cur_fuertes, _cur_hidro,
    _cur_climatologia, _cur_frecuencia, _cur_dia_semana, _cur_estaciones, _cur_nota,
    _cur_meses_secos,
    # Nuevas (diciembre 2026)
    _cur_fecha_senalada, _cur_concentracion, _cur_flojos, _cur_primera_otono, _cur_mes_record,
    _cur_hidro_records, _cur_dias_lluvia_anio, _cur_proximo_mes, _cur_probabilidad_hoy,
    _cur_anio_pasado, _cur_record_mes_dia, _cur_cambio_anios, _cur_ultima_fuerte,
    # De la estación
    _cur_est_calor, _cur_est_frio, _cur_est_tropicales, _cur_est_oscilacion, _cur_est_viento,
    _cur_est_uv, _cur_est_intensidad, _cur_est_humedad, _cur_est_presion,
]


def tipo_curiosidad(clave):
    """'top-2009-12-21' -> 'top': el tipo de curiosidad, sin los datos."""
    return clave.split("-")[0]


def curiosidad_aleatoria(serie, hoy=None, excluir=(), rnd=random, tipos_recientes=()):
    """Devuelve (clave, texto) de una curiosidad que no esté en 'excluir'
    (claves ya enviadas) y, si se puede, de un tipo que no esté en
    'tipos_recientes' (para no repetir el mismo tipo de dato aunque cambien
    las cifras)."""
    hoy = hoy or date.today()
    if not serie.conocidos:
        return None
    funciones = CURIOSIDADES[:]
    rnd.shuffle(funciones)
    segunda = reserva = None
    for fn in funciones:
        try:
            res = fn(serie, hoy, rnd)
        except Exception:
            continue
        if not res:
            continue
        if res[0] not in excluir:
            if tipo_curiosidad(res[0]) not in tipos_recientes:
                return res
            segunda = segunda or res
        reserva = reserva or res
    return segunda or reserva
