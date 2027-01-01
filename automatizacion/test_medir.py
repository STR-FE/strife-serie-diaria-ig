"""Pruebas de medir_audiencia.py, con un Instagram de mentira que contesta como el de verdad."""
import contextlib, io, json, os, struct, tempfile, unittest, urllib.error, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import medir_audiencia as medir
from publicar import MADRID

AHORA = datetime(2026, 12, 30, 19, 40, tzinfo=MADRID)


def suelto(nombre, valor):
    return {"name": nombre, "period": "lifetime", "values": [{"value": valor}]}


def total(nombre, valor, claves=None, partes=()):
    t = {"value": valor}
    if claves:
        t["breakdowns"] = [{"dimension_keys": claves, "results": [{"dimension_values": list(k), "value": v} for k, v in partes]}]
    return {"name": nombre, "period": "day", "total_value": t}


VIDEO = {"id": "v1", "media_type": "VIDEO", "media_product_type": "REELS", "timestamp": "2026-12-29T21:46:09+0000",
         "permalink": "https://www.instagram.com/reel/v1/", "caption": "Papá, quiero hacer jiu-jitsu\n\n#bjj", "media_url": "https://cdn/v1.mp4",
         "insights": {"data": [suelto("reach", 159), suelto("views", 231), suelto("likes", 11), suelto("shares", 2), suelto("saved", 0),
                               suelto("comments", 0), suelto("total_interactions", 13), suelto("ig_reels_avg_watch_time", 15956),
                               suelto("ig_reels_video_view_total_time", 2568935), suelto("reels_skip_rate", 52.1)]}}
CARRUSEL = {"id": "c1", "media_type": "CAROUSEL_ALBUM", "media_product_type": "FEED", "timestamp": "2026-11-27T20:31:39+0000",
            "permalink": "https://www.instagram.com/p/c1/", "caption": "Solo lo que importa",
            "insights": {"data": [suelto("reach", 25), suelto("views", 66), suelto("likes", 3), suelto("follows", 1), suelto("profile_visits", 4)]}}
HISTORIA = {"id": "h1", "media_type": "IMAGE", "timestamp": "2026-12-29T21:28:48+0000", "permalink": "https://www.instagram.com/stories/strife.app/1",
            "datos": {"data": [suelto("reach", 48), suelto("views", 86), suelto("navigation", 24), suelto("shares", 2), suelto("replies", 0)]},
            "pasos": {"data": [total("navigation", 24, ["story_navigation_action_type"], [(["swipe_forward"], 2), (["tap_forward"], 14), (["tap_exit"], 8)])]}}


def mp4(version=0, segundos=68.707):
    """Lo justo de un vídeo para que diga lo que dura, como el que sirve Instagram."""
    if version == 0:
        cuerpo = struct.pack(">BxxxIIII", 0, 0, 0, 1000, round(segundos * 1000))
    else:
        cuerpo = struct.pack(">BxxxQQIQ", 1, 0, 0, 90000, round(segundos * 90000))
    return b"\0\0\0\x18ftypisom" + b"\0" * 12 + struct.pack(">I", len(cuerpo) + 8) + b"mvhd" + cuerpo + b"\0" * 80


class Respuesta(io.BytesIO):
    def __init__(self, cuerpo, cabeceras=None):
        super().__init__(cuerpo)
        self.headers = cabeceras or {}

    def __exit__(self, *_):
        self.close()


