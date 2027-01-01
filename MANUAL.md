# Manual de la serie diaria

Cómo funciona la publicación automática y qué tocar para cambiar cada cosa.

> **▶ EN MARCHA.** Publica solo y de verdad, **una al día, sin huecos y sin fin**, y cada publicación sale también
> entera **en historias**, justo detrás. La primera serie (53 publicaciones) terminó el 27 de noviembre de 2026.
>
> El 30 y el 31 de diciembre de 2026 son una **prueba piloto**, con tres publicaciones al día para compararlas. La campaña a una
> al día empieza el 1 de enero.
>
> Ahora va la campaña **«Falta uno»**: desde el 30 de diciembre de 2026 hasta el 22 de febrero de 2027, cada una en su día
> (`calendario.json`). Desde el 21 de febrero, **la rueda** (`ciclo.json`): 56 publicaciones que dan vueltas en el mismo
> orden. Son ocho semanas justas, así que cada una cae siempre en el mismo día de la semana. Dos más tienen su fecha,
> y ese día mandan sobre la rueda: 8 y 19 de marzo.
>
> **Los cinco vídeos están parados** desde el 29 de diciembre de 2026 y ya no están en el calendario; los ficheros siguen en
> `mp4/`. El de las ratas, `mp4/video-ratas.mp4`, es aquí una versión anterior: la buena es
> `strife-portada-boceto/instagram/videos/ratas.mp4`.

## Parar

- **La serie entera:** pestaña **Actions** › *Publicar serie diaria en Instagram* › **Disable workflow**. Para seguir,
  *Enable workflow*. Ojo: al reactivarla salen las atrasadas del calendario, de una en una cada pocos minutos. De la rueda solo
  sale, como mucho, la de ayer.
- **Las historias:** quita `"historias"` de las publicaciones que no las quieras (`calendario.json` y `ciclo.json`). El post sale igual.
- **Una publicación:** en `automatizacion/calendario.json`, en `main`, añade `"parada": true,` debajo de su `"id"`.
  Para que salga, cámbiale antes la fecha en `campana-falta-uno.json` si ya ha pasado (en cuanto se quita la marca, una
  fecha pasada sale al momento), regenera y quita la marca. Desde el 21 de febrero, ese día lo ocupa la rueda.
- **Una de la rueda:** lo mismo en `ciclo.json`: su día se queda vacío y las demás siguen en el suyo. No la borres de la
  lista: las de detrás se correrían un día, y «La lavadora» dice «hoy es domingo». Se puede cambiar por otra en su sitio.
- **Una ya publicada** se borra desde Instagram. Aquí no hace falta tocar nada: no se repite.

Una entrada con la fecha pasada que llega a `main` **sale al momento**. Y si una publicación falla, la siguiente espera
detrás: se arregla o se para.

## 1. La cadena

| Pieza | Qué hace |
|---|---|
| `automatizacion/campana-falta-uno.json` | **La campaña de ahora.** Fecha, hora, ficheros y texto de cada publicación. Las imágenes están en `jpg/<id>/`, y las de las historias, en vertical, en `historias/<id>/`. |
| `automatizacion/ciclo.json` | **La rueda.** Desde qué día (`desde`) y qué publicaciones, en orden. El día que el calendario tiene algo, la rueda lo cede y sigue. En el registro, cada vuelta se apunta con su fecha: `falta-uno@2027-02-15`. |
| `pies-de-foto.txt` | La serie anterior. El texto de los 29 posts (`DÍA N`) y de los 21 carruseles (`CARRUSEL`, con su `Id:`). |
| `automatizacion/generar_calendario.py` | **El que ordena.** Junta la serie anterior (`ORDEN` y `HORAS`) y la campaña. No toca lo ya publicado ni lo parado. |
| `automatizacion/calendario.json` | **El plan.** Fecha, hora, imágenes y texto de cada publicación. No se edita a mano, salvo para parar una publicación: se regenera. |
| `automatizacion/publicar.py` | **El que publica.** Si hay post, ya es su hora y no consta en el registro, lo publica: imagen, carrusel o vídeo (reel, que sale también en el perfil). Detrás pone sus imágenes en historias, en orden. Si alguna falla, sale un aviso en Actions y lo reintenta en las ejecuciones de las tres horas siguientes. |
| `automatizacion/registro.json` | **La memoria.** Lo ya publicado, para no repetirlo nunca. Lo escribe el workflow. Y si no llegara a guardarse, `publicar.py` mira antes en Instagram si el texto ya está publicado. |
| `.github/workflows/publicar-instagram.yml` | **El despertador.** Corre en GitHub cada 15 minutos; no depende de ningún ordenador. |
| `automatizacion/medir_audiencia.py` | **El que mide.** Se trae por la API todo lo que da Instagram: personas, vistas, guardados y compartidos de cada publicación; en los vídeos, cuánto se ven y cuántos se van antes de tres segundos; las historias; quién sigue la cuenta y a qué hora se conecta (ver §2 bis). |
| `.github/workflows/medir-audiencia.yml` | **Cuándo mide.** Una vez al día, detrás del que publica, y otra justo antes de que caduquen las historias. No toca nada de lo que se publica. |
| `.github/workflows/renovar-token.yml` | **El token.** Los días 1 y 20 comprueba que el token se puede renovar (ver §5). |

