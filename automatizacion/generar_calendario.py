#!/usr/bin/env python3
"""Convierte pies-de-foto.txt y campana-falta-uno.json en calendario.json.

Serie: posts de imagen y carruseles paso a paso, uno al día desde la fecha de inicio,
en el orden de ORDEN y a la hora que toca según el público y el día de la semana.

Detrás va la campaña «Falta uno» (campana-falta-uno.json), que ya trae la fecha y la hora de cada
publicación. Lo que esté marcado con "parada": true en calendario.json sigue parado al regenerar,
y lo ya publicado no se toca.

Los días sin nada en el calendario los pone el ciclo (ciclo.json), que publicar.py lee tal cual: aquí
solo se comprueba que no le falte ningún fichero.

  python3 generar_calendario.py        (la serie empezó el 2026-10-06; otra fecha, como argumento)
"""
import json, os, re, subprocess, sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "pies-de-foto.txt"
CAMPANA = Path(__file__).resolve().parent / "campana-falta-uno.json"
CICLO = Path(__file__).resolve().parent / "ciclo.json"
DESTINO = Path(__file__).resolve().parent / "calendario.json"
REGISTRO = Path(__file__).resolve().parent / "registro.json"
INICIO = "2026-10-06"
MAX_CARRUSEL = 20  # lo que admite Instagram; probado con 11 el 29-dic-2026 (modo prueba)
DIAS_ES = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]

# Horas (Europe/Madrid) por público y día. Quien entrena mira Instagram al salir de la clase
# de la tarde (21:30) y el domingo por la tarde (20:30). Quien dirige un gimnasio da clase por
# la tarde: entre semana se le pilla a mediodía (14:00). El sábado, todos a las 19:00.
# Contrastadas el 22-dic-2026 con «Momentos de más actividad» del panel de Instagram (156
# seguidores): el sábado hay más gente activa de 18 a 21 h que por la mañana o a mediodía.
HORAS = {
    "alumno": ["21:30", "21:30", "21:30", "21:30", "21:30", "19:00", "20:30"],
    "centro": ["14:00", "14:00", "14:00", "14:00", "14:00", "19:00", "20:30"],
    "marca":  ["21:30", "21:30", "21:30", "21:30", "21:30", "19:00", "20:30"],
}

# El orden: primero qué es y cómo se entra; luego el día a día (clases y asistencia), el
# dinero, el atleta (sparring, cuerpo, ranking, perfil), el coach (parte y seguimiento) y la
# gestión fina (miembros, permisos, ajustes). Un post suelto presenta una idea y la guía de
# al lado la enseña paso a paso. Los cierres de marca caen en domingo; el primero abre la serie.
ORDEN = [
    ("dia-07", "marca"),
    ("dia-22", "alumno"), ("guia-alumno", "alumno"),
    ("dia-23", "centro"), ("guia-club", "centro"),
    ("dia-14", "marca"),
    ("dia-02", "centro"), ("dia-01", "alumno"), ("guia-clases", "alumno"),
    ("dia-04", "centro"), ("guia-asistencia", "centro"), ("guia-lista-foto", "centro"),
    ("dia-03", "alumno"), ("guia-hoy", "alumno"),
    ("dia-06", "centro"), ("dia-24", "alumno"), ("guia-cobrar", "centro"),
    ("dia-11", "centro"), ("guia-tienda", "alumno"),
    ("dia-21", "marca"), ("dia-26", "alumno"),
    ("dia-08", "alumno"), ("guia-juego", "alumno"), ("dia-29", "alumno"),
    ("dia-10", "alumno"), ("guia-lesion", "alumno"), ("guia-peso", "alumno"),
    ("dia-05", "alumno"),
    ("dia-16", "centro"), ("guia-parte", "centro"), ("guia-seguimiento", "centro"),
    ("dia-17", "alumno"), ("dia-12", "alumno"), ("dia-15", "alumno"), ("guia-perfil", "alumno"),
    ("dia-13", "centro"), ("guia-miembros", "centro"),
    ("dia-20", "centro"), ("dia-25", "centro"), ("guia-invitar", "centro"),
    ("dia-18", "centro"), ("guia-chat", "alumno"),
    ("guia-permisos", "centro"), ("dia-19", "alumno"), ("dia-09", "centro"),
    ("dia-27", "centro"), ("guia-centro", "centro"),
    ("dia-28", "marca"),
    ("guia-ajustes-alumno", "alumno"), ("guia-ajustes-centro", "centro"),
    ("guia-lesion-juego", "alumno"), ("guia-aparte", "alumno"), ("guia-avisos", "alumno"),
]