class ConInstagram(unittest.TestCase):
    def setUp(self):
        self.pedidas, self.bajados, self.uso, self.errores = [], [], 0, {}
        self.publicaciones, self.historias = [VIDEO, CARRUSEL], [HISTORIA]
        self.conexion = [("2026-12-28T08:00:00+0000", {"3": 58, "12": 70}), ("2026-12-29T08:00:00+0000", {})]
        for parche in (mock.patch.object(medir.urllib.request, "urlopen", self.red),
                       mock.patch.object(medir, "ahora", lambda: AHORA),
                       mock.patch.dict(os.environ, {"IG_ACCESS_TOKEN": "tok-secreto", "MEDIDAS_CLAVE": "una clave"})):
            parche.start()
            self.addCleanup(parche.stop)

    def red(self, peticion, timeout):
        url = peticion if isinstance(peticion, str) else peticion.full_url
        if url.startswith("https://cdn/"):
            self.bajados.append(url)
            return Respuesta(mp4())
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        ruta = u.path.split("/", 2)[2]
        self.pedidas.append((ruta, q))
        for trozo, (codigo, mensaje) in self.errores.items():
            if trozo in url:
                raise urllib.error.HTTPError(url, 400, "", {}, io.BytesIO(json.dumps({"error": {"code": codigo, "message": mensaje}}).encode()))
        return Respuesta(json.dumps(self.contesta(ruta, q)).encode(), {"x-app-usage": json.dumps({"call_volume": self.uso, "cpu_time": 0})})

    def contesta(self, ruta, q):
        if ruta == "me":
            return {"username": "strife.app", "followers_count": 160, "follows_count": 517, "media_count": 72}
        if ruta == "me/stories":
            return {"data": self.historias}
        if ruta == "me/media":
            desde = int(q.get("after", 0))
            hoja = self.publicaciones[desde:desde + int(q["limit"])]
            sigue = desde + int(q["limit"])
            cola = {"paging": {"cursors": {"after": str(sigue)}, "next": "https://…access_token=tok-secreto"}} if sigue < len(self.publicaciones) else {}
            return {"data": hoja, **cola}
        partes = {"follower_demographics": {"country": [(["ES"], 89), (["PK"], 16)], "city": [(["Torrevieja, Comunidad Valenciana"], 12)],
                                            "age,gender": [(["25-34", "M"], 42), (["25-34", "F"], 6), (["35-44", "U"], 15)]}}
        m, b = q["metric"], q.get("breakdown")
        if m == "follower_demographics":
            return {"data": [total(m, None, b.split(","), partes[m][b])]}
        if m == "online_followers":
            return {"data": [{"name": m, "period": "lifetime", "values": [{"value": v, "end_time": f} for f, v in self.conexion]}]}
        if m == "follows_and_unfollows":
            return {"data": [total(m, None, ["follow_type"], [(["FOLLOWER"], 15), (["NON_FOLLOWER"], 4)])]}
        if q.get("metric_type") != "total_value":
            return {"data": [{"name": n, "period": "day", "values": [{"value": v, "end_time": "2026-12-29T08:00:00+0000"}]} for n, v in (("reach", 160), ("follower_count", 3))]}
        if b == "media_product_type,follow_type":
            claves = b.split(",")
            return {"data": [total("reach", 228, claves, [(["REEL", "NON_FOLLOWER"], 139), (["REEL", "FOLLOWER"], 21), (["CAROUSEL_CONTAINER", "FOLLOWER"], 10)]),
                             total("views", 610, claves, [(["REEL", "NON_FOLLOWER"], 156), (["REEL", "FOLLOWER"], 55), (["REEL", "UNKNOWN"], 1), (["CAROUSEL_CONTAINER", "FOLLOWER"], 70)])]}
        return {"data": [total(n, 7) for n in m.split(",")]}


