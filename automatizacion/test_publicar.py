"""Pruebas de publicar.py y del calendario. Sin red: cd automatizacion && python3 -m unittest"""
import contextlib, io, json, os, re, struct, sys, tempfile, unittest
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import generar_calendario as generar
import publicar
from generar_calendario import MAX_CARRUSEL, RAIZ, ficheros_del_repo
from publicar import MADRID, del_ciclo, elegir_pendiente

POSTS = [
    {"orden": 1, "id": "a", "fecha": "2026-10-07", "hora": "21:30"},
    {"orden": 2, "id": "b", "fecha": "2026-10-08", "hora": "21:30"},
    {"orden": 3, "id": "c", "fecha": "2026-10-09", "hora": "14:00"},
]


def a_las(texto):
    return datetime.strptime(texto, "%Y-%m-%d %H:%M").replace(tzinfo=MADRID)


class ElegirPendiente(unittest.TestCase):
    def test_antes_de_su_hora_no_publica(self):
        self.assertIsNone(elegir_pendiente(POSTS, {"a": {}}, a_las("2026-10-08 17:38")))

    def test_a_su_hora_publica_el_de_hoy(self):
        self.assertEqual(elegir_pendiente(POSTS, {"a": {}}, a_las("2026-10-08 21:30"))["id"], "b")

    def test_un_post_sin_ejecucion_en_su_franja_sale_al_dia_siguiente(self):
        # 8 oct: GitHub no corrio entre las 21:30 y medianoche; la siguiente ejecucion es el 9 a las 03:00
        self.assertEqual(elegir_pendiente(POSTS, {"a": {}}, a_las("2026-10-09 03:00"))["id"], "b")

    def test_varios_atrasados_salen_de_uno_en_uno_el_mas_antiguo_primero(self):
        self.assertEqual(elegir_pendiente(POSTS, {}, a_las("2026-10-09 15:00"))["id"], "a")

    def test_lo_ya_registrado_no_se_repite(self):
        self.assertIsNone(elegir_pendiente(POSTS, {"a": {}, "b": {}, "c": {}}, a_las("2026-10-10 12:00")))

    def test_lo_parado_se_salta_y_sigue_el_siguiente(self):
        posts = [{**POSTS[0], "parada": True}, *POSTS[1:]]
        self.assertEqual(elegir_pendiente(posts, {}, a_las("2026-10-09 15:00"))["id"], "b")


CICLO = {"desde": "2027-02-09", "publicaciones": [{"id": i, "hora": "21:00"} for i in "abc"]}


def dias(desde, hasta, ocupados=()):
    posts = [{"id": "x", "fecha": f} for f in ocupados]
    return [p["id"] for p in del_ciclo(CICLO, posts, date.fromisoformat(desde), date.fromisoformat(hasta))]


class Ciclo(unittest.TestCase):
    def test_al_acabar_vuelve_a_empezar(self):
        self.assertEqual(dias("2027-02-11", "2027-02-13"), ["c@2027-02-11", "a@2027-02-12", "b@2027-02-13"])

    def test_no_se_acaba_nunca(self):
        self.assertEqual(len(dias("2031-02-01", "2031-02-28")), 28)

    def test_antes_de_empezar_no_pone_nada(self):
        self.assertEqual(dias("2027-02-06", "2027-02-09"), ["a@2027-02-09"])

    def test_cede_el_dia_que_ya_tiene_publicacion_y_no_corre_a_las_demas(self):
        self.assertEqual(dias("2027-02-09", "2027-02-11", ["2027-02-10"]), ["a@2027-02-09", "c@2027-02-11"])

    def test_lo_parado_en_el_calendario_no_ocupa_el_dia(self):
        parado = [{"id": "x", "fecha": "2027-02-09", "parada": True}]
        dia = date(2027, 2, 9)
        self.assertEqual([p["id"] for p in del_ciclo(CICLO, parado, dia, dia)], ["a@2027-02-09"])

    def test_cada_una_lleva_su_fecha_y_su_dia(self):
        dia = date(2027, 2, 10)
        p, = del_ciclo(CICLO, [], dia, dia)
        self.assertEqual((p["fecha"], p["dia_semana"], p["hora"]), ("2027-02-10", "miercoles", "21:00"))


