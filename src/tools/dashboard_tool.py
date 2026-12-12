"""Presentación del plan de despacho en el mapa de Zhack."""

from html import escape
from json import dumps

from branca.element import Element, MacroElement, Template

from src.config import hhmm


_ESTILOS = """
<style>
body:has(.lg-shell) { margin: 0; background: #f3f6f4; }
.lg-shell, .lg-shell * { box-sizing: border-box; }
.lg-shell {
    --ink: #15342b;
    --subtle: #4a655a;
    --line: #d9e6de;
    --green: #125b45;
    width: min(1250px, calc(100% - 36px));
    margin: 18px auto;
    color: var(--ink);
    font: 14px/1.5 "Segoe UI", system-ui, sans-serif;
}
.lg-shell h1, .lg-shell h2, .lg-shell p { margin: 0; color: inherit; }
.lg-shell h1 { font: 700 clamp(23px, 3vw, 33px)/1.12 "Segoe UI", system-ui, sans-serif; }
.lg-shell .lg-brand { color: var(--green); font-weight: 700; margin-bottom: 2px; }
.lg-shell .lg-contexto { color: var(--subtle); margin-top: 4px; }
.lg-shell .lg-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 12px 20px; margin-bottom: 14px; }
.lg-shell .lg-totales {
    display: flex; flex-wrap: wrap; gap: 8px 0; margin: 0;
    background: #fff; border: 1px solid var(--line); border-radius: 12px;
    padding: 8px 0;
}
.lg-shell .lg-totales div { padding: 0 12px; }
.lg-shell .lg-totales div + div { border-left: 1px solid var(--line); }
.lg-shell .lg-totales dt { color: var(--subtle); font-size: 12px; font-weight: 500; }
.lg-shell .lg-totales dd { margin: 0; font-size: 15px; font-weight: 700; white-space: nowrap; }
.lg-shell .lg-mapcard {
    background: #fff; border: 1px solid var(--line); border-radius: 16px; overflow: hidden;
    box-shadow: 0 2px 10px rgb(21 52 43 / 5%);
}
.lg-shell .lg-toolbar {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 8px 14px; padding: 10px 13px; border-bottom: 1px solid var(--line);
}
.lg-shell .lg-map-label { display: flex; align-items: center; flex-wrap: wrap; gap: 3px 11px; }
.lg-shell .lg-map-label h2, .lg-shell .lg-panel-title h2 { font: 700 16px/1.3 "Segoe UI", system-ui, sans-serif; }
.lg-shell .lg-map-label p { color: var(--subtle); font-size: 13px; }
.lg-shell .lg-acciones { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; }
.lg-shell .lg-filtro { display: inline-flex; align-items: center; gap: 6px; color: var(--subtle); }
.lg-shell .lg-filtro select {
    font: inherit; padding: 6px 8px; color: var(--ink); background: #fff;
    border: 1px solid #9fbdad; border-radius: 8px;
}
.lg-shell .lg-camion { display: block; margin: 10px 0 5px; }
.lg-shell .lg-viaje-metricas { margin: 0 0 8px; color: var(--subtle); }
.lg-shell .lg-leyenda { margin: 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 5px 10px; color: var(--subtle); font-size: 12px; }
.lg-shell .lg-leyenda li { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.lg-shell .lg-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; flex: none; background: var(--trip-color); }
.lg-shell .lg-toggle, .lg-shell .lg-close {
    font: inherit; font-weight: 650; cursor: pointer;
    color: var(--green); background: #f3faf6; border: 1px solid #9fbdad;
    border-radius: 9px; padding: 7px 11px; min-height: 36px;
}
.lg-shell .lg-toggle:hover, .lg-shell .lg-close:hover { background: #e3f1e9; }
.lg-shell button:focus-visible, .lg-shell summary:focus-visible { outline: 2px solid #197556; outline-offset: 2px; }
.lg-shell .lg-workspace { display: grid; grid-template-columns: minmax(0,1fr); --lg-map-height: clamp(370px, 65vh, 690px); }
.lg-shell .lg-workspace[data-open="true"] { grid-template-columns: minmax(0,1fr) minmax(275px, 305px); }
.lg-shell .lg-map { min-width: 0; min-height: 0; }
#__MAP_ID__ {
    position: relative !important; inset: auto !important;
    width: min(1250px, calc(100% - 36px)) !important;
    height: clamp(370px, 65vh, 690px) !important; margin: 0 auto;
}
#lg-map-slot > #__MAP_ID__ { width: 100% !important; height: var(--lg-map-height) !important; }
#lg-map-slot .leaflet-tile-pane { filter: saturate(.72) brightness(1.025); }
.lg-shell .lg-panel {
    border-left: 1px solid var(--line); padding: 12px;
    overflow: auto; max-height: var(--lg-map-height); background: #fbfdfb; min-width: 0;
}
.lg-shell [hidden] { display: none !important; }
.lg-shell .lg-panel-title { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 0 0 10px; }
.lg-shell .lg-close { padding: 4px 8px; min-height: 34px; font-size: 13px; }
.lg-shell .lg-trip { border-top: 1px solid var(--line); }
.lg-shell .lg-trip summary { display: flex; align-items: center; gap: 8px; padding: 9px 1px; cursor: pointer; list-style: none; }
.lg-shell .lg-trip summary::-webkit-details-marker { display: none; }
.lg-shell .lg-trip summary::after { content: "+"; font-weight: 700; color: var(--green); margin-left: auto; }
.lg-shell .lg-trip[open] summary::after { content: "−"; }
.lg-shell .lg-trip small { color: var(--subtle); font-size: 12px; }
.lg-shell .lg-stops { list-style: none; margin: 0 0 10px; padding: 0; }
.lg-shell .lg-stops li { display: grid; grid-template-columns: 24px minmax(0,1fr) auto; gap: 7px; align-items: start; padding: 4px 0 6px; }
.lg-shell .lg-stopid { display: grid; place-items: center; background: #e7f0eb; color: #1c5140; border-radius: 50%; width: 22px; height: 22px; font-size: 12px; font-weight: 700; }
.lg-shell .lg-stop-name { display: block; overflow-wrap: anywhere; }
.lg-shell .lg-stops time { color: var(--ink); font-size: 13px; font-variant-numeric: tabular-nums; padding-top: 1px; }
.lg-shell .lg-urgente { color: #7e450f; font-weight: 700; }
.lg-shell .lg-alertas { margin: 0 0 10px; padding: 5px 10px; background: #fff6e5; border: 1px solid #e5cb97; border-radius: 9px; color: #6c3e13; }
.lg-shell .lg-alertas summary { cursor: pointer; font-weight: 650; }
.lg-shell .lg-alertas ul { padding-left: 19px; margin: 4px 0 1px; }
@media (max-width: 740px) {
    .lg-shell { width: calc(100% - 22px); margin: 10px auto; }
    .lg-shell .lg-workspace { --lg-map-height: clamp(300px, 60vh, 480px); }
    .lg-shell .lg-workspace[data-open="true"] { grid-template-columns: minmax(0,1fr); }
    .lg-shell .lg-panel { grid-row: 1; border-left: 0; border-bottom: 1px solid var(--line); max-height: min(44vh, 380px); }
}
</style>
"""