class Medir(ConInstagram):
    def test_un_video_dice_cuanto_se_ve_de_media_y_cuantos_se_van(self):
        v = medir.medir()["publicaciones"]["v1"]
        self.assertEqual((v["tipo"], v["fecha"]), ("vídeo", "2026-12-29T22:46"))
        self.assertEqual((v["datos"]["segundos_de_media"], v["datos"]["se_van_en_3_s"], v["duracion"]), (16.0, 52.1, 68.7))

    def test_un_carrusel_no_inventa_tiempo(self):
        c = medir.medir()["publicaciones"]["c1"]
        self.assertEqual(c["datos"], {"personas": 25, "vistas": 66, "me_gusta": 3, "seguidores_nuevos": 1, "visitas_al_perfil": 4})
        self.assertNotIn("duracion", c)

    def test_una_historia_dice_que_hace_la_gente(self):
        h = medir.medir()["historias"]["h1"]
        self.assertEqual(h["pasos"], {"adelante": 14, "atrás": 0, "a otra cuenta": 2, "salen": 8})
        self.assertEqual((h["datos"]["personas"], h["datos"]["vistas"]), (48, 86))

    def test_los_28_dias_son_28_dias(self):
        # Sin fechas, Instagram solo mira las últimas 24 horas.
        medir.medir()
        sumas = [q for r, q in self.pedidas if q.get("metric_type") == "total_value" and "demographics" not in q["metric"]]
        self.assertTrue(sumas)
        for q in sumas:
            self.assertEqual(int(q["until"]) - int(q["since"]), 28 * 86400)
            self.assertEqual(int(q["until"]), int(AHORA.timestamp()))

    def test_separa_a_quien_sigue_la_cuenta_de_quien_no(self):
        f = medir.medir()["cuenta"]["formatos"]
        self.assertEqual(f["vídeo"], {"personas": {"siguen": 21, "no siguen": 139}, "vistas": {"siguen": 55, "no siguen": 157}})
        self.assertEqual(f["carrusel"]["personas"], {"siguen": 10, "no siguen": 0})

    def test_altas_y_bajas(self):
        c = medir.medir()["cuenta"]
        self.assertEqual((c["seguidores"], c["altas"], c["bajas"]), (160, 15, 4))

    def test_quien_sigue_la_cuenta(self):
        p = medir.medir()["publico"]
        self.assertEqual(p["país"], {"ES": 89, "PK": 16})
        self.assertEqual(p["edad"], {"25-34": 48, "35-44": 15})
        self.assertEqual(p["sexo"], {"hombres": 42, "mujeres": 6, "sin decir": 15})

    def test_recorre_todas_las_hojas_sin_guardar_el_permiso(self):
        self.publicaciones = [{**CARRUSEL, "id": f"c{i}"} for i in range(72)]
        m = medir.medir()
        self.assertEqual(len(m["publicaciones"]), 72)
        self.assertNotIn("tok-secreto", json.dumps(m))

    def test_si_un_dato_falla_los_demas_llegan(self):
        self.errores = {"breakdown=country": (100, "Not enough users")}
        m = medir.medir()
        self.assertNotIn("país", m["publico"])
        self.assertIn("ciudad", m["publico"])
        self.assertEqual(m["fallos"], ["país: Not enough users"])

    def test_si_se_acerca_al_limite_se_para_que_hay_que_publicar(self):
        self.uso = 60
        m = medir.medir()
        self.assertEqual(len(self.pedidas), 1)
        self.assertIn("límite", m["fallos"][0])

    def test_si_instagram_corta_no_insiste(self):
        self.errores = {"insights": (4, "Application request limit reached")}
        m = medir.medir()
        self.assertEqual([r for r, _ in self.pedidas], ["me", "me/stories"])
        self.assertIn("Application request limit reached", m["fallos"][-1])

    def test_sin_permiso_lo_dice(self):
        self.errores = {"/me": (190, "Invalid OAuth access token")}
        with self.assertRaisesRegex(SystemExit, "Invalid OAuth"):
            medir.medir()


class Horas(ConInstagram):
    def test_se_pasan_a_hora_de_madrid(self):
        # Instagram da el día del Pacífico: end_time es cuando empieza, no cuando acaba.
        self.assertEqual(medir.medir()["horas"], {"2026-12-28": {"12": 58, "21": 70}})

    def test_en_las_semanas_en_que_el_cambio_de_hora_no_coincide(self):
        # Del 14 al 27 de marzo de 2027 hay ocho horas de diferencia, no nueve.
        self.conexion = [("2027-03-16T07:00:00+0000", {"12": 70})]
        self.assertEqual(medir.medir()["horas"], {"2027-03-16": {"20": 70}})

    def test_lo_de_la_madrugada_es_del_dia_siguiente(self):
        self.conexion = [("2026-12-28T08:00:00+0000", {"15": 40})]
        self.assertEqual(medir.medir()["horas"], {"2026-12-29": {"0": 40}})

    def test_la_mejor_hora_es_la_media_de_varias_semanas(self):
        # Un jueves suelto (Nochebuena) no decide por todos los jueves.
        horas = {"2026-12-24": {"12": 90, "21": 60}, "2026-12-17": {"12": 40, "21": 72}, "2026-12-10": {"12": 50, "21": 66}}
        self.assertEqual(medir.mejores_horas(horas)["jueves"][0], (21, 66))


