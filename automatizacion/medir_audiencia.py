#!/usr/bin/env python3
"""Trae por la API lo que Instagram cuenta de @strife.app y guarda lo que caduca.

  Cuenta          seguidores, altas y bajas, a cuántas personas se llega (y cuántas no la siguen) y con qué formato
  Quién la sigue  edad, sexo, país y ciudad
  Horas           a qué hora se conectan, cada día de la semana, en hora de Madrid
  Publicaciones   personas, vistas, me gusta, compartidos... y en los vídeos cuánto se ven de media y cuántos se
                  van antes de 3 segundos
  Historias       personas, vistas y si pasan, vuelven atrás o se salen. Instagram solo lo da 24 horas

No lo da para nadie: cuánto tiempo se mira un carrusel o una historia, y qué imagen de un carrusel se mira más.

Uso:
  IG_ACCESS_TOKEN=... python3 medir_audiencia.py              mide ahora y lo enseña
  ... python3 medir_audiencia.py --guardar medidas.cif        lo suma al histórico, si toca (--ya: aunque no toque)
  python3 medir_audiencia.py --leer [medidas.cif]             enseña lo guardado (sin fichero, lo de la rama «medidas»)

El repositorio y sus logs son públicos: con --guardar no se imprime ninguna cifra y el histórico va cifrado con
MEDIDAS_CLAVE. En el PC de Jaime la clave está en ~/.config/roll_lab/instagram-medidas.clave.
"""
import argparse, gzip, json, os, struct, subprocess, urllib.error, urllib.parse, urllib.request
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from publicar import AQUI, DIAS_ES, MADRID, ahora, cargar_registro, leer_posts

HOST = os.environ.get("GRAPH_HOST", "graph.instagram.com")
VERSION = os.environ.get("GRAPH_VERSION", "v25.0")
CLAVE = Path.home() / ".config" / "roll_lab" / "instagram-medidas.clave"
GASTO_MAXIMO = 50  # % del límite de consultas por hora: el resto es para publicar
RECIENTES = 100  # publicaciones que se vuelven a medir cada vez; las de antes ya no cambian
CADUCAN = timedelta(hours=24)  # lo que duran las historias, y sus datos
ANTES = timedelta(minutes=90)  # con cuánto margen se miden antes de que caduquen

TOTALES = {"reach": "personas", "views": "vistas", "profile_views": "visitas_al_perfil", "website_clicks": "toques_en_el_enlace",
           "accounts_engaged": "cuentas_que_interactuan", "total_interactions": "interacciones", "likes": "me_gusta",
           "comments": "comentarios", "saves": "guardados", "shares": "compartidos", "replies": "respuestas"}
DE_PUBLICACION = {"reach": "personas", "views": "vistas", "likes": "me_gusta", "comments": "comentarios", "saved": "guardados",
                  "shares": "compartidos", "total_interactions": "interacciones", "follows": "seguidores_nuevos",
                  "profile_visits": "visitas_al_perfil", "profile_activity": "toques_en_el_perfil",
                  "ig_reels_avg_watch_time": "segundos_de_media", "ig_reels_video_view_total_time": "segundos_en_total",
                  "reels_skip_rate": "se_van_en_3_s"}
DE_HISTORIA = {"reach": "personas", "views": "vistas", "replies": "respuestas", "shares": "compartidos", "follows": "seguidores_nuevos",
               "profile_visits": "visitas_al_perfil", "total_interactions": "interacciones"}
PASOS = {"tap_forward": "adelante", "tap_back": "atrás", "swipe_forward": "a otra cuenta", "tap_exit": "salen"}
FORMATOS = {"REEL": "vídeo", "CAROUSEL_CONTAINER": "carrusel", "POST": "imagen", "STORY": "historia", "AD": "anuncio"}
TIPOS = {"VIDEO": "vídeo", "CAROUSEL_ALBUM": "carrusel", "IMAGE": "imagen"}
SEXOS = {"M": "hombres", "F": "mujeres", "U": "sin decir"}


class Fallo(Exception):
    """Instagram no da ese dato."""


class Basta(Exception):
    """Hay que dejar de preguntar: el límite de consultas es el mismo que usa publicar.py."""


