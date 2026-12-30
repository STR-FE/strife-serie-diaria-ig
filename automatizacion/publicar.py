#!/usr/bin/env python3
"""Publica en Instagram el post que toca, segun calendario.json, en cuanto llega su hora.

El workflow lo ejecuta a menudo: publica el post mas antiguo cuya hora (Europe/Madrid) ya paso y
que no consta en el registro, uno por ejecucion. Si GitHub no corre a tiempo, el post sale tarde
en la siguiente ejecucion, aunque sea al dia siguiente, en vez de perderse.

El dia que no tiene nada en calendario.json sale lo que toque del ciclo (ciclo.json): una rueda que
vuelve a empezar sola. De lo atrasado del ciclo solo se recupera lo de ayer.

Imagen suelta: contenedor de medios y publicar. Carrusel: un contenedor por foto
(is_carousel_item), un contenedor CAROUSEL con los hijos, y publicar. Reel: un contenedor REELS con
el vídeo y su portada, que Instagram tarda unos minutos en procesar, y publicar.
Las entradas con "parada": true se saltan.

Detras de cada post salen en historias sus imagenes en vertical ("historias"), en orden: un contenedor
STORIES por imagen. Si alguna falla, el post no se toca y se reintenta en las ejecuciones siguientes.

--prueba crea los contenedores en Instagram y espera a que esten listos, sin publicar nada (caducan
solos a las 24 horas). En GitHub solo se publica desde main; en otra rama, solo --prueba o --dry-run.

Lleva un registro para no publicar dos veces el mismo dia. Y antes de publicar mira si el post ya esta
en Instagram: si el registro no llego a guardarse, se apunta ahora y no sale repetido.

Usa "Instagram API con Instagram Login": host graph.instagram.com, no requiere
pagina de Facebook. Permisos: instagram_business_basic + instagram_business_content_publish.

Variables de entorno necesarias:
  IG_ACCESS_TOKEN   token de larga duracion (60 dias) del panel de la app
  IMAGE_BASE_URL    URL publica HTTPS donde estan las imagenes, sin barra final
  IG_USER_ID        opcional; por defecto "me", que el token ya identifica
  GRAPH_VERSION     opcional, por defecto v25.0
  GRAPH_HOST        opcional, por defecto graph.instagram.com
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CALENDARIO = AQUI / "calendario.json"
CICLO = AQUI / "ciclo.json"
REGISTRO = AQUI / "registro.json"
MADRID = ZoneInfo("Europe/Madrid")
DIAS_ES = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
HISTORIAS_DURANTE = timedelta(hours=3)  # pasado ese rato ya no es la hora buena: las que falten se dejan
OTRA_VUELTA = timedelta(days=20)  # un texto que salio antes es de la vuelta anterior del ciclo, que dura siete semanas
SOLO_PRUEBA = False  # lo enciende --prueba


def ahora():
    return datetime.now(MADRID)


def comprobar_permiso():
    """Corta si no se puede publicar: en modo prueba nunca, y en GitHub solo desde main."""
    if SOLO_PRUEBA:
        raise SystemExit("modo prueba: aqui no se publica")
    ref = os.environ.get("GITHUB_REF")
    if (ref or os.environ.get("GITHUB_ACTIONS")) and ref != "refs/heads/main":
        raise SystemExit(f"solo se publica desde main, y esto corre en {ref}")


def api(metodo, ruta, datos=None):
    if "media_publish" in ruta:
        comprobar_permiso()
    host = os.environ.get("GRAPH_HOST", "graph.instagram.com")
    version = os.environ.get("GRAPH_VERSION", "v25.0")
    url = f"https://{host}/{version}/{ruta}"
    cuerpo = None
    if metodo == "POST":
        cuerpo = urllib.parse.urlencode(datos).encode()
    else:
        url += "?" + urllib.parse.urlencode(datos)
    peticion = urllib.request.Request(url, data=cuerpo, method=metodo)
    try:
        with urllib.request.urlopen(peticion, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "replace")
        raise SystemExit(f"error de la Graph API ({e.code}) en {metodo} {ruta}:\n{detalle}")


def cargar_registro():
    return json.loads(REGISTRO.read_text()) if REGISTRO.exists() else {}


def guardar_registro(registro):
    REGISTRO.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def elegir_pendiente(posts, registro, ahora):
    """El post mas antiguo cuya hora ya paso y que no esta en el registro; None si no hay."""
    ya = ahora.strftime("%Y-%m-%d %H:%M")
    vencidos = [x for x in posts if x["id"] not in registro and not x.get("parada") and f"{x['fecha']} {x['hora']}" <= ya]
    return min(vencidos, key=lambda x: (x["fecha"], x["hora"]), default=None)


def del_ciclo(ciclo, posts, desde, hasta):
    """Lo que pone el ciclo entre esos dos dias: da vueltas sin fin, y el dia que ya tiene publicacion en
    el calendario lo cede sin correr a las demas."""
    lista, inicio = ciclo["publicaciones"], date.fromisoformat(ciclo["desde"])
    ocupados = {p["fecha"] for p in posts if not p.get("parada")}
    salida = []
    for i in range(max((desde - inicio).days, 0), (hasta - inicio).days + 1):
        dia = inicio + timedelta(days=i)
        p = lista[i % len(lista)]
        if dia.isoformat() not in ocupados:
            salida.append({**p, "id": f"{p['id']}@{dia}", "fecha": dia.isoformat(), "dia_semana": DIAS_ES[dia.weekday()]})
    return salida


def leer_posts(desde, hasta):
    """El calendario entero, y lo que pone el ciclo entre esos dos dias."""
    posts = json.loads(CALENDARIO.read_text(encoding="utf-8"))
    ciclo = json.loads(CICLO.read_text(encoding="utf-8")) if CICLO.exists() else None
    return posts + (del_ciclo(ciclo, posts, desde, hasta) if ciclo else [])


def dias_a_mirar(args):
    """Los dias en que se mira el ciclo: el que se pide o, si no se pide ninguno, desde ayer (por si GitHub no corrio a su hora) hasta dentro de tres."""
    pedidos = [args.fecha] if args.fecha else [i.split("@")[1] for i in (args.post_id or "").split(",") if "@" in i]
    fechas = [date.fromisoformat(f.strip()) for f in pedidos]
    hoy = ahora().date()
    return (min(fechas), max(fechas)) if fechas else (hoy - timedelta(days=1), hoy + timedelta(days=3))


def esperar(contenedor, token, etiqueta="contenedor", limite=100, cada=5):
    for _ in range(limite // cada):
        estado = api("GET", contenedor, {"fields": "status_code,status", "access_token": token})
        codigo = estado.get("status_code")
        if codigo == "FINISHED":
            return
        if codigo == "ERROR":
            raise SystemExit(f"  Instagram no pudo procesar el {etiqueta}: {estado.get('status')}")
        print(f"  esperando {etiqueta} ({codigo}) ...")
        time.sleep(cada)
    raise SystemExit(f"  el {etiqueta} no llego a FINISHED en {limite} segundos")


def ya_en_instagram(post, ig_user, token):
    """El id en Instagram si una publicacion reciente lleva este mismo texto; None si no."""
    try:
        ultimas = api("GET", f"{ig_user}/media", {"fields": "id,caption,timestamp", "limit": 15, "access_token": token})
    except SystemExit as e:  # sin poder mirar, manda el registro, como siempre
        print(f"  aviso: no se pudo mirar si ya estaba en Instagram ({e})")
        return None
    texto = " ".join(post["caption"].split())
    return next((m["id"] for m in ultimas.get("data", []) if " ".join((m.get("caption") or "").split()) == texto
                 and ahora() - datetime.fromisoformat(m["timestamp"]) < OTRA_VUELTA), None)


def credenciales(ensayo=False):
    ig_user = os.environ.get("IG_USER_ID") or "me"
    token = os.environ.get("IG_ACCESS_TOKEN")
    base = (os.environ.get("IMAGE_BASE_URL") or "").rstrip("/")
    faltan = [n for n, v in [("IG_ACCESS_TOKEN", token), ("IMAGE_BASE_URL", base)] if not v]
    if faltan and not ensayo:
        raise SystemExit("faltan variables de entorno: " + ", ".join(faltan))
    return ig_user, token, base


def historias_a_medias(posts, registro, momento):
    """El post recien publicado al que le faltan historias; None si no hay."""
    for x in posts:
        fila = registro.get(x["id"], {})
        if "publicado_en" in fila and len(fila.get("historias", [])) < len(x.get("historias", [])) \
                and momento - datetime.fromisoformat(fila["publicado_en"]) < HISTORIAS_DURANTE:
            return x
    return None


def historias_desde(post_id, ig_user, token):
    """Las historias que hay en Instagram posteriores a ese post, por orden; ninguna si no se puede mirar."""
    try:
        salio = api("GET", post_id, {"fields": "timestamp", "access_token": token})["timestamp"]
        activas = api("GET", f"{ig_user}/stories", {"fields": "id,timestamp", "access_token": token}).get("data", [])
    except SystemExit as e:  # manda el registro, como con los posts
        print(f"  aviso: no se pudo mirar que historias hay ({e})")
        return []
    return [h["id"] for h in sorted(activas, key=lambda h: h["timestamp"]) if h["timestamp"] > salio]


def crear_historia(archivo, ig_user, token, base):
    """El contenedor de una historia, ya listo para publicar."""
    contenedor = api("POST", f"{ig_user}/media", {
        "media_type": "STORIES", "image_url": f"{base}/{urllib.parse.quote(archivo)}", "access_token": token,
    })["id"]
    esperar(contenedor, token, "historia")
    return contenedor


def publicar_historias(post, registro):
    """Saca en historias las imagenes del post, una detras de otra, y las va apuntando. Si Instagram falla,
    el post ya esta publicado: se avisa y las que falten salen en la siguiente ejecucion."""
    ig_user, token, base = credenciales()
    fila = registro[post["id"]]
    hechas = fila.setdefault("historias", [])
    en_instagram = historias_desde(fila["post_id"], ig_user, token)[:len(post["historias"])]
    if len(en_instagram) > len(hechas):
        hechas[:] = en_instagram
    try:
        for archivo in post["historias"][len(hechas):]:
            contenedor = crear_historia(archivo, ig_user, token, base)
            hechas.append(api("POST", f"{ig_user}/media_publish", {
                "creation_id": contenedor, "access_token": token,
            })["id"])
            guardar_registro(registro)
            print(f"  en historias: {archivo}")
    except SystemExit as e:
        print(f"::warning::{post['id']}: {len(hechas)} de {len(post['historias'])} en historias. {e}")
    guardar_registro(registro)


def publicar(post, ensayo=False, prueba=False, repetir=False):
    if not (ensayo or prueba):
        comprobar_permiso()
    ig_user, token, base = credenciales(ensayo)

    archivos = post.get("archivos") or [post["archivo"]]
    urls = [f"{base}/{urllib.parse.quote(a)}" for a in archivos]
    tipo = post.get("tipo", "imagen")
    print(f"{post['id']} · {post['fecha']} {post['hora']} ({post['dia_semana']}) · {post['audiencia']} · {tipo}")
    for u in urls:
        print(f"  {'video ' if tipo == 'reel' else 'imagen'} : {u}")
    if tipo == "reel":
        portada = f"{base}/{urllib.parse.quote(post['portada'])}"
        print(f"  portada: {portada}")
    for a in post.get("historias", []):
        print(f"  historia: {base}/{urllib.parse.quote(a)}")
    print(f"  caption: {post['caption'][:80]}{'...' if len(post['caption']) > 80 else ''}")

    if ensayo:
        print("  [ensayo] no se publica nada")
        return None

    repetida = None if repetir else ya_en_instagram(post, ig_user, token)
    if repetida:
        print(f"  ya estaba publicada en Instagram ({repetida}): no se repite")
        return None if prueba else repetida

    if tipo == "carrusel":
        hijos = []
        for u in urls:
            hijo = api("POST", f"{ig_user}/media", {
                "image_url": u, "is_carousel_item": "true", "access_token": token,
            })["id"]
            esperar(hijo, token, "hijo del carrusel")
            hijos.append(hijo)
            print(f"  hijo listo: {hijo}")
        contenedor = api("POST", f"{ig_user}/media", {
            "media_type": "CAROUSEL", "children": ",".join(hijos),
            "caption": post["caption"], "access_token": token,
        })["id"]
    elif tipo == "reel":
        contenedor = api("POST", f"{ig_user}/media", {
            "media_type": "REELS", "video_url": urls[0], "cover_url": portada,
            "share_to_feed": "true", "caption": post["caption"], "access_token": token,
        })["id"]
    elif tipo != "imagen":
        raise SystemExit(f"  no se publicar el tipo {tipo}")
    else:
        contenedor = api("POST", f"{ig_user}/media", {
            "image_url": urls[0], "caption": post["caption"], "access_token": token,
        })["id"]
    print(f"  contenedor creado: {contenedor}")
    if tipo == "reel":
        esperar(contenedor, token, "video", limite=600, cada=20)
    else:
        esperar(contenedor, token)

    if prueba:
        for a in post.get("historias", []):
            crear_historia(a, ig_user, token, base)
        print("  [prueba] contenedores FINISHED; no se publica")
        return None

    publicado = api("POST", f"{ig_user}/media_publish", {
        "creation_id": contenedor, "access_token": token,
    })["id"]
    print(f"  PUBLICADO. id del post: {publicado}")
    return publicado


def main():
    global SOLO_PRUEBA
    p = argparse.ArgumentParser()
    p.add_argument("--fecha", help="AAAA-MM-DD; por defecto hoy en Europe/Madrid")
    p.add_argument("--orden", type=int, help="publicar la publicacion n de la serie (1-49), sin mirar la hora")
    p.add_argument("--id", dest="post_id", help="publicar por id (p. ej. guia-clases, dia-07), sin mirar la hora; con --prueba, varios separados por comas")
    p.add_argument("--prueba", action="store_true", help="crea los contenedores en Instagram sin publicar nada")
    p.add_argument("--dry-run", action="store_true", help="ensayo: muestra que haria sin publicar")
    p.add_argument("--force", action="store_true", help="publicar aunque ya conste en el registro")
    args = p.parse_args()

    posts = leer_posts(*dias_a_mirar(args))
    if args.prueba:
        SOLO_PRUEBA = True
        ids = [i.strip() for i in (args.post_id or "").split(",") if i.strip()]
        desconocidos = set(ids) - {x["id"] for x in posts}
        if not ids or desconocidos:
            raise SystemExit(f"--prueba necesita --id con ids del calendario; no existen: {sorted(desconocidos)}")
        ig_user, token, _ = credenciales()
        cuenta = api("GET", ig_user, {"fields": "account_type", "access_token": token})
        print(f"cuenta de tipo {cuenta.get('account_type')} (por la API, las historias son solo para las BUSINESS)")
        for x in posts:
            if x["id"] in ids:
                publicar(x, prueba=True)
        print(f"prueba terminada: {len(ids)} listas, ninguna publicada.")
        return 0
    if args.post_id:
        elegidos = [x for x in posts if x["id"] == args.post_id]
        if not elegidos:
            raise SystemExit(f"no existe el id {args.post_id}")
    elif args.orden:
        elegidos = [x for x in posts if x.get("orden") == args.orden]
    elif args.fecha:
        elegidos = [x for x in posts if x["fecha"] == args.fecha]
        if not elegidos:
            print(f"{args.fecha}: no hay post programado. Nada que hacer.")
            return 0
    else:
        momento = ahora()
        registro = cargar_registro()
        a_medias = historias_a_medias(posts, registro, momento)
        if a_medias and not args.dry_run:
            print(f"{a_medias['id']}: faltan historias")
            publicar_historias(a_medias, registro)
        vencido = elegir_pendiente(posts, registro, momento)
        siguientes = sorted((x for x in posts if x["id"] not in registro and not x.get("parada")), key=lambda x: (x["fecha"], x["hora"]))
        if not vencido and not (args.dry_run and siguientes):
            if siguientes:
                s = siguientes[0]
                print(f"ahora {momento:%Y-%m-%d %H:%M}: el siguiente es {s['id']}, el {s['fecha']} a las {s['hora']}. Todavia no.")
            else:
                print("no queda nada por publicar.")
            return 0
        elegidos = [vencido or siguientes[0]]
        if vencido and vencido["fecha"] != momento.date().isoformat():
            print(f"atrasado: {vencido['id']} tocaba el {vencido['fecha']} a las {vencido['hora']}; sale ahora.")

    post = elegidos[0]
    registro = cargar_registro()
    clave = post["id"]
    if clave in registro and not args.force:
        print(f"{post['id']} ya se publico el {registro[clave]['publicado_en']} "
              f"(id {registro[clave]['post_id']}). Nada que hacer.")
        return 0

    post_id = publicar(post, args.dry_run, repetir=args.force)
    if post_id:
        registro[clave] = {
            "fecha_programada": post["fecha"],
            "archivos": post.get("archivos") or [post["archivo"]],
            "post_id": post_id,
            "publicado_en": ahora().astimezone(timezone.utc).isoformat(timespec="seconds"),
        }
        guardar_registro(registro)
        if post.get("historias"):
            publicar_historias(post, registro)
    return 0


if __name__ == "__main__":
    sys.exit(main())