_SCRIPT = """
{% macro script(this, kwargs) %}
(() => {
    const mapa = __MAP_ID__;
    const slot = document.getElementById("lg-map-slot");
    const panel = document.getElementById("lg-itinerario");
    const accion = document.getElementById("lg-itinerario-toggle");
    const cerrar = document.getElementById("lg-itinerario-close");
    const layout = document.getElementById("lg-workspace");
    const resize = () => mapa.invalidateSize({debounceMoveend: true});
    slot.append(mapa.getContainer());

    function toggle(visible) {
        panel.hidden = !visible;
        layout.dataset.open = String(visible);
        accion.setAttribute("aria-expanded", String(visible));
        accion.textContent = visible ? "Ocultar itinerario" : "Ver itinerario";
        requestAnimationFrame(resize);
    }

    accion.addEventListener("click", () => toggle(panel.hidden));
    cerrar.addEventListener("click", () => {
        toggle(false);
        accion.focus();
    });
    panel.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape") cerrar.click();
    });
    const filtro = document.getElementById("lg-filtro-camion");
    if (filtro) {
        const capas = __CAPAS__;
        filtro.addEventListener("change", () => {
            const codigo = filtro.value;
            Object.entries(capas).forEach(([camion, nombre]) => {
                const capa = window[nombre];
                if (!codigo || codigo === camion) mapa.addLayer(capa);
                else mapa.removeLayer(capa);
            });
            document.querySelectorAll(".lg-shell [data-camion]").forEach((elemento) => {
                elemento.hidden = Boolean(codigo && elemento.dataset.camion !== codigo);
            });
        });
    }
    requestAnimationFrame(resize);
})();
{% endmacro %}
"""


