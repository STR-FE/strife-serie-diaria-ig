"""Pruebas de publicar.py y del calendario. Sin red: cd automatizacion && python3 -m unittest"""
import contextlib, io, json, os, re, struct, sys, unittest
from collections import Counter
from datetime import datetime
from unittest import mock

import publicar
from generar_calendario import MAX_CARRUSEL, RAIZ, ficheros_del_repo
from publicar import MADRID, elegir_pendiente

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


REEL = {"id": "r", "fecha": "2027-01-10", "hora": "18:00", "dia_semana": "domingo", "audiencia": "alumno",
        "tipo": "reel", "archivos": ["mp4/r.mp4"], "portada": "mp4/r.jpg", "caption": "hola"}
CARRUSEL = {**REEL, "id": "c", "tipo": "carrusel", "archivos": ["jpg/c/01.jpg", "jpg/c/02.jpg"]}
MAIN = {"IG_ACCESS_TOKEN": "x", "IMAGE_BASE_URL": "https://ejemplo.org/base/", "GITHUB_ACTIONS": "true",
        "GITHUB_REF": "refs/heads/main"}
RAMA = {**MAIN, "GITHUB_REF": "refs/heads/otra"}


class ConInstagramFalso(unittest.TestCase):
    """Sustituye la red: guarda cada peticion y contesta lo que contestaria Instagram."""

    def setUp(self):
        self.peticiones, self.estados, self.en_instagram = [], [], []
        for p in (mock.patch.object(publicar.urllib.request, "urlopen", self.red),
                  mock.patch.object(publicar.time, "sleep"), mock.patch.object(publicar, "SOLO_PRUEBA", False),
                  contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)

    def red(self, peticion, timeout):
        datos = dict(publicar.urllib.parse.parse_qsl((peticion.data or b"").decode()))
        self.peticiones.append((peticion.get_method(), peticion.full_url.split("?")[0], datos))
        if peticion.full_url.split("?")[0].endswith("/media") and peticion.get_method() == "GET":
            return io.StringIO(json.dumps({"data": self.en_instagram}))
        if peticion.get_method() == "GET":
            return io.StringIO(json.dumps({"status_code": self.estados.pop(0) if self.estados else "FINISHED"}))
        return io.StringIO(json.dumps({"id": str(len(self.peticiones))}))

    def publicados(self):
        return [u for _, u, _ in self.peticiones if "media_publish" in u]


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
        self.en_instagram = [{"id": "7"}, {"id": "8", "caption": "hola \n"}]
        with mock.patch.dict(os.environ, MAIN):
            self.assertEqual(publicar.publicar(REEL), "8")
        self.assertEqual([m for m, _, _ in self.peticiones], ["GET"])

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
                             ["REELS", None, None, "CAROUSEL"])
            self.assertEqual(self.publicados(), [])
            guardar.assert_not_called()


class Calendario(unittest.TestCase):
    """Lo que queda por publicar en el calendario de verdad."""

    @classmethod
    def setUpClass(cls):
        cls.posts = json.loads(publicar.CALENDARIO.read_text(encoding="utf-8"))
        registro = publicar.cargar_registro()
        cls.pendientes = [p for p in cls.posts if p["id"] not in registro and not p.get("parada")]
        cls.ficheros = ficheros_del_repo()

    def test_ids_unicos_y_una_publicacion_al_dia(self):
        for campo in ("id", "orden", "fecha"):
            self.assertEqual([k for k, n in Counter(p[campo] for p in self.posts).items() if n > 1], [], campo)

    def test_ninguna_fecha_pasada(self):
        ahora = f"{datetime.now(MADRID):%Y-%m-%d %H:%M}"
        self.assertEqual([p["id"] for p in self.pendientes if f"{p['fecha']} {p['hora']}" <= ahora], [])

    def test_formato(self):
        for p in self.pendientes:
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
        for p in self.pendientes:
            for a in p["archivos"] + ([p["portada"]] if p["tipo"] == "reel" else []):
                with self.subTest(a):
                    self.assertIn(a, self.ficheros)
                    self.assertRegex(a, r"^mp4/.+\.mp4$" if p["tipo"] == "reel" and a != p["portada"] else r"\.jpg$")

    def test_los_videos_cumplen_lo_que_pide_instagram(self):
        for p in self.pendientes:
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


if __name__ == "__main__":
    unittest.main()
