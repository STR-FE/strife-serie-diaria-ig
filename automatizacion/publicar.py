#!/usr/bin/env python3
"""Publica en Instagram el post que toca, segun calendario.json, en cuanto llega su hora.

El workflow lo ejecuta a menudo: publica el post mas antiguo cuya hora (Europe/Madrid) ya paso y
que no consta en el registro, uno por ejecucion. Si GitHub no corre a tiempo, el post sale tarde
en la siguiente ejecucion, aunque sea al dia siguiente, en vez de perderse.

Imagen suelta: contenedor de medios y publicar. Carrusel: un contenedor por foto
(is_carousel_item), un contenedor CAROUSEL con los hijos, y publicar. Reel: un contenedor REELS con
el vídeo y su portada, que Instagram tarda unos minutos en procesar, y publicar.
Las entradas con "parada": true se saltan.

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
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CALENDARIO = AQUI / "calendario.json"
REGISTRO = AQUI / "registro.json"
MADRID = ZoneInfo("Europe/Madrid")
SOLO_PRUEBA = False  # lo enciende --prueba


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
    """El id en Instagram si una de las ultimas publicaciones lleva este mismo texto; None si no."""
    try:
        ultimas = api("GET", f"{ig_user}/media", {"fields": "id,caption", "limit": 15, "access_token": token})
    except SystemExit as e:  # sin poder mirar, manda el registro, como siempre
        print(f"  aviso: no se pudo mirar si ya estaba en Instagram ({e})")
        return None
    texto = " ".join(post["caption"].split())
    return next((m["id"] for m in ultimas.get("data", []) if " ".join((m.get("caption") or "").split()) == texto), None)


def publicar(post, ensayo=False, prueba=False, repetir=False):
    if not (ensayo or prueba):
        comprobar_permiso()
    ig_user = os.environ.get("IG_USER_ID") or "me"
    token = os.environ.get("IG_ACCESS_TOKEN")
    base = (os.environ.get("IMAGE_BASE_URL") or "").rstrip("/")
    faltan = [n for n, v in [("IG_ACCESS_TOKEN", token), ("IMAGE_BASE_URL", base)] if not v]
    if faltan and not ensayo:
        raise SystemExit("faltan variables de entorno: " + ", ".join(faltan))

    archivos = post.get("archivos") or [post["archivo"]]
    urls = [f"{base}/{urllib.parse.quote(a)}" for a in archivos]
    tipo = post.get("tipo", "imagen")
    print(f"{post['id']} · {post['fecha']} {post['hora']} ({post['dia_semana']}) · {post['audiencia']} · {tipo}")
    for u in urls:
        print(f"  {'video ' if tipo == 'reel' else 'imagen'} : {u}")
    if tipo == "reel":
        portada = f"{base}/{urllib.parse.quote(post['portada'])}"
        print(f"  portada: {portada}")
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
        print("  [prueba] contenedor FINISHED; no se publica")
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

    posts = json.loads(CALENDARIO.read_text(encoding="utf-8"))
    if args.prueba:
        SOLO_PRUEBA = True
        ids = [i.strip() for i in (args.post_id or "").split(",") if i.strip()]
        desconocidos = set(ids) - {x["id"] for x in posts}
        if not ids or desconocidos:
            raise SystemExit(f"--prueba necesita --id con ids del calendario; no existen: {sorted(desconocidos)}")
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
        elegidos = [x for x in posts if x["orden"] == args.orden]
    elif args.fecha:
        elegidos = [x for x in posts if x["fecha"] == args.fecha]
        if not elegidos:
            print(f"{args.fecha}: no hay post programado. Nada que hacer.")
            return 0
    else:
        ahora = datetime.now(MADRID)
        registro = cargar_registro()
        vencido = elegir_pendiente(posts, registro, ahora)
        siguientes = sorted((x for x in posts if x["id"] not in registro and not x.get("parada")), key=lambda x: (x["fecha"], x["hora"]))
        if not vencido and not (args.dry_run and siguientes):
            if siguientes:
                s = siguientes[0]
                print(f"ahora {ahora:%Y-%m-%d %H:%M}: el siguiente es {s['id']}, el {s['fecha']} a las {s['hora']}. Todavia no.")
            else:
                print("no queda nada por publicar.")
            return 0
        elegidos = [vencido or siguientes[0]]
        if vencido and vencido["fecha"] != ahora.date().isoformat():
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
            "publicado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        guardar_registro(registro)
    return 0


if __name__ == "__main__":
    sys.exit(main())