REEL = {"id": "r", "fecha": "2027-01-10", "hora": "18:00", "dia_semana": "domingo", "audiencia": "alumno",
        "tipo": "reel", "archivos": ["mp4/r.mp4"], "portada": "mp4/r.jpg", "caption": "hola"}
CARRUSEL = {**REEL, "id": "c", "tipo": "carrusel", "archivos": ["jpg/c/01.jpg", "jpg/c/02.jpg"],
            "historias": ["historias/c/01.jpg", "historias/c/02.jpg"]}
MAIN = {"IG_ACCESS_TOKEN": "x", "IMAGE_BASE_URL": "https://ejemplo.org/base/", "GITHUB_ACTIONS": "true",
        "GITHUB_REF": "refs/heads/main"}
RAMA = {**MAIN, "GITHUB_REF": "refs/heads/otra"}


class ConInstagramFalso(unittest.TestCase):
    """Sustituye la red: guarda cada peticion y contesta lo que contestaria Instagram."""

    def setUp(self):
        self.peticiones, self.estados, self.en_instagram = [], [], []
        self.salio, self.historias, self.contenedores, self.falla = "2027-02-10T20:00:30+0000", [], set(), None
        for p in (mock.patch.object(publicar.urllib.request, "urlopen", self.red),
                  mock.patch.object(publicar.time, "sleep"), mock.patch.object(publicar, "SOLO_PRUEBA", False),
                  contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)

    def red(self, peticion, timeout):
        datos = dict(publicar.urllib.parse.parse_qsl((peticion.data or b"").decode()))
        metodo, url = peticion.get_method(), peticion.full_url.split("?")[0]
        self.peticiones.append((metodo, url, datos))
        if self.falla and self.falla in datos.get("image_url", ""):
            raise publicar.urllib.error.HTTPError(url, 500, "fallo", {}, io.BytesIO(b"fallo de Instagram"))
        if metodo == "GET" and url.endswith(("/media", "/stories")):
            campos = publicar.urllib.parse.parse_qs(peticion.full_url.split("?")[1])["fields"][0].split(",")
            lista = self.en_instagram if url.endswith("/media") else self.historias
            return io.StringIO(json.dumps({"data": [{k: v for k, v in x.items() if k in campos} for x in lista]}))
        if metodo == "GET":
            return io.StringIO(json.dumps({"status_code": self.estados.pop(0) if self.estados else "FINISHED",
                                           "timestamp": self.salio, "account_type": "BUSINESS"}))
        nuevo = str(len(self.peticiones))
        if datos.get("media_type") == "STORIES":
            self.contenedores.add(nuevo)
        elif datos.get("creation_id") in self.contenedores:
            self.historias.append({"id": nuevo, "timestamp": f"2027-02-10T20:01:{len(self.historias):02d}+0000"})
        return io.StringIO(json.dumps({"id": nuevo}))

    def publicados(self):
        return [u for _, u, _ in self.peticiones if "media_publish" in u]

    def historias_pedidas(self):
        return [d["image_url"].split("/base/")[1] for _, _, d in self.peticiones if d.get("media_type") == "STORIES"]


