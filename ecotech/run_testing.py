from pathlib import Path
import re
import statistics
import time
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:8000"
REPORTE_SALIDA = "reporte_testing.txt"


def descubrir_rutas_locales():
  """Busca rutas simples en archivos urls.py cercanos al script."""
  base_dir = Path(__file__).resolve().parent
  rutas_encontradas = ["/"]

  for url_file in base_dir.rglob("urls.py"):
    try:
      texto = url_file.read_text(encoding="utf-8", errors="ignore")
    except Exception:
      continue

    for match in re.findall(r"""(?:path|re_path)\(\s*["']([^"']*)["']""", texto):
      limpia = match.lstrip("^").rstrip("$")
      if "<" in limpia or "(" in limpia:
        continue
      ruta = "/" + limpia.lstrip("/")
      if ruta not in rutas_encontradas:
        rutas_encontradas.append(ruta)

  return rutas_encontradas[:10]


def request_http(method, path, data=None, token=None, timeout=5):
  url = f"{BASE_URL.rstrip('/')}/{path.lstrip('/')}"
  headers = {
      "Content-Type": "application/json",
      "Accept": "application/json, text/html, */*",
  }
  if token:
    headers["Authorization"] = f"Bearer {token}"

  body = data.encode("utf-8") if isinstance(data, str) else data
  req = urllib.request.Request(url, data=body, headers=headers, method=method)

  t0 = time.perf_counter()
  try:
    with urllib.request.urlopen(req, timeout=timeout) as resp:
      ms = (time.perf_counter() - t0) * 1000
      content = resp.read().decode("utf-8", errors="replace")
      return True, resp.status, content, dict(resp.headers), ms, None
  except urllib.error.HTTPError as e:
    ms = (time.perf_counter() - t0) * 1000
    content = e.read().decode("utf-8", errors="replace")
    return True, e.code, content, dict(e.headers), ms, None
  except urllib.error.URLError as e:
    ms = (time.perf_counter() - t0) * 1000
    return False, None, "", {}, ms, f"Sin conexión con {BASE_URL}: {e.reason}"
  except Exception as e:
    ms = (time.perf_counter() - t0) * 1000
    return False, None, "", {}, ms, f"Error inesperado: {e}"


