# Plan: horas de publicación dinámicas (a partir de ~100 seguidores)

Estado a 30 de diciembre de 2026: **las horas ya se miden solas** (MANUAL.md §2 bis) y se han ajustado a mano una vez. Lo que no se ha
hecho es que el calendario se cambie solo: con 160 seguidores, entre la mejor hora y la segunda hay dos o tres personas de diferencia, y
no compensa. `medir_audiencia.py --leer` avisa cuando una hora se queda claramente atrás.

Lo de abajo es el plan original, del 7 de octubre.

## Por qué esperar

- Instagram solo sirve `online_followers` (a qué hora están conectados los seguidores) con 100+ seguidores.
- Con menos, el alcance por hora de publicación es ruido: una publicación al día no da muestra.
- Hasta entonces se mantienen las `HORAS` fijas de `automatizacion/generar_calendario.py`.

## Qué ya existe

- `automatizacion/medir_audiencia.py`: pide `online_followers` y el alcance, likes, guardados y compartidos de cada post de `registro.json`.
- `generar_calendario.py` produce `calendario.json` con las horas de la tabla `HORAS`.
- `publicar-instagram.yml` comprueba cada 15 minutos qué toca publicar según `calendario.json`; no hay que cambiarlo.

## Comprobación hecha (7 de octubre de 2026, run 37591845606)

Workflow `medir-audiencia.yml` (solo lectura, `workflow_dispatch`) con el token del secreto:

- `/{post_id}/insights` **responde**: dia-07 dio reach 33, likes 4, saved 0, shares 0. El permiso de insights por post existe en la vía «Instagram Login».
- `online_followers` **no dio error, pero devolvió datos vacíos**. Es lo esperado con menos de 100 seguidores. Que no haya error de permisos apunta a que el permiso está bien, pero no queda demostrado hasta que la cuenta llegue a 100 y salga el histograma.
- `IG_USER_ID` no está definido como secreto; el script usa `me` y funciona.

Cuando haya 100 seguidores, relanzar este workflow como primer paso. Si el histograma sale, seguir con los pasos de abajo; si da error de permisos, leer las horas a mano en la app (Perfil > Estadísticas) y actualizar `HORAS`.

**Cuidado:** el repo es público y los logs de Actions también. No imprimir el token; la salida de `medir_audiencia.py` solo lleva ids de post y cifras.

## Pasos cuando haya 100 seguidores

1. Workflow semanal (`medir-horas.yml`, también `workflow_dispatch`) que ejecuta `medir_audiencia.py` con el secreto.
2. Sacar las 2–3 mejores franjas por público a partir de `online_followers`. El alcance por hora de publicación queda como segunda señal.
3. Reescribir en `calendario.json` solo las publicaciones futuras (`fecha` posterior a hoy y sin entrada en `registro.json`).
4. Repartir las publicaciones entre las franjas buenas, no todas a la hora pico, para seguir comparando.
5. Commit automático del `calendario.json` nuevo. El workflow que publica lo recoge solo.

## Criterio de hecho

- Con la cuenta por encima de 100 seguidores, el workflow semanal deja un `calendario.json` con horas distintas de las fijas y sin tocar nada ya publicado.
- Las horas salen en Madrid, para que el cambio de hora no las mueva.