class Publicar(ConInstagramFalso):
    def test_reel_en_main(self):
        self.estados = ["IN_PROGRESS"] * 12 + ["FINISHED"]
        with mock.patch.dict(os.environ, MAIN):
            self.assertTrue(publicar.publicar(REEL))
        datos = next(d for m, _, d in self.peticiones if m == "POST")
        self.assertEqual(datos["media_type"], "REELS")
        self.assertEqual(datos["video_url"], "https://ejemplo.org/base/mp4/r.mp4")
        self.assertEqual(datos["cover_url"], "https://ejemplo.org/base/mp4/r.jpg")
        self.assertEqual(datos["share_to_feed"], "true")
        self.assertEqual(len(self.publicados()), 1)

    def test_si_el_video_falla_o_no_acaba_no_se_publica(self):
        for estados in (["ERROR"], ["IN_PROGRESS"] * 100):
            self.estados = estados
            with mock.patch.dict(os.environ, MAIN), self.assertRaises(SystemExit):
                publicar.publicar(REEL)
        self.assertEqual(self.publicados(), [])

    def test_lo_que_ya_esta_en_instagram_no_se_repite_y_se_apunta(self):
        hace_poco = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
        self.en_instagram = [{"id": "7", "timestamp": hace_poco}, {"id": "8", "caption": "hola \n", "timestamp": hace_poco}]
        with mock.patch.dict(os.environ, MAIN):
            self.assertEqual(publicar.publicar(REEL), "8")
        self.assertEqual([m for m, _, _ in self.peticiones], ["GET"])

    def test_la_vuelta_anterior_del_ciclo_no_cuenta_como_ya_publicada(self):
        # Tras un mes con la serie parada, la que toca puede estar aun entre las quince ultimas de la cuenta.
        self.en_instagram = [{"id": "8", "caption": "hola", "timestamp": "2027-01-06T20:00:00+0000"}]
        with mock.patch.dict(os.environ, MAIN), mock.patch.object(publicar, "ahora", lambda: a_las("2027-02-10 21:00")):
            self.assertNotEqual(publicar.publicar(REEL), "8")
        self.assertEqual(len(self.publicados()), 1)

    def test_si_no_se_puede_mirar_instagram_se_publica_igual(self):
        api = publicar.api

        def sin_lista(metodo, ruta, datos=None):
            if metodo == "GET" and ruta.endswith("/media"):
                raise SystemExit("error 400")
            return api(metodo, ruta, datos)

        with mock.patch.dict(os.environ, MAIN), mock.patch.object(publicar, "api", sin_lista):
            self.assertTrue(publicar.publicar(CARRUSEL))
        self.assertEqual(len(self.publicados()), 1)

    def test_fuera_de_main_no_se_publica_ni_se_crea_nada(self):
        for ref in ("refs/heads/otra", "refs/pull/3/merge", "refs/tags/main", ""):
            with mock.patch.dict(os.environ, {**RAMA, "GITHUB_REF": ref}), self.assertRaises(SystemExit):
                publicar.publicar(CARRUSEL)
        self.assertEqual(self.peticiones, [])

    def test_media_publish_cortado_en_la_propia_llamada(self):
        with mock.patch.dict(os.environ, RAMA), self.assertRaises(SystemExit):
            publicar.api("POST", "me/media_publish", {})
        with mock.patch.dict(os.environ, MAIN), mock.patch.object(publicar, "SOLO_PRUEBA", True), \
                self.assertRaises(SystemExit):
            publicar.api("POST", "me/media_publish", {})
        self.assertEqual(self.peticiones, [])

    def test_modo_prueba_crea_contenedores_y_no_publica_ni_apunta(self):
        for entorno in (RAMA, MAIN):
            self.peticiones.clear()
            calendario = mock.Mock(read_text=lambda **k: json.dumps([REEL, CARRUSEL]))
            with mock.patch.dict(os.environ, entorno), mock.patch.object(publicar, "CALENDARIO", calendario), \
                    mock.patch.object(publicar, "guardar_registro") as guardar, \
                    mock.patch.object(sys, "argv", ["publicar.py", "--prueba", "--id", "r,c"]):
                self.assertEqual(publicar.main(), 0)
            self.assertEqual([d.get("media_type") for m, _, d in self.peticiones if m == "POST"],
                             ["REELS", None, None, "CAROUSEL", "STORIES", "STORIES"])
            self.assertEqual(self.publicados(), [])
            guardar.assert_not_called()


def pieza(i, **mas):
    return {"id": i, "hora": "21:00", "audiencia": "centro", "tipo": "imagen", "archivos": [f"jpg/{i}/01.jpg"],
            "archivo": f"jpg/{i}/01.jpg", "caption": f"texto de {i}", **mas}


class TipoDeCuenta(ConInstagramFalso):
    def test_la_prueba_dice_que_tipo_de_cuenta_es(self):
        # Por la API, las historias solo las publica una cuenta de empresa.
        salida = io.StringIO()
        calendario = mock.Mock(read_text=lambda **k: json.dumps([CARRUSEL]))
        with mock.patch.dict(os.environ, RAMA), mock.patch.object(publicar, "CALENDARIO", calendario), \
                mock.patch.object(sys, "argv", ["publicar.py", "--prueba", "--id", "c"]), contextlib.redirect_stdout(salida):
            publicar.main()
        self.assertIn("cuenta de tipo BUSINESS", salida.getvalue())


