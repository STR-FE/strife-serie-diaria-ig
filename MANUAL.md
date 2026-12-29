# Manual de la serie diaria

Cómo funciona la publicación automática y qué tocar para cambiar cada cosa.

> **▶ EN MARCHA.** Publica solo y de verdad. La primera serie (53 publicaciones) terminó el 27 de noviembre de 2026.
> Ahora sale la campaña **«Falta uno»**: una al día desde el 4 de enero de 2027 hasta el 19 de febrero, y tres más
> en su fecha (8 de marzo, 19 de marzo y 14 de junio).
>
> **Los cinco vídeos están parados** desde el 29 de diciembre de 2026: siguen en el calendario, pero no salen. Sus días
> (10, 14, 17 y 26 de enero y 1 de febrero) quedan sin publicación. El de las ratas, `mp4/video-ratas.mp4`, es aquí una
> versión anterior: si algún día se reanuda, antes hay que traer la última (`python a-repositorio.py --con-ratas`, en
> `strife-portada-boceto/instagram/`).

## Parar

- **La serie entera:** pestaña **Actions** › *Publicar serie diaria en Instagram* › **Disable workflow**. Para seguir,
  *Enable workflow*. Ojo: al reactivarla salen las atrasadas, de una en una cada pocos minutos.
- **Una publicación:** en `automatizacion/calendario.json`, en `main`, añade `"parada": true,` debajo de su `"id"`.
  Para que salga, cámbiale antes la fecha en `campana-falta-uno.json` si ya ha pasado (en cuanto se quita la marca, una
  fecha pasada sale al momento), regenera y quita la marca.
- **Una ya publicada** se borra desde Instagram. Aquí no hace falta tocar nada: no se repite.

Una entrada con la fecha pasada que llega a `main` **sale al momento**. Y si una publicación falla, la siguiente espera
detrás: se arregla o se para.

## 1. La cadena

| Pieza | Qué hace |
|---|---|
| `automatizacion/campana-falta-uno.json` | **La campaña de ahora.** Fecha, hora, ficheros y texto de cada publicación. Las imágenes están en `jpg/<id>/` y los vídeos, con su portada, en `mp4/`. |
| `pies-de-foto.txt` | La serie anterior. El texto de los 29 posts (`DÍA N`) y de los 21 carruseles (`CARRUSEL`, con su `Id:`). |
| `automatizacion/generar_calendario.py` | **El que ordena.** Junta la serie anterior (`ORDEN` y `HORAS`) y la campaña. No toca lo ya publicado ni lo parado. |
| `automatizacion/calendario.json` | **El plan.** Fecha, hora, imágenes y texto de cada publicación. No se edita a mano, salvo para parar una publicación: se regenera. |
| `automatizacion/publicar.py` | **El que publica.** Si hay post, ya es su hora y no consta en el registro, lo publica. Imagen, carrusel o vídeo (reel, que sale también en el perfil). |
| `automatizacion/registro.json` | **La memoria.** Lo ya publicado, para no repetirlo nunca. Lo escribe el workflow. Y si no llegara a guardarse, `publicar.py` mira antes en Instagram si el texto ya está publicado. |
| `.github/workflows/publicar-instagram.yml` | **El despertador.** Corre en GitHub cada 15 minutos; no depende de ningún ordenador. |
| `.github/workflows/renovar-token.yml` | **El token.** Los días 1 y 20 comprueba que el token se puede renovar (ver §5). |

## 2. Las horas

La hora de cada publicación está en `calendario.json` (campo `hora`, Europe/Madrid) y **sí manda**: el workflow
despierta cada 15 minutos y `publicar.py` solo publica cuando llega esa hora. El cambio de hora de octubre y marzo
no la mueve. GitHub retrasa y se salta muchas ejecuciones del cron (hay días con solo 3 o 4), así que un post
puede salir tarde: `publicar.py` publica siempre el más antiguo que ya pasó su hora y no está en el registro, uno por
ejecución, aunque sea al día siguiente. Ninguno se pierde.

La campaña «Falta uno» sale a la hora con más seguidores conectados, leída el 29 de diciembre de 2026 en el panel de
Instagram (Panel para profesionales › Estadísticas › «Momentos de más actividad»), con 198 seguidores:

| L, M, X, V | Jueves | Sábado y domingo |
|---|---|---|
| 21:00 | 12:00 | 18:00 |

Cuatro llevan hora propia por lo que enseñan: `hoy-hay-clase` y `soy-yo`, a las 12:00; `video-profe` y `tu-profe`, a las
21:00. La API (`medir_audiencia.py`) sigue devolviendo vacía la hora de conexión: para revisarlas, mira el panel. Las horas
de la serie anterior están en `HORAS`, en `generar_calendario.py`.

## 3. El orden de la serie anterior

Primero qué es y cómo se entra; luego el día a día (clases y asistencia), el dinero, el atleta (sparring, cuerpo,
ranking, perfil), el coach (parte y seguimiento) y la gestión fina (miembros, permisos, ajustes). Un post suelto
presenta una idea y la guía de al lado la enseña paso a paso. Los cierres de marca caen en domingo.

## 4. Qué puedes cambiar

| Qué | Dónde | Cómo |
|---|---|---|
| Fecha, hora o texto de la campaña | `campana-falta-uno.json` | cambiar el campo y regenerar |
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
| probar de verdad con Instagram, sin publicar | Actions › *Run workflow* › la rama, `id` (varios, separados por comas) y `prueba` marcado |
| publicar uno a mano, ya | Actions › *Run workflow* en `main` › `id` y `dry_run` desmarcado |

El modo prueba pasa las pruebas, crea los contenedores en Instagram con los ficheros de esa rama, espera a que estén listos y
ahí se queda; caducan solos a las 24 horas. Desde una rama que no sea `main` no se puede publicar. De tres en tres como mucho:
Instagram limita las consultas por hora y, si salta «Application request limit reached», hay que esperar una hora. Publicando
una al día no pasa.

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