def campo(cuerpo, nombre):
    m = re.search(rf"^{nombre}:\s*(.+)$", cuerpo, re.MULTILINE)
    return m.group(1).strip() if m else None


def leer_inicio():
    crudo = (sys.argv[1] if len(sys.argv) > 1 else "") or os.environ.get("FECHA_INICIO", "") or INICIO
    try:
        return date.fromisoformat(crudo.strip())
    except ValueError:
        raise SystemExit(f"fecha no valida: {crudo!r} — usa el formato AAAA-MM-DD")


def ficheros_del_repo():
    """Lo que hay en git aunque no esté en el disco (un clon parcial no baja las imágenes viejas)."""
    r = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "jpg", "mp4", "historias"], cwd=RAIZ,
                       capture_output=True, text=True, encoding="utf-8")
    en_disco = {p.relative_to(RAIZ).as_posix() for d in ("jpg", "mp4", "historias") for p in (RAIZ / d).rglob("*.*")}
    return set(r.stdout.split("\n")) - {""} | en_disco


def leer_piezas(ficheros):
    texto = FUENTE.read_text(encoding="utf-8")
    piezas = {}
    for m in re.finditer(r"^D[ÍI]A\s+(\d+)\s*·\s*(.+?)$([\s\S]*?)(?=^D[ÍI]A\s|^CARRUSEL|\Z)", texto, re.MULTILINE):
        numero, cuerpo = int(m.group(1)), m.group(3)
        archivo = re.sub(r"\s*\(.*\)$", "", campo(cuerpo, "Archivo") or "")
        pie, tags = campo(cuerpo, "Pie"), campo(cuerpo, "Tags") or ""
        if not (archivo and pie):
            raise SystemExit(f"DIA {numero}: falta Archivo o Pie")
        piezas[f"dia-{numero:02d}"] = {"tipo": "imagen", "archivos": [f"jpg/{archivo[:-4]}.jpg"],
                                       "caption": f"{pie}\n\n{tags}".strip()}
    for m in re.finditer(r"^CARRUSEL\s*·\s*(.+?)$([\s\S]*?)(?=^CARRUSEL\s|^D[ÍI]A\s|\Z)", texto, re.MULTILINE):
        cuerpo = m.group(2)
        pid, pie, tags = campo(cuerpo, "Id"), campo(cuerpo, "Pie"), campo(cuerpo, "Tags") or ""
        if not (pid and pie):
            raise SystemExit(f"carrusel sin Id o sin Pie: {m.group(1)}")
        archivos = sorted(f for f in ficheros if re.fullmatch(rf"jpg/{re.escape(pid)}/[^/]+\.jpg", f))
        piezas[pid] = {"tipo": "carrusel", "archivos": archivos,
                       "caption": f"{pie}\n\n{tags}".strip()}
    return piezas


def construir(inicio, piezas):
    posts = []
    for i, (pid, publico) in enumerate(ORDEN):
        if pid not in piezas:
            raise SystemExit(f"{pid} está en ORDEN pero no en pies-de-foto.txt")
        dia = inicio + timedelta(days=i)
        p = {"id": pid, "orden": i + 1, "fecha": dia.isoformat(), "dia_semana": DIAS_ES[dia.weekday()],
             "hora": HORAS[publico][dia.weekday()], "audiencia": publico, **piezas[pid]}
        if p["tipo"] == "imagen":
            p["archivo"] = p["archivos"][0]
        posts.append(p)
    return posts