class Duracion(unittest.TestCase):
    def test_lee_lo_que_dura(self):
        self.assertAlmostEqual(medir.duracion_mp4(mp4(0)), 68.707, 2)
        self.assertAlmostEqual(medir.duracion_mp4(mp4(1)), 68.707, 2)

    def test_si_no_lo_dice_no_se_inventa(self):
        self.assertIsNone(medir.duracion_mp4(b"\0" * 400))


class Historico(ConInstagram):
    def test_lo_que_caduca_en_instagram_se_queda(self):
        h = medir.sumar({}, medir.medir())
        self.historias = []
        h = medir.sumar(h, medir.medir())
        self.assertEqual(h["historias"]["h1"]["datos"]["personas"], 48)

    def test_de_cada_publicacion_solo_se_apunta_lo_que_cambia(self):
        h = medir.sumar({}, medir.medir())
        with mock.patch.object(medir, "ahora", lambda: AHORA + timedelta(days=1)):
            h = medir.sumar(h, medir.medir())
            self.assertEqual(list(h["publicaciones"]["v1"]["medidas"]), ["2026-12-30"])
            self.publicaciones = [{**VIDEO, "insights": {"data": [suelto("reach", 300)]}}]
            h = medir.sumar(h, medir.medir())
        self.assertEqual([m["personas"] for m in h["publicaciones"]["v1"]["medidas"].values()], [159, 300])
        self.assertIn("c1", h["publicaciones"])

    def test_lo_que_dura_un_video_se_mira_una_vez(self):
        h = medir.sumar({}, medir.medir())
        self.assertEqual(medir.sumar(h, medir.medir(h))["publicaciones"]["v1"]["duracion"], 68.7)
        self.assertEqual(self.bajados, ["https://cdn/v1.mp4"])

    def test_cada_una_lleva_el_nombre_con_que_se_publico(self):
        h = medir.sumar({}, medir.medir(), {"ultima-libreta": {"post_id": "c1", "historias": ["h0", "h1"]}})
        self.assertEqual(h["publicaciones"]["c1"]["nombre"], "ultima-libreta")
        self.assertEqual(h["historias"]["h1"]["nombre"], "ultima-libreta, imagen 2")

    def test_cuando_toca(self):
        registro = {"a": {"publicado_en": "2026-12-29T20:01:00+00:00", "historias": ["1"]}}  # caducan el 30 a las 21:01
        def toca(ultima, ahora):
            return medir.toca({"medido": ultima} if ultima else {}, registro, datetime.fromisoformat(ahora))
        self.assertTrue(toca(None, "2026-12-30T10:00:00+01:00"), "la primera vez")
        self.assertFalse(toca("2026-12-30T09:00:00+01:00", "2026-12-30T10:00:00+01:00"), "acaba de medir")
        self.assertTrue(toca("2026-12-30T09:00:00+01:00", "2026-12-30T19:45:00+01:00"), "van a caducar las historias")
        self.assertFalse(toca("2026-12-30T19:45:00+01:00", "2026-12-30T20:00:00+01:00"), "ya se midieron antes de caducar")
        self.assertFalse(toca("2026-12-30T09:00:00+01:00", "2026-12-30T21:15:00+01:00"), "ya han caducado")
        self.assertTrue(toca("2026-12-29T19:45:00+01:00", "2026-12-30T19:46:00+01:00"), "ha pasado un día")