class ConFicheros(ConInstagramFalso):
    """publicar.py de principio a fin, con sus ficheros en una carpeta aparte y la hora que se le diga."""

    def setUp(self):
        super().setUp()
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        for nombre in ("CALENDARIO", "CICLO", "REGISTRO"):
            fichero = Path(carpeta.name) / f"{nombre}.json"
            p = mock.patch.object(publicar, nombre, fichero, create=True)
            p.start()
            self.addCleanup(p.stop)
        self.calendario([])
        self.ciclo([pieza(i) for i in "abc"])
        self.registro = {}

    def calendario(self, posts):
        publicar.CALENDARIO.write_text(json.dumps(posts), encoding="utf-8")

    def ciclo(self, piezas, desde="2027-02-09"):
        publicar.CICLO.write_text(json.dumps({"desde": desde, "publicaciones": piezas}), encoding="utf-8")

    @property
    def registro(self):
        return json.loads(publicar.REGISTRO.read_text(encoding="utf-8"))

    @registro.setter
    def registro(self, valor):
        publicar.REGISTRO.write_text(json.dumps(valor), encoding="utf-8")

    def ejecutar(self, momento, *argumentos):
        with mock.patch.dict(os.environ, MAIN), mock.patch.object(publicar, "ahora", lambda: a_las(momento), create=True), \
                mock.patch.object(sys, "argv", ["publicar.py", *argumentos]):
            return publicar.main()


class Ejecucion(ConFicheros):
    def test_a_su_hora_sale_la_del_ciclo_y_se_apunta_con_su_fecha(self):
        self.registro = {"a@2027-02-09": {}}
        self.ejecutar("2027-02-10 20:45")
        self.assertEqual(self.publicados(), [])
        self.ejecutar("2027-02-10 21:00")
        self.assertEqual(len(self.publicados()), 1)
        self.assertEqual(list(self.registro), ["a@2027-02-09", "b@2027-02-10"])

    def test_el_calendario_manda_sobre_el_ciclo(self):
        self.calendario([{**pieza("padre"), "fecha": "2027-02-10", "dia_semana": "miercoles"}])
        self.registro = {"a@2027-02-09": {}}
        for _ in range(3):
            self.ejecutar("2027-02-10 23:00")
        self.assertEqual(list(self.registro), ["a@2027-02-09", "padre"])

    def test_tras_una_semana_sin_github_sale_solo_la_de_ayer(self):
        for _ in range(3):
            self.ejecutar("2027-02-18 03:00")
        self.assertEqual(list(self.registro), ["c@2027-02-17"])

    def test_una_parada_en_el_ciclo_no_sale_y_las_demas_siguen_en_su_dia(self):
        self.ciclo([pieza("a"), pieza("b", parada=True), pieza("c")])
        self.registro = {"a@2027-02-09": {}}
        self.ejecutar("2027-02-10 21:00")
        self.assertEqual(self.publicados(), [])
        self.ejecutar("2027-02-11 21:00")
        self.assertEqual(list(self.registro), ["a@2027-02-09", "c@2027-02-11"])

    def test_se_puede_mirar_que_saldra_un_dia_lejano(self):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.ejecutar("2026-12-30 10:00", "--fecha", "2027-04-14", "--dry-run")
        self.assertIn("b@2027-04-14", salida.getvalue())
        self.assertEqual(self.peticiones, [])