class Instagram:
    def __init__(self, token):
        self.token, self.gasto, self.consultas = token, 0, 0

    def __call__(self, ruta, **datos):
        if self.gasto >= GASTO_MAXIMO:
            raise Basta(f"gastado el {self.gasto} % del límite de consultas de esta hora")
        self.consultas += 1
        url = f"https://{HOST}/{VERSION}/{ruta}?" + urllib.parse.urlencode({**datos, "access_token": self.token})
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                uso, respuesta = r.headers.get("x-app-usage"), json.load(r)
        except urllib.error.HTTPError as e:
            error = json.loads(e.read().decode("utf-8", "replace") or "{}").get("error", {})
            mensaje = error.get("message", f"error {e.code}")
            raise (Basta if error.get("code") in (4, 17, 32, 613) else Fallo)(mensaje) from None
        self.gasto = max(json.loads(uso).values(), default=0) if uso else 0
        return respuesta


def momento(texto):
    return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%S%z")


def partes(dato):
    """El desglose de un dato: [(valores de cada clave, cantidad), ...]"""
    return [(p["dimension_values"], p["value"]) for b in dato.get("total_value", {}).get("breakdowns", []) for p in b.get("results", [])]


def valores(insights, nombres):
    salida = {}
    for d in (insights or {}).get("data", []):
        if d["name"] in nombres and d.get("values"):
            v = d["values"][0].get("value")
            salida[nombres[d["name"]]] = round(v / 1000, 1) if "watch_time" in d["name"] or "total_time" in d["name"] else v
    return salida


def duracion_mp4(b):
    """Segundos que dura el vídeo, según su cabecera; None si no lo dice."""
    i = b.find(b"mvhd") + 4
    if i < 4 or len(b) < i + 32:
        return None
    escala, dura = struct.unpack(">IQ", b[i + 20:i + 32]) if b[i] else struct.unpack(">II", b[i + 12:i + 20])
    return dura / escala if escala else None


def duracion(url):
    if not url:  # los vídeos con música de Instagram no traen dirección
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-99999"}), timeout=30) as r:
            return duracion_mp4(r.read(100000))
    except OSError:
        return None


# ------------------------------------------------------------------ medir

def en_28_dias(ig, m, hasta):
    r = ig("me/insights", metric=",".join(TOTALES), period="day", metric_type="total_value", since=hasta - 28 * 86400, until=hasta)
    m["cuenta"]["en_28_dias"] = {TOTALES[d["name"]]: d["total_value"]["value"] for d in r["data"] if d["name"] in TOTALES}


def por_formato(ig, m, hasta):
    r = ig("me/insights", metric="reach,views", breakdown="media_product_type,follow_type", period="day", metric_type="total_value",
           since=hasta - 28 * 86400, until=hasta)
    formatos = m["cuenta"]["formatos"] = {}
    for d in r["data"]:
        for (formato, quien), n in partes(d):
            f = formatos.setdefault(FORMATOS.get(formato, formato.lower()), {c: {"siguen": 0, "no siguen": 0} for c in ("personas", "vistas")})
            f[TOTALES[d["name"]]]["siguen" if quien == "FOLLOWER" else "no siguen"] += n


def altas_y_bajas(ig, m, hasta):
    r = ig("me/insights", metric="follows_and_unfollows", breakdown="follow_type", period="day", metric_type="total_value",
           since=hasta - 28 * 86400, until=hasta)
    cuantos = {quien: n for (quien,), n in partes(r["data"][0])}
    m["cuenta"].update(altas=cuantos.get("FOLLOWER", 0), bajas=cuantos.get("NON_FOLLOWER", 0))


def dia_a_dia(ig, m, hasta):
    for d in ig("me/insights", metric="reach,follower_count", period="day", since=hasta - 28 * 86400, until=hasta)["data"]:
        nombre = {"reach": "personas", "follower_count": "altas"}[d["name"]]
        for v in d["values"]:
            m["dias"].setdefault(v["end_time"][:10], {})[nombre] = v["value"]


def seguidores_por(que, nombre):
    def parte(ig, m, hasta):
        r = ig("me/insights", metric="follower_demographics", breakdown=que, period="lifetime", metric_type="total_value")
        cuantos = [(claves, n) for claves, n in partes(r["data"][0]) if n]
        if que != "age,gender":
            m["publico"][nombre] = {c[0]: n for c, n in sorted(cuantos, key=lambda x: -x[1])}
            return
        edad, sexo = Counter(), Counter()
        for (e, s), n in cuantos:
            edad[e] += n
            sexo[SEXOS.get(s, s)] += n
        m["publico"].update(edad=dict(sorted(edad.items())), sexo=dict(sexo.most_common()))
    return parte