def _texto(valor):
    # Branca procesa plantillas Jinja; los datos se insertan como texto literal.
    return escape(str(valor)).replace("{", "&#123;").replace("}", "&#125;")


def _decimal(valor):
    return f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _duracion(minutos):
    horas, resto = divmod(round(minutos), 60)
    return f"{horas} h {resto:02d} min" if horas else f"{resto} min"


def _itinerario(viajes, colores):
    leyenda, bloques = [], {}
    indice = 0
    for i, viaje in enumerate(viajes):
        numero = viaje["nro"]
        color = colores[(numero - 1) % len(colores)]
        camion = viaje.get("camion", "")
        etiqueta = f"{_texto(camion)} · Viaje {viaje['nro_camion']}" if camion else f"Viaje {numero}"
        atributo = f' data-camion="{_texto(camion)}"' if camion else ""
        leyenda.append(
            f'<li style="--trip-color:{color}"{atributo}><span class="lg-dot" aria-hidden="true"></span>'
            f'{etiqueta}</li>'
        )
        paradas = []
        for parada in viaje["paradas"]:
            indice += 1
            llegada = hhmm(parada["llegada"])
            urgente = ' · <span class="lg-urgente">Urgente</span>' if parada.get("urgente") else ""
            paradas.append(
                f'<li><span class="lg-stopid">{indice}</span><div>'
                f'<strong class="lg-stop-name">{_texto(parada["mercado"])}</strong>'
                f'<small>{parada["cajas"]} cajas{urgente}</small></div>'
                f'<time datetime="{llegada}" aria-label="Llegada estimada a las {llegada}">{llegada}</time></li>'
            )
        abierto = " open" if i == 0 else ""
        horario = f'{hhmm(viaje["salida"])}–{hhmm(viaje["regreso"])}'
        metricas = ""
        if camion:
            metricas = (f'<p class="lg-viaje-metricas"><small>{_decimal(viaje["km"])} km · '
                        f'{_duracion(viaje["min"])} · USD {_decimal(viaje["costo"])}</small></p>')
        bloques.setdefault(camion, []).append(
            f'<details class="lg-trip" style="--trip-color:{color}"{abierto}><summary>'
            f'<span class="lg-dot" aria-hidden="true"></span><strong>{etiqueta}</strong>'
            f'<small>{horario} · {viaje["cajas"]} cajas</small></summary>'
            f'{metricas}<ol class="lg-stops">{"".join(paradas)}</ol></details>'
        )
    return "".join(leyenda), bloques