class Historias(ConFicheros):
    """Cada publicacion sale tambien en historias: sus imagenes, en vertical y en orden."""

    def setUp(self):
        super().setUp()
        self.post = {**pieza("p", tipo="carrusel", archivos=["jpg/p/01.jpg", "jpg/p/02.jpg"],
                             historias=["historias/p/01.jpg", "historias/p/02.jpg"]),
                     "fecha": "2027-02-10", "dia_semana": "miercoles"}
        self.calendario([self.post])
        self.ciclo([pieza("a")], desde="2028-01-01")
        self.fila = {"post_id": "9", "publicado_en": "2027-02-10T20:00:30+00:00"}

    def test_salen_detras_del_post_en_orden_y_quedan_apuntadas(self):
        self.assertEqual(self.ejecutar("2027-02-10 21:00"), 0)
        self.assertEqual([d.get("media_type", "publicar" if "creation_id" in d else "foto")
                          for m, _, d in self.peticiones if m == "POST"],
                         ["foto", "foto", "CAROUSEL", "publicar", "STORIES", "publicar", "STORIES", "publicar"])
        self.assertEqual(self.historias_pedidas(), self.post["historias"])
        self.assertEqual(self.registro["p"]["historias"], [h["id"] for h in self.historias])

    def test_si_una_falla_se_guarda_lo_hecho_y_la_siguiente_ejecucion_pone_la_que_falta(self):
        self.falla = "historias/p/02.jpg"
        self.assertEqual(self.ejecutar("2027-02-10 21:00"), 0)
        self.assertEqual(len(self.registro["p"]["historias"]), 1)
        self.falla = None
        self.peticiones.clear()
        self.ejecutar("2027-02-10 21:15")
        self.assertEqual(self.historias_pedidas(), ["historias/p/02.jpg"])
        self.assertEqual(len(self.publicados()), 1)
        self.assertEqual(len(self.registro["p"]["historias"]), 2)

    def test_completas_no_se_vuelve_a_preguntar(self):
        self.registro = {"p": {**self.fila, "historias": ["1", "2"]}}
        self.ejecutar("2027-02-10 21:15")
        self.assertEqual(self.peticiones, [])

    def test_la_que_salio_sin_apuntarse_no_se_repite(self):
        self.registro = {"p": self.fila}
        self.historias = [{"id": "5", "timestamp": "2027-02-10T20:00:50+0000"}]
        self.ejecutar("2027-02-10 21:15")
        self.assertEqual(self.historias_pedidas(), ["historias/p/02.jpg"])
        self.assertEqual(self.registro["p"]["historias"][0], "5")

    def test_las_de_antes_del_post_no_cuentan(self):
        self.registro = {"p": self.fila}
        self.historias = [{"id": "5", "timestamp": "2027-02-10T12:00:00+0000"}]
        self.ejecutar("2027-02-10 21:15")
        self.assertEqual(self.historias_pedidas(), self.post["historias"])

    def test_si_el_registro_se_perdio_se_apunta_el_post_y_salen_sus_historias(self):
        self.en_instagram = [{"id": "9", "caption": self.post["caption"], "timestamp": self.salio}]
        self.ejecutar("2027-02-10 21:15")
        self.assertEqual(self.registro["p"]["post_id"], "9")
        self.assertEqual(self.historias_pedidas(), self.post["historias"])

    def test_pasadas_unas_horas_no_se_insiste(self):
        self.registro = {"p": self.fila}
        self.ejecutar("2027-02-11 01:00")
        self.assertEqual(self.peticiones, [])

    def test_las_del_ciclo_tambien(self):
        self.calendario([])
        self.ciclo([{**self.post, "id": "z"}])
        self.registro = {"z@2027-02-09": {}}
        self.ejecutar("2027-02-10 21:00")
        self.assertEqual(self.historias_pedidas(), self.post["historias"])
        self.assertEqual(len(self.registro["z@2027-02-10"]["historias"]), 2)

    def test_el_ensayo_las_ensena(self):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.ejecutar("2027-02-10 10:00", "--dry-run")
        self.assertIn("https://ejemplo.org/base/historias/p/02.jpg", salida.getvalue())
        self.assertEqual(self.peticiones, [])


class Generador(unittest.TestCase):
    """generar_calendario.py: la campaña entra con sus historias, y si falta algun fichero se avisa."""

    PIEZA = {"id": "p", "fecha": "2027-02-10", "hora": "21:00", "audiencia": "centro", "tipo": "imagen",
             "archivos": ["jpg/p/01.jpg"], "historias": ["historias/p/01.jpg"], "caption": "hola"}

    def test_la_campana_entra_con_sus_historias(self):
        with mock.patch.object(generar, "CAMPANA", mock.Mock(read_text=lambda **k: json.dumps([self.PIEZA]))):
            p, = generar.leer_campana(0)
        self.assertEqual(p["historias"], ["historias/p/01.jpg"])

    def test_avisa_de_la_historia_que_falta(self):
        self.assertEqual(generar.validar([self.PIEZA], {}, {"jpg/p/01.jpg"}), ["p: no existe historias/p/01.jpg"])

    def test_tambien_revisa_las_del_ciclo(self):
        self.assertEqual(generar.validar([], {}, {"jpg/p/01.jpg"}, [self.PIEZA]), ["p: no existe historias/p/01.jpg"])