def horas_de_conexion(ig, m, hasta):
    # Cada fila es un día del Pacífico, y end_time es cuando empieza (comprobado: los sábados y los festivos
    # se madruga menos). Instagram solo guarda 30 días.
    for d in ig("me/insights", metric="online_followers", period="lifetime", since=hasta - 30 * 86400, until=hasta)["data"]:
        for v in d["values"]:
            for h, n in v["value"].items():
                t = (momento(v["end_time"]) + timedelta(hours=int(h))).astimezone(MADRID)
                m["horas"].setdefault(f"{t:%Y-%m-%d}", {})[str(t.hour)] = n


def ficha(x):
    texto = (x.get("caption") or "").strip().split("\n")[0][:80]
    return {"tipo": TIPOS.get(x["media_type"], x["media_type"].lower()), "enlace": x.get("permalink", ""),
            "fecha": momento(x["timestamp"]).astimezone(MADRID).strftime("%Y-%m-%dT%H:%M"), **({"texto": texto} if texto else {})}


def publicaciones(ig, m, hasta, conocidas):
    cursor = {}
    while len(m["publicaciones"]) < RECIENTES:
        r = ig("me/media", limit=50, **cursor, fields="id,media_type,timestamp,permalink,caption,media_url,"
               f"insights.metric({','.join(DE_PUBLICACION)})")
        for x in r["data"]:
            p = m["publicaciones"][x["id"]] = {**ficha(x), "datos": valores(x.get("insights"), DE_PUBLICACION)}
            if p["tipo"] == "vídeo":
                dura = conocidas.get(x["id"], {}).get("duracion") or duracion(x.get("media_url"))
                p.update({"duracion": round(dura, 1)} if dura else {})
        if not r.get("paging", {}).get("next"):
            return
        cursor = {"after": r["paging"]["cursors"]["after"]}


def historias(ig, m, hasta):
    r = ig("me/stories", fields=f"id,media_type,timestamp,permalink,insights.metric({','.join(DE_HISTORIA)}).as(datos),"
           "insights.metric(navigation).breakdown(story_navigation_action_type).as(pasos)")
    for x in r["data"]:
        pasos = {c[0]: n for d in x.get("pasos", {}).get("data", []) for c, n in partes(d)}
        m["historias"][x["id"]] = {**ficha(x), "datos": valores(x.get("datos"), DE_HISTORIA), "pasos": {v: pasos.get(k, 0) for k, v in PASOS.items()}}


def medir(historico=None):
    """Pregunta a Instagram todo lo que da hoy. Si un dato falla, los demás llegan igual y queda dicho en «fallos»."""
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        raise SystemExit("exporta IG_ACCESS_TOKEN")
    ig, t = Instagram(token), ahora()
    hasta = int(t.timestamp())
    m = {"medido": t.isoformat(timespec="seconds"), "cuenta": {}, "dias": {}, "publico": {}, "horas": {}, "publicaciones": {}, "historias": {}, "fallos": []}
    try:
        yo = ig("me", fields="username,followers_count,follows_count,media_count")
    except (Fallo, Basta) as e:
        raise SystemExit(f"Instagram no deja leer la cuenta: {e}")
    m["cuenta"] = {"usuario": yo["username"], "seguidores": yo["followers_count"], "siguiendo": yo["follows_count"], "publicaciones": yo["media_count"]}
    conocidas = (historico or {}).get("publicaciones", {})
    # Primero lo que caduca.
    for nombre, parte in (("historias", historias), ("publicaciones", lambda *a: publicaciones(*a, conocidas)), ("28 días", en_28_dias),
                          ("formatos", por_formato), ("altas y bajas", altas_y_bajas), ("horas", horas_de_conexion), ("día a día", dia_a_dia),
                          ("edad y sexo", seguidores_por("age,gender", None)), ("país", seguidores_por("country", "país")),
                          ("ciudad", seguidores_por("city", "ciudad"))):
        try:
            parte(ig, m, hasta)
        except Fallo as e:
            m["fallos"].append(f"{nombre}: {e}")
        except Basta as e:
            m["fallos"].append(f"{nombre} y lo siguiente: {e}")
            break
    m["consultas"] = ig.consultas
    return m


# ------------------------------------------------------------------ guardar