## 2. Las horas

La hora de cada publicación está en `calendario.json` (campo `hora`, Europe/Madrid) y **sí manda**: el workflow
despierta cada 15 minutos y `publicar.py` solo publica cuando llega esa hora. El cambio de hora de octubre y marzo
no la mueve. GitHub retrasa y se salta muchas ejecuciones del cron (hay días con solo 3 o 4), así que un post
puede salir tarde: `publicar.py` publica siempre el más antiguo que ya pasó su hora y no está en el registro, uno por
ejecución, aunque sea al día siguiente. Ninguno se pierde.

La campaña «Falta uno» y la rueda salen a la hora con más seguidores conectados: media de cuatro semanas leída por la API el 30 de
diciembre de 2026, con 160 seguidores.

| De lunes a viernes | Sábado | Domingo |
|---|---|---|
| 21:00 | 18:00 | 19:00 |

Tres llevan hora propia, a las 12:00: `hoy-hay-clase` y `soy-yo`, por lo que enseñan, y la del 31 de diciembre, porque a las 21:00 es la
cena de Nochevieja. Las horas se cambian en `publicaciones.mjs` (`HORA`), y las de la serie anterior, en `HORAS`, en `generar_calendario.py`.

## 2 bis. Los datos

```bash
python automatizacion/medir_audiencia.py --leer
```

Enseña lo último que se ha medido y marca el día en que el calendario publica a una hora floja. Hace falta la clave, que está en
`~/.config/roll_lab/instagram-medidas.clave`, y en Windows, `python -m pip install tzdata` una vez.

- Este repositorio es público, y las cifras de la cuenta no. Por eso se guardan cifradas en la rama `medidas` y el registro de Actions no
  las enseña. La misma clave está en el secreto `MEDIDAS_CLAVE`; si se pierde, se pierde lo guardado.
- Medir ahora mismo: Actions › «Medir audiencia» › Run workflow.
- Instagram no da el tiempo de visualización de los carruseles ni de las historias, solo el de los vídeos. Tampoco dice qué imagen de un
  carrusel se ve más ni por qué etiqueta llegó alguien.
- Los datos de una historia desaparecen a las 24 horas: lo que no se mida antes no se recupera.
- `online_followers` empieza a contar a medianoche de California: el guion ya lo pasa a la hora de Madrid.

## 3. El orden de la serie anterior

Primero qué es y cómo se entra; luego el día a día (clases y asistencia), el dinero, el atleta (sparring, cuerpo,
ranking, perfil), el coach (parte y seguimiento) y la gestión fina (miembros, permisos, ajustes). Un post suelto
presenta una idea y la guía de al lado la enseña paso a paso. Los cierres de marca caen en domingo.

## 4. Qué puedes cambiar

| Qué | Dónde | Cómo |
|---|---|---|
| Imágenes, orden, fechas o textos de la campaña y de la rueda | `strife-portada-boceto/instagram/` | `publicaciones.mjs` (y `campana.mjs` e `historias.py` si cambia una imagen); luego `python a-repositorio.py`, que lo trae todo aquí y regenera |
| Un retoque rápido de fecha, hora o texto | `campana-falta-uno.json` o `ciclo.json` | cambiar el campo y regenerar. Hay que cambiarlo también en `publicaciones.mjs` o se perderá al traerla de nuevo |
| Orden o público de la serie anterior | `ORDEN` en `generar_calendario.py` | mover filas |
| Horas de la serie anterior | `HORAS` en `generar_calendario.py` | una lista de 7 por público |
| Textos de la serie anterior | `pies-de-foto.txt` | respeta `Pie:`, `Tags:` e `Id:` |

