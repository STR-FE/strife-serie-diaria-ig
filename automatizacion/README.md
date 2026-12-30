# Publicación automática de STRIFE en Instagram

**En marcha.** GitHub lanza `publicar.py` cada 15 minutos y publica, de verdad, lo que toque según `calendario.json` en
`main` y, los días que ese deja libres, según `ciclo.json`, que da vueltas sin fin. Detrás de cada publicación pone sus
imágenes en historias. Cómo pararlo, cambiar algo o renovar el token: [MANUAL.md](../MANUAL.md).

- **Parar todo:** Actions › *Publicar serie diaria en Instagram* › **Disable workflow**.
- **Parar una:** `"parada": true,` en su entrada de `calendario.json` o de `ciclo.json`, en `main`.

| Archivo | Qué hace |
|---|---|
| `campana-falta-uno.json` | La campaña, del 30 de diciembre de 2026 al 14 de junio de 2027: fecha, hora, ficheros y texto. |
| `ciclo.json` | La rueda: desde el 23 de febrero de 2027, 49 publicaciones que se repiten cada siete semanas. |
| `generar_calendario.py` | Junta la serie anterior (`../pies-de-foto.txt`) y la campaña en `calendario.json`, y lo valida. |
| `calendario.json` | Todo lo que hay que publicar y lo ya publicado. |
| `publicar.py` | Publica el que toca. `--dry-run` no llama a Instagram; `--prueba --id a,b` crea los contenedores y no publica. |
| `registro.json` | Lo ya publicado, para no repetirlo. Lo escribe el flujo. |
| `test_publicar.py` | Pruebas sin red: `python3 -m unittest` (en Windows hace falta `pip install tzdata`). |
| `medir_audiencia.py` | Todo lo que da la API sobre publicaciones, vídeos, historias, público y horas. `--leer` enseña lo último guardado (rama `medidas`, cifrado). Ver MANUAL.md §2 bis. |
| `test_medir.py` | Las pruebas del medidor, también sin red. |
| `refrescar_token.py` | Renueva el token a mano. |

## Lo que pide Instagram

- Usa la «Instagram API con Instagram Login» (`graph.instagram.com`): no hace falta página de Facebook. Permisos:
  `instagram_business_basic` e `instagram_business_content_publish`.
- Secretos del repositorio: `IG_USER_ID`, `IG_ACCESS_TOKEN` e `IMAGE_BASE_URL`. No se pegan en ningún otro sitio.
- Instagram descarga los ficheros de una dirección pública: por eso están en este repositorio.
- **Imágenes:** solo JPEG. En un carrusel se recortan a la proporción de la primera; 20 como mucho.
- **Vídeos (reels):** MP4 con H.264, sonido AAC si lo lleva, el índice (`moov`) al principio y sin listas de edición, de 23 a
  60 imágenes por segundo, de 3 segundos a 15 minutos y 300 MB como mucho (GitHub no admite más de 100). La portada, JPEG de
  hasta 8 MB. No se puede poner música de la biblioteca de Instagram.
- **Historias:** JPEG de 1080 × 1920, de una en una, solo en cuentas de empresa. Sin enlace, encuesta ni música: la API no
  lo permite. Instagram tapa unos 250 píxeles por arriba y otros tantos por abajo.
- **Texto:** 2.200 caracteres y 30 etiquetas como mucho.
- Un contenedor sin publicar caduca a las 24 horas.