def sumar(historico, m, registro=None):
    """Añade una medición al histórico. Las historias caducadas se quedan con lo último que se supo de ellas."""
    h, hoy = historico, m["medido"][:10]
    h["medido"] = m["medido"]
    h.setdefault("cuenta", {})[hoy] = m["cuenta"]
    h.setdefault("dias", {}).update(m["dias"])
    h.setdefault("publico", {}).update(m["publico"])
    for dia, horas in m["horas"].items():
        h.setdefault("horas", {}).setdefault(dia, {}).update(horas)
    for i, p in m["publicaciones"].items():
        p = dict(p)
        datos, medidas = p.pop("datos"), h.setdefault("publicaciones", {}).setdefault(i, {}).setdefault("medidas", {})
        h["publicaciones"][i].update(p)
        if datos and datos != next(reversed(medidas.values()), None):
            medidas[hoy] = datos
    for i, s in m["historias"].items():
        h.setdefault("historias", {})[i] = {**s, "medido": m["medido"]}
    for nombre, fila in (registro or {}).items():
        if fila.get("post_id") in h.get("publicaciones", {}):
            h["publicaciones"][fila["post_id"]]["nombre"] = nombre
        for n, i in enumerate(fila.get("historias", []), 1):
            if i in h.get("historias", {}):
                h["historias"][i]["nombre"] = f"{nombre}, imagen {n}"
    return h


def toca(historico, registro, t):
    """Una vez al día y, además, justo antes de que caduquen las historias de la última publicación."""
    if not historico.get("medido"):
        return True
    ultima = datetime.fromisoformat(historico["medido"])
    if t - ultima >= timedelta(days=1):
        return True
    caducan = (datetime.fromisoformat(f["publicado_en"]) + CADUCAN for f in registro.values() if f.get("historias"))
    return any(c - ANTES <= t < c and ultima < c - ANTES for c in caducan)


def clave():
    c = os.environ.get("MEDIDAS_CLAVE") or (CLAVE.read_text().strip() if CLAVE.exists() else "")
    if not c:
        raise SystemExit(f"falta la clave de las medidas: MEDIDAS_CLAVE o {CLAVE}")
    return c


def openssl(datos, *modo):
    r = subprocess.run(["openssl", "enc", *modo, "-aes-256-cbc", "-pbkdf2", "-pass", "env:MEDIDAS_CLAVE"], input=datos,
                       capture_output=True, env={**os.environ, "MEDIDAS_CLAVE": clave()})
    if r.returncode:
        raise SystemExit("no se pueden abrir las medidas: la clave no es la suya")
    return r.stdout


def cifrar(h):
    return openssl(gzip.compress(json.dumps(h, ensure_ascii=False, separators=(",", ":")).encode()), "-salt")


def descifrar(datos):
    try:
        return json.loads(gzip.decompress(openssl(datos, "-d")))
    except (OSError, EOFError, ValueError):
        raise SystemExit("no se pueden abrir las medidas: la clave no es la suya")


def guardar(fichero, ya):
    h, registro = descifrar(fichero.read_bytes()) if fichero.exists() else {}, cargar_registro()
    if not ya and not toca(h, registro, ahora()):
        print("todavía no toca medir")
        return
    m = medir(h)
    fichero.write_bytes(cifrar(sumar(h, m, registro)))
    print(f"medido: {len(m['publicaciones'])} publicaciones y {len(m['historias'])} historias, con {m['consultas']} consultas")
    for f in m["fallos"]:
        print(f"::warning::sin medir, {f}")


# ------------------------------------------------------------------ leer

def mejores_horas(horas):
    """{día de la semana: [(hora, seguidores conectados de media), ...]} de más a menos, con las ocho últimas semanas."""
    suma = {}
    for dia in sorted(horas)[-56:]:
        for h, n in horas[dia].items():
            suma.setdefault(DIAS_ES[date.fromisoformat(dia).weekday()], {}).setdefault(int(h), []).append(n)
    return {d: sorted(((h, round(sum(v) / len(v))) for h, v in suma[d].items()), key=lambda x: -x[1]) for d in DIAS_ES if d in suma}


def horas_del_calendario(hoy):
    """A qué hora se publica cada día de la semana en los dos próximos meses."""
    cuando = {}
    for p in leer_posts(hoy, hoy + timedelta(days=60)):
        if p["fecha"] >= hoy.isoformat():
            cuando.setdefault(DIAS_ES[date.fromisoformat(p["fecha"]).weekday()], []).append(int(p["hora"][:2]))
    return {d: Counter(v).most_common(1)[0][0] for d, v in cuando.items()}


def es(n):
    return str(n).replace(".", ",")


def lista(d, cuantos=8):
    return " · ".join(f"{k} {n}" for k, n in list(d.items())[:cuantos])