**Regla:** cambies lo que cambies, regenera (`python3 automatizacion/generar_calendario.py`), pasa las
pruebas (`cd automatizacion && python3 -m unittest`) y sube a `main`. Quien publica es
GitHub: lo que no está subido no existe. Lo ya publicado no se repite aunque cambie el orden (va por `id`).

## 5. El token

Dura 60 días y se renueva solo los días 1 y 20 de cada mes: el 20 de diciembre de 2026 quedó hasta el **18 de febrero de
2027**. Mira que *Renovar token de Instagram* salga en verde. Para guardar uno nuevo a mano sin que salga en claro:

```bash
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out tok.key
gh workflow run renovar-token.yml -R STR-FE/strife-serie-diaria-ig -f clave_publica="$(openssl pkey -in tok.key -pubout | base64 | tr -d '\n')"
# del log, el bloque entre TOKEN_CIFRADO_INICIO y TOKEN_CIFRADO_FIN, en cifrado.b64:
base64 -d -i cifrado.b64 | openssl pkeyutl -decrypt -inkey tok.key -pkeyopt rsa_padding_mode:oaep \
  | gh secret set IG_ACCESS_TOKEN -R STR-FE/strife-serie-diaria-ig
rm tok.key cifrado.b64
```

Generar o renovar un token no invalida el anterior. Para matar uno filtrado hay que revocar el acceso de la app en
[instagram.com/accounts/manage_access](https://instagram.com/accounts/manage_access). Nunca lo pegues en un chat,
un correo o un commit.

## 6. Probar sin publicar

| Quiero… | Dónde |
|---|---|
| ver qué saldría hoy | `cd automatizacion && python3 publicar.py --dry-run` |
| ver un post concreto | `python3 publicar.py --id guia-clases --dry-run` |
| ver qué saldrá un día de la rueda | `python3 publicar.py --fecha 2027-04-23 --dry-run` |
| probar de verdad con Instagram, sin publicar | Actions › *Run workflow* › la rama, `id` (varios, separados por comas) y `prueba` marcado |
| probar una de la rueda | igual, con su fecha en el `id`: `papa-quiero-siempre@2027-04-23` |
| publicar uno a mano, ya | Actions › *Run workflow* en `main` › `id` y `dry_run` desmarcado |

El modo prueba pasa las pruebas, crea los contenedores en Instagram (los del post y los de sus historias) con los ficheros de esa
rama, espera a que estén listos y ahí se queda; caducan solos a las 24 horas. Desde una rama que no sea `main` no se puede publicar. De tres en tres como mucho:
Instagram limita las consultas por hora y, si salta «Application request limit reached», hay que esperar una hora. Publicando
una al día no pasa.

Como la rueda no se acaba, si cambia el precio o una pantalla de la app que sale en ella, hay que rehacer esa imagen.

## 7. Las imágenes de la serie anterior

Todas salen de capturas reales de la app 1.4.1 en **Villalba Fighting Co.** con alumnos ficticios; nada de JGS. La
excepción es `guia-lista-foto` (app 1.5.4): la foto de grupo que se analiza es de una clase de JGS, elegida por Jaime; los
nombres que se ponen a cada cara son los alumnos ficticios de Villalba, cada uno acorde con la cara. Las caras reales se
sustituyen por caras alteradas: tras `guia_diseno.py`, `build/guia_lista_foto_caras.py` pega en las fotos 05, 06 y 08 las
caras de `build/diseno/guia-lista-foto/mod/08 mod.jpeg` y usa `mod/04 mod.jpeg` como la 04.
Las capturas originales están en el repo privado `strife-marketing` (`reel/mi-4`, `reel/mi-5` y `serie-v2/`, con
su `capturas.md`). Instagram solo acepta JPEG: lo que se publica está en `jpg/`.

| Qué | Generador | Sale en |
|---|---|---|
| 25 posts con móvil | `build/serie_v2.py` | raíz y `jpg/` |
| 4 cierres y las guías del alumno y del centro | `build/guias_cierres_v2.py` | `guia-alumno/`, `guia-club/` y `jpg/` |
| 19 guías por caso de uso (diseño B) | `build/guia_diseno.py <guia.json> B` | `build/diseno/<guia>/B/`; luego a `jpg/<guia>/` |

Los JSON de las 19 guías están en `strife-marketing/serie-v2/guias/`. Tras cambiar una guía hay que volver a pasar
sus PNG a `jpg/<guia>/` y subir.