class Informe(ConInstagram):
    def informe(self, **horario):
        with mock.patch.object(medir, "leer_posts", lambda desde, hasta: [
                {"fecha": f"{desde + timedelta(days=i)}", "hora": horario.get(medir.DIAS_ES[(desde + timedelta(days=i)).weekday()], "21:00")} for i in range(28)]):
            return medir.informe(medir.sumar({}, medir.medir()))

    def test_avisa_si_el_calendario_publica_a_mala_hora(self):
        # El lunes 28 hay 70 conectados a las 21:00 y 58 a las 12:00.
        self.assertNotIn("el calendario publica", self.informe(lunes="21:00"))
        self.assertIn("lunes     21:00 (70) · 12:00 (58)   <- el calendario publica a las 12:00 (58)", self.informe(lunes="12:00"))

    def test_una_hora_casi_igual_de_buena_no_molesta(self):
        self.conexion = [("2026-12-28T08:00:00+0000", {"12": 66, "13": 68})]
        self.assertNotIn("el calendario publica", self.informe(lunes="21:00"))

    def test_de_una_historia_se_lee_que_hace_la_gente(self):
        self.assertIn("48 personas · 86 vistas · 2 compartidos · 14 adelante, 0 atrás, 2 a otra cuenta, 8 salen", self.informe())

    def test_un_video_que_no_dice_lo_que_dura(self):
        self.publicaciones = [{k: v for k, v in VIDEO.items() if k != "media_url"}]
        self.assertIn("se ve 16,0 s de media · el 52 % se va antes de 3 s", self.informe())

    def test_con_lo_justo_tambien_se_lee(self):
        self.uso = 60
        self.assertIn("160 seguidores", self.informe())


class Guardar(ConInstagram):
    def setUp(self):
        super().setUp()
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.fichero = Path(carpeta.name) / "medidas.cif"

    def ejecutar(self, *argumentos):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            medir.main([*argumentos])
        return salida.getvalue()

    def test_el_registro_publico_no_lleva_cifras_ni_textos(self):
        salida = self.ejecutar("--guardar", str(self.fichero))
        self.assertIn("2 publicaciones", salida)
        for dato in ("159", "231", "16,0", "160", "Torrevieja", "jiu-jitsu", "tok-secreto"):
            self.assertNotIn(dato, salida)
        self.assertNotIn(b"Torrevieja", self.fichero.read_bytes())

    def test_lo_guardado_se_lee_sin_llamar_a_instagram(self):
        self.ejecutar("--guardar", str(self.fichero))
        self.pedidas.clear()
        salida = self.ejecutar("--leer", str(self.fichero))
        self.assertEqual(self.pedidas, [])
        self.assertIn("160 seguidores", salida)
        self.assertIn("se ve 16,0 s de 68,7 (23 %)", salida)
        self.assertIn("el 52 % se va antes de 3 s", salida)

    def test_no_mide_dos_veces_seguidas_salvo_que_se_pida(self):
        self.ejecutar("--guardar", str(self.fichero))
        antes, consultas = self.fichero.read_bytes(), len(self.pedidas)
        self.assertIn("no toca", self.ejecutar("--guardar", str(self.fichero)))
        self.assertEqual((self.fichero.read_bytes(), len(self.pedidas)), (antes, consultas))
        self.ejecutar("--guardar", str(self.fichero), "--ya")
        self.assertGreater(len(self.pedidas), consultas)

    def test_con_otra_clave_no_se_machaca_lo_guardado(self):
        self.ejecutar("--guardar", str(self.fichero))
        antes = self.fichero.read_bytes()
        with mock.patch.dict(os.environ, {"MEDIDAS_CLAVE": "otra"}), self.assertRaisesRegex(SystemExit, "clave"):
            self.ejecutar("--guardar", str(self.fichero), "--ya")
        self.assertEqual(self.fichero.read_bytes(), antes)

    def test_un_fallo_de_madrugada_avisa_sin_poner_la_ejecucion_en_rojo(self):
        # Corre cada cuarto de hora: en rojo, serían cien correos al día.
        self.errores = {"/me": (190, "Invalid OAuth access token")}
        self.assertIn("::warning::", self.ejecutar("--guardar", str(self.fichero)))
        self.assertFalse(self.fichero.exists())
        with self.assertRaises(SystemExit):
            self.ejecutar("--guardar", str(self.fichero), "--ya")


class SinDatosTodavia(unittest.TestCase):
    def test_una_historia_recien_subida_no_tira_la_medicion(self):
        self.assertEqual(medir.partes({"name": "navigation"}), [])


if __name__ == "__main__":
    unittest.main()