def ejecutar_pruebas():
  lineas = []
  resumen = {"APROBADO": 0, "OBSERVACION": 0, "FALLIDO": 0}
  rutas = descubrir_rutas_locales()

  def registrar(caso, tipo, estado, detalle, ms=None):
    resumen[estado] = resumen.get(estado, 0) + 1
    t_txt = f" | {ms:.2f} ms" if ms is not None else ""
    linea = f"[{estado}] {caso} ({tipo}){t_txt} -> {detalle}"
    print(linea)
    lineas.append(linea)

  print(f"=== Ejecución #3 de testing contra {BASE_URL} ===")
  print(f"Rutas detectadas: {rutas}\n")
  lineas.append("Ejecución #3 (Regresión, Seguridad y Rendimiento)")
  lineas.append(f"URL base: {BASE_URL}")
  lineas.append(f"Rutas detectadas: {', '.join(rutas)}")
  lineas.append("-" * 65)

  # 0. Conectividad
  ok, status, _, _, ms, err = request_http("GET", "/")
  if not ok:
    registrar(
        "CP-CONEX-00",
        "Conectividad",
        "FALLIDO",
        f"{err}. Levanta el servidor en otra CMD antes de ejecutar.",
        ms,
    )
    guardar_reporte(lineas, resumen)
    return

  registrar(
      "CP-CONEX-00",
      "Conectividad",
      "APROBADO",
      f"Servidor activo (HTTP {status})",
      ms,
  )

  # 1. Pruebas funcionales en rutas detectadas
  for i, ruta in enumerate(rutas, start=1):
    ok, st, cuerpo, _, ms, err = request_http("GET", ruta)
    if not ok:
      registrar(f"CP-FUNC-{i:02d}", "Funcional", "FALLIDO", err, ms)
    elif st in (200, 201, 204):
      registrar(
          f"CP-FUNC-{i:02d}",
          "Funcional",
          "APROBADO",
          f"GET {ruta} respondió HTTP {st}",
          ms,
      )
    elif st in (301, 302):
      registrar(
          f"CP-FUNC-{i:02d}",
          "Funcional",
          "OBSERVACION",
          f"GET {ruta} redirigió (HTTP {st})",
          ms,
      )
    elif st == 403:
      registrar(
          f"CP-FUNC-{i:02d}",
          "Seguridad/Acceso",
          "APROBADO",
          f"GET {ruta} exigió autenticación/permisos (HTTP 403)",
          ms,
      )
    else:
      registrar(
          f"CP-FUNC-{i:02d}",
          "Funcional",
          "FALLIDO",
          f"GET {ruta} devolvió HTTP {st} | {cuerpo[:100]}",
          ms,
      )

  # 2. Seguridad (OWASP / ISO 27000): payload sospechoso y revisión de cabeceras/trazas
  payload_inyeccion = '{"usuario": "\' OR \'1\'=\'1", "clave": "<script>alert(1)</script>"}'
  ruta_objetivo = "/contacto/" if "/contacto/" in rutas else (
      rutas[1] if len(rutas) > 1 else "/"
  )
  ok, st, cuerpo, headers, ms, err = request_http(
      "POST", ruta_objetivo, data=payload_inyeccion
  )
  sin_traza = ("Traceback" not in cuerpo) and ("django.db" not in cuerpo)
  x_frame = headers.get("X-Frame-Options", "No presente")
  x_content_type = headers.get("X-Content-Type-Options", "No presente")

  if not ok:
    registrar("CP-SEG-01", "Seguridad", "FALLIDO", err, ms)
  elif st != 500 and sin_traza:
    registrar(
        "CP-SEG-01",
        "Seguridad",
        "APROBADO",
        f"POST {ruta_objetivo} -> HTTP {st} sin traza ni 500 | X-Frame-Options: {x_frame} | X-Content-Type-Options: {x_content_type}",
        ms,
    )
  else:
    registrar(
        "CP-SEG-01",
        "Seguridad",
        "FALLIDO",
        f"POST {ruta_objetivo} generó falla o expuso información (HTTP {st})",
        ms,
    )

  # 3. Rendimiento en ruta principal (20 req)
  tiempos = []
  fallos = 0
  for _ in range(20):
    ok, st, _, _, ms, _ = request_http("GET", "/")
    if ok and st < 500:
      tiempos.append(ms)
    else:
      fallos += 1

  if tiempos:
    prom = statistics.mean(tiempos)
    max_t = max(tiempos)
    estado_r = "APROBADO" if (prom < 1000 and fallos == 0) else "OBSERVACION"
    registrar(
        "CP-REND-01",
        "Rendimiento",
        estado_r,
        f"20 req a / -> Promedio: {prom:.2f} ms | Máx: {max_t:.2f} ms | Fallos: {fallos}",
        prom,
    )
  else:
    registrar(
        "CP-REND-01",
        "Rendimiento",
        "FALLIDO",
        "No se registraron respuestas válidas en la prueba de rendimiento",
    )

  # 4. Rendimiento y regresión en /informes/ (10 req)
  ruta_informes = "/informes/" if "/informes/" in rutas else "/"
  tiempos_inf = []
  fallos_inf = 0
  for _ in range(10):
    ok, st, _, _, ms, _ = request_http("GET", ruta_informes)
    if ok and st < 500:
      tiempos_inf.append(ms)
    else:
      fallos_inf += 1

  if tiempos_inf:
    prom_inf = statistics.mean(tiempos_inf)
    max_inf = max(tiempos_inf)
    estado_inf = "APROBADO" if (prom_inf < 1000 and fallos_inf == 0) else "OBSERVACION"
    registrar(
        "CP-REND-02",
        "Regresión / Rendimiento",
        estado_inf,
        f"10 req a {ruta_informes} -> Promedio: {prom_inf:.2f} ms | Máx: {max_inf:.2f} ms | Fallos: {fallos_inf}",
        prom_inf,
    )

  guardar_reporte(lineas, resumen)


def guardar_reporte(lineas, resumen):
  lineas.append("-" * 65)
  lineas.append(
      f"Total -> Aprobados: {resumen.get('APROBADO', 0)} | "
      f"Observaciones: {resumen.get('OBSERVACION', 0)} | "
      f"Fallidos: {resumen.get('FALLIDO', 0)}"
  )
  with open(REPORTE_SALIDA, "w", encoding="utf-8") as f:
    f.write("\n".join(lineas) + "\n")
  print(f"\nReporte guardado en: {REPORTE_SALIDA}")


if __name__ == "__main__":
  ejecutar_pruebas()