def medidas(fichero):
    """Ancho y alto de un JPEG, leidos de su cabecera."""
    b, i = fichero.read_bytes(), 2
    while b[i + 1] not in (0xC0, 0xC1, 0xC2):
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")


PILOTO = ("2026-12-30", "2026-12-31")


class Calendario(unittest.TestCase):
    """Lo que queda por publicar en el calendario de verdad."""

    @classmethod
    def setUpClass(cls):
        cls.posts = json.loads(publicar.CALENDARIO.read_text(encoding="utf-8"))
        registro = publicar.cargar_registro()
        cls.pendientes = [p for p in cls.posts if p["id"] not in registro and not p.get("parada")]
        cls.ciclo = json.loads(publicar.CICLO.read_text(encoding="utf-8"))
        cls.por_salir = cls.pendientes + cls.ciclo["publicaciones"]
        cls.ficheros = ficheros_del_repo()
        # Lo que saldra desde manana hasta dentro de mas de un año, dia a dia.
        manana = publicar.ahora().date() + timedelta(days=1)
        cls.dias = [(manana + timedelta(days=i)).isoformat() for i in range(400)]
        cls.saldra = sorted([p for p in cls.pendientes if p["fecha"] in cls.dias]
                            + del_ciclo(cls.ciclo, cls.posts, manana, date.fromisoformat(cls.dias[-1])), key=lambda p: p["fecha"])

    def test_ids_unicos_y_una_publicacion_al_dia(self):
        for campo in ("id", "orden"):
            self.assertEqual([k for k, n in Counter(p[campo] for p in self.posts).items() if n > 1], [], campo)
        # La prueba piloto: tres al dia, a horas distintas. Desde el 1 de enero, una.
        dias = Counter(p["fecha"] for p in self.posts)
        self.assertEqual({d: n for d, n in dias.items() if n > 1}, dict.fromkeys(PILOTO, 3))
        self.assertEqual(len({(p["fecha"], p["hora"]) for p in self.posts}), len(self.posts))

    def test_ninguna_fecha_pasada(self):
        ahora = f"{datetime.now(MADRID):%Y-%m-%d %H:%M}"
        self.assertEqual([p["id"] for p in self.pendientes if f"{p['fecha']} {p['hora']}" <= ahora], [])

    def test_formato(self):
        for p in self.por_salir:
            with self.subTest(p["id"]):
                self.assertRegex(p["hora"], r"^([01]\d|2[0-3]):(00|15|30|45)$")
                self.assertIn(p["tipo"], ("imagen", "carrusel", "reel"))
                n = len(p["archivos"])
                self.assertTrue(2 <= n <= MAX_CARRUSEL if p["tipo"] == "carrusel" else n == 1, n)
                self.assertLessEqual(len(p["caption"]), 2200)
                self.assertLessEqual(len(re.findall(r"#\w", p["caption"])), 30)
                if "gratis hasta 35" in p["caption"].lower() or "hasta 35, gratis" in p["caption"].lower():
                    self.assertIn("siempre 14,99 € al mes", p["caption"])

    def test_los_ficheros_estan_en_el_repositorio(self):
        for p in self.por_salir:
            for a in p["archivos"] + ([p["portada"]] if p["tipo"] == "reel" else []):
                with self.subTest(a):
                    self.assertIn(a, self.ficheros)
                    self.assertRegex(a, r"^mp4/.+\.mp4$" if p["tipo"] == "reel" and a != p["portada"] else r"\.jpg$")

    def test_los_videos_cumplen_lo_que_pide_instagram(self):
        for p in self.por_salir:
            if p["tipo"] != "reel" or not (RAIZ / p["archivos"][0]).exists():
                continue
            with self.subTest(p["id"]):
                b = (RAIZ / p["archivos"][0]).read_bytes()
                self.assertLess(len(b), 100 * 2**20)  # el limite de GitHub; el de Instagram son 300 MB
                moov = b.index(b"moov")
                self.assertLess(moov, b.index(b"mdat"), "el indice (moov) va delante")
                self.assertIn(b"avc1", b[moov:b.index(b"mdat")])
                escala, dura = struct.unpack(">2I", b[b.index(b"mvhd") + 16:][:8])
                self.assertTrue(3 <= dura / escala <= 900, dura / escala)
                self.assertLess(len(b) * 8 / (dura / escala), 25e6)
                self.assertLess((RAIZ / p["portada"]).stat().st_size, 8 * 2**20)

    def test_cada_una_sale_entera_en_historias(self):
        for p in self.por_salir:
            if p["tipo"] == "reel":
                continue
            with self.subTest(p["id"]):
                self.assertEqual(len(p["historias"]), len(p["archivos"]))
                for a in p["historias"]:
                    self.assertIn(a, self.ficheros)
                    if (RAIZ / a).exists():
                        self.assertEqual(medidas(RAIZ / a), (1080, 1920))
                        self.assertLess((RAIZ / a).stat().st_size, 8 * 2**20)

    def test_sale_una_cada_dia_sin_huecos_durante_mas_de_un_ano(self):
        self.assertEqual(sorted({p["fecha"] for p in self.saldra}), self.dias)

    def test_ninguna_se_repite_antes_de_cuatro_semanas(self):
        ultima = {}
        for p in sorted([p for p in self.posts if p not in self.pendientes], key=lambda p: p["fecha"]) + self.saldra:
            pieza, dia = re.sub(r"(-siempre)?(@.*)?$", "", p["id"]), date.fromisoformat(p["fecha"])
            if not p.get("parada"):
                self.assertGreaterEqual((dia - ultima.get(pieza, date.min)).days, 28, f"{pieza} el {dia}")
                ultima[pieza] = dia

    def test_el_ciclo_son_semanas_enteras_y_no_repite_ninguna(self):
        ids = [p["id"] for p in self.ciclo["publicaciones"]]
        self.assertEqual(len(ids) % 7, 0)
        self.assertEqual(len(set(ids)), len(ids))

    def test_cada_dia_de_la_semana_tiene_su_hora(self):
        horas = {}
        for p in self.saldra:
            # Llevan hora propia: dos enseñan clases de esa tarde, y a las 21:00 del 31 de diciembre se está cenando.
            if p["id"] not in ("hoy-hay-clase", "soy-yo") and p["fecha"] not in PILOTO:
                horas.setdefault(p["dia_semana"], set()).add(p["hora"])
        self.assertEqual({d: len(h) for d, h in horas.items()}, dict.fromkeys(publicar.DIAS_ES, 1))

    def test_las_que_dicen_un_dia_salen_ese_dia(self):
        semana = {"un-martes": "martes", "la-lavadora": "domingo", "falta-uno": "lunes", "el-lunes-vuelvo": "lunes",
                  "se-busca": "lunes", "todo-lo-que-dijo": "lunes", "no-estaban": "lunes",
                  "catorce": "martes", "la-quitas": "martes"}
        fecha = {"seis-de-enero": "2027-01-06", "hoy-hay-clase": "2027-01-20", "que-viernes": "2027-01", "sois-siete": "2027-01-24",
                 "lo-del-mes": "2027-02", "siete-sergios": "2027-02", "soy-yo": "2027-03-08", "papa-quiero": "2027-03-19"}
        for p in self.saldra:
            pieza = p["id"].split("@")[0]
            with self.subTest(p["id"]):
                self.assertEqual(p["dia_semana"], semana.get(pieza, p["dia_semana"]))
                self.assertTrue(p["fecha"].startswith(fecha.get(pieza, "20")), p["fecha"])

    def test_lo_que_caduca_no_da_vueltas(self):
        caducan = {"seis-de-enero", "hoy-hay-clase", "que-viernes", "sois-siete", "lo-del-mes",
                   "siete-sergios", "soy-yo", "papa-quiero"}
        self.assertEqual(caducan & {p["id"] for p in self.ciclo["publicaciones"]}, set())


if __name__ == "__main__":
    unittest.main()