def agregar_dashboard(mapa, plan, planta, colores, capas=None):
    """Coloca el resumen y el panel plegable en el HTML existente de Folium."""
    viajes = plan["viajes"]
    if not viajes:
        return
    cantidad_viajes = len(viajes)
    cantidad_paradas = sum(len(viaje["paradas"]) for viaje in viajes)
    cajas = sum(viaje["cajas"] for viaje in viajes)
    salida = hhmm(viajes[0]["salida"])
    origen = _texto(planta.get("nombre") or "Quito Sur")
    leyenda, bloques = _itinerario(viajes, colores)
    flota = plan.get("camiones")
    itinerario = "".join(bloques.get("", ()))
    contexto = f"{origen} · Salida {salida}"
    tiempo = f'<dt>Duración</dt><dd>{_duracion(plan["min"])}</dd>'
    filtro = ""
    if flota:
        contexto = f'{origen} · {_texto(plan["fecha"])} · Salida {salida}'
        tiempo = f'<dt>Último regreso</dt><dd>{hhmm(plan["regreso"])}</dd>'
        opciones = "".join(f'<option value="{_texto(c)}">{_texto(c)}</option>' for c in flota)
        filtro = ('<label class="lg-filtro">Camión <select id="lg-filtro-camion">'
                  f'<option value="">Todos</option>{opciones}</select></label>')
        itinerario = "".join(
            f'<details data-camion="{_texto(c)}" class="lg-trip" open><summary><strong>{_texto(c)}</strong>'
            f'<small>{_decimal(flota[c]["km"])} km · {_duracion(flota[c]["min"])} · '
            f'USD {_decimal(flota[c]["costo"])}</small></summary>{"".join(grupo)}</details>'
            for c, grupo in bloques.items()
        )
    alertas = [a for a in plan.get("violaciones", ()) if a.get("detalle")]
    avisos = ""
    if alertas:
        etiqueta = "1 aviso del plan" if len(alertas) == 1 else f"{len(alertas)} avisos del plan"
        etiqueta = f"Plan no apto · {etiqueta}"
        lista = "".join(f'<li data-camion="{_texto(a.get("camion", ""))}">{_texto(a["detalle"])}</li>'
                        for a in alertas)
        avisos = f'<details class="lg-alertas"><summary>{etiqueta}</summary><ul>{lista}</ul></details>'
    pendientes = plan.get("pendientes", ())
    if pendientes:
        etiqueta = "1 pedido aplazado" if len(pendientes) == 1 else f"{len(pendientes)} pedidos aplazados"
        lista = "".join(
            f'<li>{_texto(p["mercado"])} · {p["cajas"]} cajas · Zona {_texto(p["zona"])}</li>'
            for p in pendientes
        )
        avisos += f'<details class="lg-alertas"><summary>{etiqueta}</summary><ul>{lista}</ul></details>'

    cantidad = "1 viaje" if cantidad_viajes == 1 else f"{cantidad_viajes} viajes"
    paradas = "1 parada" if cantidad_paradas == 1 else f"{cantidad_paradas} paradas"
    plantilla = f"""
    <main class="lg-shell" lang="es">
      <header class="lg-top">
        <div>
          <p class="lg-brand">LogiAndes</p>
          <h1>Ruta de despacho</h1>
          <p class="lg-contexto">{contexto}</p>
        </div>
        <dl class="lg-totales">
          <div><dt>Cajas</dt><dd>{cajas}</dd></div>
          <div><dt>Distancia</dt><dd>{_decimal(plan["km"])} km</dd></div>
          <div>{tiempo}</div>
          <div><dt>Costo estimado</dt><dd>USD {_decimal(plan["costo"])}</dd></div>
        </dl>
      </header>
      {avisos}
      <section class="lg-mapcard" aria-labelledby="lg-map-label">
        <div class="lg-toolbar">
          <div class="lg-map-label">
            <h2 id="lg-map-label">Mapa de ruta</h2>
            <p>{cantidad} · {paradas}</p>
          </div>
          <div class="lg-acciones">
            {filtro}
            <ul class="lg-leyenda" aria-label="Colores de los viajes">{leyenda}</ul>
            <button type="button" id="lg-itinerario-toggle" class="lg-toggle"
              aria-expanded="false" aria-controls="lg-itinerario">Ver itinerario</button>
          </div>
        </div>
        <div id="lg-workspace" class="lg-workspace" data-open="false">
          <div class="lg-map" id="lg-map-slot"></div>
          <aside class="lg-panel" id="lg-itinerario" aria-labelledby="lg-itinerario-label" hidden>
            <div class="lg-panel-title">
              <h2 id="lg-itinerario-label">Itinerario</h2>
              <button type="button" id="lg-itinerario-close" class="lg-close">Cerrar</button>
            </div>
            {itinerario}
          </aside>
        </div>
      </section>
    </main>
    """
    raiz = mapa.get_root()
    mapa_id = mapa.get_name()
    raiz.header.add_child(Element(_ESTILOS.replace("__MAP_ID__", mapa_id)), name="logiandes_dashboard_css")
    raiz.html.add_child(Element(plantilla), name="logiandes_dashboard", index=0)
    controlador = MacroElement()
    capas_js = dumps({c: grupo.get_name() for c, grupo in (capas or {}).items()})
    controlador._template = Template(_SCRIPT.replace("__MAP_ID__", mapa_id).replace("__CAPAS__", capas_js))
    mapa.add_child(controlador, name="logiandes_dashboard_ui")