def leer_campana(ya):
    """Las publicaciones de la campaña, por fecha y numeradas a continuación de las `ya` que hay."""
    posts = []
    for i, c in enumerate(sorted(json.loads(CAMPANA.read_text(encoding="utf-8")), key=lambda c: (c["fecha"], c["hora"]))):
        p = {"id": c["id"], "orden": ya + i + 1, "fecha": c["fecha"],
             "dia_semana": DIAS_ES[date.fromisoformat(c["fecha"]).weekday()], "hora": c["hora"],
             "audiencia": c["audiencia"], "tipo": c["tipo"], "archivos": c["archivos"]}
        for campo in ("portada", "historias"):
            if campo in c:
                p[campo] = c[campo]
        p["caption"] = c["caption"]
        if c["tipo"] != "carrusel":
            p["archivo"] = c["archivos"][0]
        posts.append(p)
    return posts


def conservar(posts):
    """Lo ya publicado se queda como estaba en el calendario, y lo parado, parado."""
    if not DESTINO.exists():
        return
    antes = {p["id"]: p for p in json.loads(DESTINO.read_text(encoding="utf-8"))}
    publicado = json.loads(REGISTRO.read_text(encoding="utf-8")) if REGISTRO.exists() else {}
    for i, p in enumerate(posts):
        viejo = antes.get(p["id"], {})
        if p["id"] in publicado and viejo:
            posts[i] = viejo
        elif viejo.get("parada"):
            p["parada"] = True


def validar(posts, piezas, ficheros, ciclo=()):
    errores = []
    ids = [p["id"] for p in posts]
    if len(set(ids)) != len(ids):
        errores.append("hay ids repetidos")
    fechas = [f"{p['fecha']} {p['hora']}" for p in posts]
    for f in sorted({f for f in fechas if fechas.count(f) > 1}):
        errores.append(f"hay más de una publicación el {f}")
    for pid in sorted(set(piezas) - set(ids)):
        errores.append(f"{pid} está en pies-de-foto.txt pero no en ORDEN")
    for p in [*posts, *ciclo]:
        if p["tipo"] == "carrusel" and not (2 <= len(p["archivos"]) <= MAX_CARRUSEL):
            errores.append(f"{p['id']}: carrusel con {len(p['archivos'])} fotos (de 2 a {MAX_CARRUSEL})")
        for a in p["archivos"] + ([p["portada"]] if "portada" in p else []) + p.get("historias", []):
            if a not in ficheros:
                errores.append(f"{p['id']}: no existe {a}")
        if len(p["caption"]) > 2200:
            errores.append(f"{p['id']}: caption de {len(p['caption'])} caracteres (limite 2200)")
        if len(re.findall(r"#\w", p["caption"])) > 30:
            errores.append(f"{p['id']}: más de 30 etiquetas")
    return list(dict.fromkeys(errores))  # las del ciclo suelen estar también en el calendario


if __name__ == "__main__":
    inicio = leer_inicio()
    ficheros = ficheros_del_repo()
    piezas = leer_piezas(ficheros)
    posts = construir(inicio, piezas)
    posts += leer_campana(len(posts))
    conservar(posts)
    ciclo = json.loads(CICLO.read_text(encoding="utf-8")) if CICLO.exists() else {"publicaciones": []}
    errores = validar(posts, piezas, ficheros, ciclo["publicaciones"])
    DESTINO.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(posts)} publicaciones -> {DESTINO.name}, del {posts[0]['fecha']} al {posts[-1]['fecha']}")
    for p in posts:
        extra = f" · {len(p['archivos'])} fotos" if p["tipo"] == "carrusel" else ""
        print(f"  {p['fecha']} {p['dia_semana']:9s} {p['hora']}  {p['audiencia']:6s} {p['id']}{extra}")
    if ciclo["publicaciones"]:
        print(f"y desde el {ciclo['desde']}, los días libres, {len(ciclo['publicaciones'])} en bucle")
    if errores:
        print("\nAVISOS:")
        for e in errores:
            print(f"  - {e}")
        raise SystemExit(1)
    print("validacion OK")