def linea(cuando, p, datos):
    frases = [f"{datos.get('personas', 0)} personas", f"{datos.get('vistas', 0)} vistas"]
    for campo, uno, varios in (("me_gusta", "me gusta", "me gusta"), ("comentarios", "comentario", "comentarios"), ("guardados", "guardado", "guardados"),
                               ("compartidos", "compartido", "compartidos"), ("respuestas", "respuesta", "respuestas"),
                               ("seguidores_nuevos", "seguidor nuevo", "seguidores nuevos"), ("visitas_al_perfil", "visita al perfil", "visitas al perfil")):
        if datos.get(campo):
            frases.append(f"{datos[campo]} {uno if datos[campo] == 1 else varios}")
    if datos.get("segundos_de_media"):
        media, dura = datos["segundos_de_media"], p.get("duracion")
        frases.append(f"se ve {es(media)} s de {es(dura)} ({round(100 * media / dura)} %)" if dura else f"se ve {es(media)} s de media")
        frases.append(f"el {round(datos['se_van_en_3_s'])} % se va antes de 3 s")
    if p.get("pasos"):
        frases.append(", ".join(f"{n} {k}" for k, n in p["pasos"].items()))
    f = datetime.fromisoformat(cuando)
    return f"  {f:%d-%m %H:%M}  {p['tipo']:9} {p.get('nombre') or p.get('texto') or ''}\n               {' · '.join(frases)}"


def informe(h):
    """Todo lo guardado, para leerlo."""
    c, t = h["cuenta"][max(h["cuenta"])], datetime.fromisoformat(h["medido"])
    s, salida = c.get("en_28_dias"), [f"@{c['usuario']}, medido el {t:%d-%m-%Y} a las {t:%H:%M}", ""]
    salida.append(f"{c['seguidores']} seguidores" + (f": {c['altas']} altas y {c['bajas']} bajas en 28 días" if "altas" in c else ""))
    if s:
        salida.append(f"En 28 días: {s['personas']} personas, {s['vistas']} vistas, {s['visitas_al_perfil']} visitas al perfil y "
                      f"{s['toques_en_el_enlace']} toques en el enlace")
    for nombre, f in sorted(c.get("formatos", {}).items(), key=lambda x: -sum(x[1]["personas"].values())):
        salida.append(f"  {nombre:9} {sum(f['personas'].values())} personas ({f['personas']['no siguen']} no siguen la cuenta) y {sum(f['vistas'].values())} vistas")
    if h.get("publico"):
        salida += ["", "Quién la sigue"] + [f"  {k}: {lista(v)}" for k, v in h["publico"].items()]
    if h.get("horas"):
        salida += ["", "A qué hora están conectados (de media, hora de Madrid)"]
        calendario = horas_del_calendario(t.date())
        for dia, horas in mejores_horas(h["horas"]).items():
            aviso, publica = "", calendario.get(dia)
            if publica is not None and dict(horas).get(publica, 0) < 0.95 * horas[0][1]:
                aviso = f"   <- el calendario publica a las {publica}:00 ({dict(horas).get(publica, 0)})"
            salida.append(f"  {dia:9} " + " · ".join(f"{x}:00 ({n})" for x, n in horas[:3]) + aviso)
    if h.get("historias"):
        salida += ["", "Historias"] + [linea(x["fecha"], x, x["datos"]) for x in sorted(h["historias"].values(), key=lambda x: x["fecha"], reverse=True)]
    salida += ["", "Publicaciones"]
    for p in sorted(h.get("publicaciones", {}).values(), key=lambda p: p["fecha"], reverse=True):
        if p["medidas"]:
            salida.append(linea(p["fecha"], p, p["medidas"][max(p["medidas"])]))
    return "\n".join(salida)


def de_la_rama():
    git = ["git", "-C", str(AQUI)]
    subprocess.run([*git, "fetch", "-q", "origin", "medidas"], check=True)
    return subprocess.run([*git, "show", "FETCH_HEAD:medidas.cif"], check=True, capture_output=True).stdout


def main(argv=None):
    p = argparse.ArgumentParser(description="Lo que Instagram cuenta de la cuenta")
    p.add_argument("--guardar", type=Path, metavar="FICHERO", help="suma la medición a este histórico cifrado, si toca")
    p.add_argument("--ya", action="store_true", help="con --guardar: mide aunque no toque")
    p.add_argument("--leer", nargs="?", const="", metavar="FICHERO", help="enseña lo guardado, sin llamar a Instagram")
    args = p.parse_args(argv)
    if args.leer is not None:
        print(informe(descifrar(Path(args.leer).read_bytes() if args.leer else de_la_rama())))
    elif not args.guardar:
        print(informe(sumar({}, medir(), cargar_registro())))
    else:
        try:
            guardar(args.guardar, args.ya)
        except SystemExit as e:
            if args.ya:
                raise
            print(f"::warning::{e}")  # corre cada cuarto de hora: en rojo, sería un correo por ejecución


if __name__ == "__main__":
    main()
