// ============================================================
// ESTACIÓN METEOROLÓGICA IoT
// Cliente WebSocket — generación nueva (HTML dinámico)
//
// Arquitectura:
//   - El HTML define el esqueleto (header, #dashboard, #tarjetas,
//     #detalle, footer).
//   - Este script construye las tarjetas dinámicamente según las
//     definiciones de TARJETAS y las actualiza con cada mensaje
//     del WebSocket (/ws/clima).
//   - Cada tarjeta muestra valor, unidad, tendencia, sparkline y
//     rango; al tocarla abre un detalle con gráfico evolutivo,
//     estadísticas y las últimas 10 mediciones del backend.
//   - El historial se consulta en /api/v1/historial para el detalle;
//     los valores en vivo siguen llegando por WebSocket.
// ============================================================

"use strict";

// ------------------------------------------------------------
// CONFIGURACIÓN
// ------------------------------------------------------------

// Si pasan más de 30 s sin datos (la cadencia normal es ~3 s),
// el estado pasa a DATOS DESACTUALIZADOS aunque el WebSocket siga vivo.
const STALE_MS = 30000;

// Muestras que guarda cada tarjeta para su sparkline.
const HISTORIA_MAX = 100;

// Zona horaria de la estación (GMT-3, sin horario de verano).
const ZONA_HORARIA = "America/Argentina/Buenos_Aires";

// Intervalo de revisión del estado (stale/offline).
const CHECK_ESTADO_MS = 5000;

// Intervalo de refresco del histórico usado por el detalle.
const CARGAR_HISTORIAL_MS = 15000;

// Persistencia del tema claro/oscuro.
const TEMA_KEY = "estacion-meteo-tema";

// Alarma sonora en el navegador (el servidor Debian no tiene audio).
// El audio se reproduce en la PC que tiene abierto el dashboard.
const ALARMA_AUDIO_RUTA = "/frontend/assets/alarma.mp3";
const ALARMA_COOLDOWN_MS = 60000;

// Ruta relativa: el dashboard se sirve desde el mismo backend.
const URL_HISTORIAL = "/api/v1/historial?limite=100";

// ------------------------------------------------------------
// DEFINICIÓN DE TARJETAS
// Las claves deben coincidir con las que envía el backend.
// color: cualquier variable CSS de color definida en style.css.
// ------------------------------------------------------------

const TARJETAS = [
    { clave: "t_dht",              titulo: "Temperatura DHT22",         unidad: " °C",   decimales: 1, color: "var(--brand-7)",     grupo: "Temperatura", ayuda: "Temperatura del sensor DHT22" },
    { clave: "t_bmp",              titulo: "Temperatura BMP180",        unidad: " °C",   decimales: 1, color: "var(--brand-7)",     grupo: "Temperatura", ayuda: "Temperatura del barómetro" },
    { clave: "sensacion_termica",  titulo: "Sensación térmica",         unidad: " °C",   decimales: 1, color: "var(--brand-7)",     grupo: "Temperatura", ayuda: "Índice de calor sobre t_dht y humedad" },
    { clave: "bulbo_humedo",       titulo: "Bulbo húmedo",              unidad: " °C",   decimales: 1, color: "var(--brand-7)",     grupo: "Temperatura", ayuda: "Aproximación de Stull (2011)" },
    { clave: "punto_rocio",        titulo: "Punto de rocío",            unidad: " °C",   decimales: 1, color: "var(--brand-7)",     grupo: "Temperatura", ayuda: "Magnus: temperatura de saturación" },
    { clave: "temp_min",           titulo: "Temperatura Minima",        unidad: "°C",    decimales: 2, color:"var(--brand-7)",      grupo: "Temperatura", ayuda: "Mínima del día local (UTC-3)"},
    { clave: "temp_max",           titulo: "Temperatura Maxima",        unidad: "°C",    decimales: 2, color:"var(--brand-7)",      grupo: "Temperatura", ayuda: "Máxima del día local (UTC-3)"},

    { clave: "lluvia_mm_h",        titulo: "mm/h de lluvia",             unidad: "mm/h", decimales: 2, color:"var(--brand-6)", grupo: "Lluvia", ayuda:"Precipitación del modelo Open-Meteo en mm/h"},
    { clave: "acum_lluvia",        titulo: "Acumulado diario de lluvia", unidad: "mm",   decimales: 2, color:"var(--brand-6)", grupo: "Lluvia", ayuda:"Modelo Open-Meteo: suma horaria del día local"},
    { clave: "prob_lluvia",        titulo: "Probabilidad de lluvia",     unidad: "%",    decimales: 2, color:"var(--brand-6)", grupo: "Lluvia", ayuda: "Máxima probabilidad horaria del modelo para hoy"},

    { clave: "humedad",            titulo: "Humedad relativa",   unidad: " %",    decimales: 1, color: "var(--down)",   grupo: "Humedad", ayuda: "HR del DHT22" },
    { clave: "humedad_absoluta",   titulo: "Humedad absoluta",   unidad: " g/m³", decimales: 2, color: "var(--down)",   grupo: "Humedad", ayuda: "Gramos de vapor por m³ de aire" },
    { clave: "vpd",                titulo: "VPD",                unidad: " kPa",  decimales: 2, color: "var(--down)",   grupo: "Humedad", ayuda: "Déficit de presión de vapor" },
    { clave: "hum_max",            titulo: "Humedad Maxima",     unidad: "%",     decimales: 2, color:"var(--down)",    grupo: "Humedad", ayuda: "Máxima del día local (UTC-3)"},
    { clave: "hum_min",            titulo: "Humedad Minima",     unidad: "%",     decimales: 2, color:"var(--down)",    grupo: "Humedad", ayuda: "Mínima del día local (UTC-3)"},

    { clave: "presion",            titulo: "Presión",            unidad: " hPa",  decimales: 2,  color: "var(--brand-2)",  grupo: "Presión", ayuda: "Presión absoluta medida" },
    { clave: "presion_mar",        titulo: "Presión nivel mar",  unidad: " hPa",  decimales: 1,  color: "var(--brand-2)",  grupo: "Presión", ayuda: "Presión reducida a 0 m — comparable entre estaciones" },
    { clave: "altitud",            titulo: "Altitud",            unidad: " m",    decimales: 0,  color: "var(--brand-2)",  grupo: "Presión", ayuda: "Altitud fija de la estación (constante)" },
    { clave: "base_nubes",         titulo: "Base de nubes",      unidad: " m",    decimales: 0,  color: "var(--brand-2)",  grupo: "Presión", ayuda: "Altura estimada ≈ 125 m por °C de spread" },
    { clave: "densidad_aire",      titulo: "Densidad del aire",  unidad: " kg/m³", decimales: 3, color: "var(--brand-2)",  grupo: "Presión", ayuda: "Aire húmedo: seco + vapor" },

    { clave: "vel_viento",         titulo: "Velocidad del viento",       unidad: "Km/h", decimales: 2, color:"var(--brand-3)", grupo: "Viento",   ayuda:"Modelo Open-Meteo (no medición local)"},
    { clave: "raf_viento",         titulo: "Rafagas de viento",          unidad: "Km/h", decimales: 2, color:"var(--brand-3)", grupo: "Viento",   ayuda:"Ráfagas del modelo Open-Meteo en Km/h"},
    { clave: "viento_direccion",    titulo: "Dirección del viento",       unidad: "°",    decimales: 0, color:"var(--brand-3)", grupo: "Viento",   ayuda:"Dirección de donde viene el viento (0°=N, 90°=E, 180°=S, 270°=O). Modelo Open-Meteo"},
    { clave: "Max_viento",         titulo: "Velocidad Maxima de viento", unidad: "Km/h", decimales: 2, color:"var(--brand-3)", grupo: "Viento",   ayuda:"Máximo diario del modelo Open-Meteo"},

    { clave: "lux",                titulo: "Luz", unidad: " lx", decimales: 2, color:"var(--brand-4)", grupo: "Luz", ayuda: "Iluminancia medida por el BH1750 (sensor local)"},

    { clave: "t_chip",            titulo: "Temperatura del chip ESP32", unidad: " °C", decimales: 1, color: "var(--brand-8)", grupo: "ESP32", ayuda: "Sensor interno del ESP32 (temperatureRead). Es orientativo (±5 °C) y sube con el Wi-Fi: no mide la temperatura ambiente." },

    { clave: "dia",                titulo: "Salida del sol",        unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Día",     ayuda: "Open-Meteo: salida del sol en hora local"},
    { clave: "noche",              titulo: "Puesta del sol",        unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Día",     ayuda: "Open-Meteo: puesta del sol en hora local"},
    { clave: "lunar",              titulo: "Fase Lunar",            unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Día",     ayuda: "Fase lunar calculada localmente"},
    { clave: "h_solar",            titulo: "Hora solar",            unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Día",     ayuda: "Hora solar local calculada"},
    { clave: "med-solar",          titulo: "Mediodía solar",        unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Día",     ayuda: "Mediodía solar local calculado"},

    { clave: "prom_temp",          titulo: "Promedio ultimo minuto temperatura",      unidad: "°C",  decimales: 2, color:"var(--brand-7)", grupo: "Temperatura",     ayuda: "Promedio del último minuto (desde la base de datos)"},
    { clave: "prom_hum",           titulo: "Promedio ultimo minuto humedad",           unidad: "%",   decimales: 2,  color:"var(--down)",   grupo: "Humedad",         ayuda: "Promedio del último minuto (desde la base de datos)"},

    { clave: "rssi",               titulo: "RSSI Wi-Fi",            unidad: " dBm",  decimales: 0, color: "var(--brand-1)",    grupo: "Conexión", ayuda: "Intensidad de señal (más cerca de 0 = mejor)" },
    { clave: "servidor",           titulo: "Tiempo",                unidad: "min",   decimales: 0, color: "var(--brand-1)",    grupo: "Conexión", ayuda: "Tiempo de conexion al servidor"},
    { clave: "calidad",            titulo: "Calidad del Wi-Fi",     unidad: "",      decimales: 0, color: "var(--brand-1)",    grupo: "Conexión", ayuda: "Calidad de la conexion de la red Wi-Fi"},
/*
    { clave: "volt_bat",           titulo: "Tension de la bateria", unidad: "V",     decimales: 2, color: "var(--brand-2)",    grupo: "Bateria",  ayuda: "Tension de la bateria"},
*/
];

// El histórico de SQLite usa otros nombres para algunas columnas.
const MAPA_HISTORIAL = {
    t_dht: "temp_dht",
    t_bmp: "temp_bmp",
    humedad: "humedad",
    presion: "presion",
    altitud: "altitud",
    punto_rocio: "punto_rocio",
    sensacion_termica: "sensacion_termica",
    rssi: "rssi",
    t_chip: "t_chip",
    vel_viento: "viento_velocidad",
    raf_viento: "viento_rafaga",
    viento_direccion: "viento_direccion",
    lluvia_mm_h: "lluvia_mm_h",
};

// Salida del MODELO Open-Meteo, nunca medición instrumental local.
const CLAVES_MODELO = new Set([
    "lluvia_mm_h", "acum_lluvia", "prob_lluvia",
    "vel_viento", "raf_viento", "viento_direccion", "Max_viento",
]);

// ------------------------------------------------------------
// TEMA CLARO / OSCURO
// ------------------------------------------------------------

const selectorTema = document.getElementById("selectorTema");
const botonesTema = selectorTema ? selectorTema.querySelectorAll(".opcion-tema") : [];
const metaTema = document.querySelector('meta[name="theme-color"]');
const sistemaOscuro = window.matchMedia("(prefers-color-scheme: dark)");

function leerTemaGuardado() {
    try {
        return localStorage.getItem(TEMA_KEY);
    } catch {
        return null;
    }
}

function guardarTema(tema) {
    try {
        localStorage.setItem(TEMA_KEY, tema);
    } catch {
        // Sin almacenamiento disponible: el tema sigue funcionando en la sesión.
    }
}

function temaFijado() {
    const fijado = document.documentElement.dataset.theme;
    return fijado === "dark" || fijado === "light" ? fijado : null;
}

function temaActual() {
    return temaFijado() || (sistemaOscuro.matches ? "dark" : "light");
}

// Pinta el selector sin fijar preferencia (cuando manda el sistema).
function pintarSelector(tema) {
    if (!selectorTema) return;
    selectorTema.dataset.tema = tema;
    botonesTema.forEach(boton => {
        boton.setAttribute("aria-pressed", String(boton.dataset.tema === tema));
    });
    if (metaTema) {
        metaTema.setAttribute("content", tema === "dark" ? "#25314a" : "#1d4ed8");
    }
}

// Fija y persiste la elección del usuario, en cualquiera de los dos modos.
function fijarTema(tema) {
    if (tema !== "dark" && tema !== "light") return;
    document.documentElement.dataset.theme = tema;
    guardarTema(tema);
    pintarSelector(tema);
}

const temaGuardado = leerTemaGuardado();
if (temaGuardado === "dark" || temaGuardado === "light") {
    document.documentElement.dataset.theme = temaGuardado;
}
pintarSelector(temaActual());

botonesTema.forEach(boton => {
    boton.addEventListener("click", () => fijarTema(boton.dataset.tema));
});

sistemaOscuro.addEventListener("change", () => {
    if (!temaFijado()) pintarSelector(sistemaOscuro.matches ? "dark" : "light");
});

// ------------------------------------------------------------
// REFERENCIAS AL DOM Y ESTADO
// ------------------------------------------------------------

const dashboard = document.getElementById("dashboard");
const tarjetasDiv = document.getElementById("tarjetas");
const detalle = document.getElementById("detalle");
const detalleTitulo = document.getElementById("detalleTitulo");
const detalleAyuda = document.getElementById("detalleAyuda");
const detalleChip = document.getElementById("detalleChip");
const estadisticasDiv = document.getElementById("estadisticas");
const graficoDiv = document.getElementById("grafico");
const notaDetalle = document.getElementById("notaDetalle");
const tablaDatos = document.getElementById("tablaDatos");
const alertasDiv = document.getElementById("alertas");
const alertasLista = document.getElementById("alertasLista");
const alertasCerrar = document.getElementById("alertasCerrar");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

// Historial por clave para las sparklines (alimentado por el WebSocket).
const historiales = new Map();
TARJETAS.forEach(t => historiales.set(t.clave, []));

// Referencias a los elementos de valor, por clave.
const elementos = new Map();

let socket = null;
let ultimoDatoMs = 0;

// Último estado publicado en la cabecera (ONLINE, DATOS DESACTUALIZADOS,
// OFFLINE, ERROR). Evita reescribir el DOM y reiniciar el aviso L.O.S
// cuando la revisión periódica repite el mismo estado.
let estadoConexion = null;

// Último payload recibido por WebSocket y últimas filas del histórico.
let ultimoDatos = {};
let ultimasFilas = [];
let tarjetaSeleccionada = null;

// Firma de las alertas visibles: permite reabrir el banner solo cuando
// cambia la lista, y respetar que el usuario lo haya cerrado.
let firmaAlertas = "";

// ------------------------------------------------------------
// UTILIDADES
// ------------------------------------------------------------

function duracion(ms) {
    return reduceMotion.matches ? 0 : ms;
}

function esNumero(valor) {
    return (
        valor !== null &&
        valor !== undefined &&
        valor !== "" &&
        Number.isFinite(Number(valor))
    );
}

function num(valor) {
    return esNumero(valor) ? Number(valor) : null;
}

function formatear(valor, decimales) {
    return Number(valor).toLocaleString("es-AR", {
        minimumFractionDigits: decimales,
        maximumFractionDigits: decimales,
    });
}

function formatearFecha(valor) {
    // El backend envía el timestamp de fallback en segundos epoch; los ISO
    // del ESP32 y de SQLite llegan como texto y se parsean directamente.
    const fecha =
        typeof valor === "number" && valor < 1e12
            ? new Date(valor * 1000)
            : new Date(valor);
    if (Number.isNaN(fecha.getTime())) return String(valor);

    return fecha.toLocaleString("es-AR", {
        dateStyle: "short",
        timeStyle: "medium",
        timeZone: ZONA_HORARIA,
    });
}

// Convierte un timestamp UTC del backend a texto en GMT-3.
function formatearHoraGMT3(valor) {
    if (!valor) return "-";
    const fecha = new Date(valor);
    if (Number.isNaN(fecha.getTime())) return String(valor).slice(11, 19) || String(valor);
    return fecha.toLocaleTimeString("es-AR", {
        hour12: false,
        timeStyle: "medium",
        timeZone: ZONA_HORARIA,
    });
}

function formatearFechaHoraGMT3(valor) {
    if (!valor) return "-";
    const fecha = new Date(valor);
    if (Number.isNaN(fecha.getTime())) return String(valor);
    return fecha.toLocaleString("es-AR", {
        dateStyle: "short",
        timeStyle: "medium",
        timeZone: ZONA_HORARIA,
    });
}

function presionVaporSaturacion(tempC) {
    return 6.112 * Math.exp((17.62 * tempC) / (243.12 + tempC));
}

function presionVapor(tempC, humedadPct) {
    return (humedadPct / 100) * presionVaporSaturacion(tempC);
}

// Fórmulas replicadas del backend para variables sin columna en SQLite.
const DERIVADAS = {
    humedad_absoluta: (fila) => {
        const t = num(fila.temp_dht);
        const h = num(fila.humedad);
        return t === null || h === null
            ? null
            : (216.7 * presionVapor(t, h)) / (t + 273.15);
    },
    vpd: (fila) => {
        const t = num(fila.temp_dht);
        const h = num(fila.humedad);
        return t === null || h === null
            ? null
            : (presionVaporSaturacion(t) - presionVapor(t, h)) / 10;
    },
    bulbo_humedo: (fila) => {
        const t = num(fila.temp_dht);
        const h = num(fila.humedad);
        if (t === null || h === null) return null;
        return (
            t * Math.atan(0.151977 * Math.sqrt(h + 8.313659)) +
            Math.atan(t + h) -
            Math.atan(h - 1.676331) +
            0.00391838 * Math.pow(h, 1.5) * Math.atan(0.023101 * h) -
            4.686035
        );
    },
    base_nubes: (fila) => {
        const t = num(fila.temp_dht);
        const rocio = num(fila.punto_rocio);
        return t === null || rocio === null ? null : Math.max(0, 125 * (t - rocio));
    },
    presion_mar: (fila) => {
        const p = num(fila.presion);
        const tb = num(fila.temp_bmp);
        if (p === null || tb === null || p <= 0) return null;
        const altura = num(ultimoDatos.altitud) ?? 90;
        const denominador = tb + 0.0065 * altura + 273.15;
        return p * Math.pow(1 - (0.0065 * altura) / denominador, -5.257);
    },
    densidad_aire: (fila) => {
        const p = num(fila.presion);
        const t = num(fila.temp_dht);
        const h = num(fila.humedad);
        if (p === null || t === null || h === null || p <= 0) return null;
        const vaporPa = presionVapor(t, h) * 100;
        const presionPa = p * 100;
        const temperaturaK = t + 273.15;
        return (
            (presionPa - vaporPa) / (287.058 * temperaturaK) +
            vaporPa / (461.495 * temperaturaK)
        );
    },
};

function valorFila(fila, clave) {
    const columna = MAPA_HISTORIAL[clave];
    if (columna) return num(fila[columna]);
    const derivada = DERIVADAS[clave];
    if (derivada) return derivada(fila);
    return num(ultimoDatos[clave]);
}

function valoresSerie(clave) {
    const filas = [...ultimasFilas].reverse(); // cronológico: viejo → nuevo
    if (MAPA_HISTORIAL[clave] || DERIVADAS[clave]) {
        return filas
            .map((fila) => valorFila(fila, clave))
            .filter((valor) => valor !== null);
    }
    // Agregados y campos sin histórico: línea plana con el valor real recibido.
    const valor = num(ultimoDatos[clave]);
    return esNumero(valor) ? filas.map(() => valor) : [];
}

function valorActual(def, serie) {
    const valor = num(ultimoDatos[def.clave]);
    if (valor !== null) return valor;
    return serie.length ? serie[serie.length - 1] : null;
}

function procedencia(fila, def) {
    if (def.grupo === "Viento") return fila.fuente_viento ?? "modelo";
    if (def.grupo === "Lluvia") return fila.fuente_lluvia ?? "modelo";
    return fila.fuente_sensores ?? "—";
}

// ------------------------------------------------------------
// CONSTRUCCIÓN DEL DASHBOARD
// ------------------------------------------------------------

function construirDashboard() {
    if (!dashboard) return;

    // Agrupar tarjetas por su campo "grupo", conservando el orden.
    const grupos = new Map();
    TARJETAS.forEach(t => {
        if (!grupos.has(t.grupo)) grupos.set(t.grupo, []);
        grupos.get(t.grupo).push(t);
    });

    const contenedor = tarjetasDiv || dashboard;
    let orden = 0;

    grupos.forEach((tarjetas, nombreGrupo) => {
        const seccion = document.createElement("section");
        seccion.className = "group";
        seccion.style.setProperty("--c", tarjetas[0].color);

        const h2 = document.createElement("h2");
        h2.textContent = nombreGrupo;
        seccion.appendChild(h2);

        const grid = document.createElement("div");
        grid.className = "grid";
        tarjetas.forEach(def => grid.appendChild(crearTarjeta(def, orden++)));

        seccion.appendChild(grid);
        contenedor.appendChild(seccion);
    });
}

function crearTarjeta(def, indice) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "card";
    card.dataset.clave = def.clave;
    card.setAttribute("aria-pressed", "false");
    card.style.setProperty("--c", def.color);
    card.style.setProperty(
        "--tarjeta-delay",
        `${(0.05 + indice * 0.045).toFixed(3)}s`
    );

    // Título + tooltip con la explicación de la variable
    const titulo = document.createElement("div");
    titulo.className = "card-title";
    const texto = document.createElement("span");
    texto.textContent = def.titulo;
    const ayuda = document.createElement("span");
    ayuda.title = def.ayuda;
    ayuda.textContent = "ⓘ";
    titulo.append(texto, ayuda);

    // Valor (con clase .val para el shimmer del estado .loading)
    const valor = document.createElement("div");
    valor.className = "card-value";
    const val = document.createElement("span");
    val.className = "val";
    val.textContent = "--";
    const unit = document.createElement("span");
    unit.className = "unit";
    unit.textContent = def.unidad;
    valor.append(val, unit);

    // Tendencia (se llena con cada actualización)
    const trend = document.createElement("span");
    trend.className = "trend";
    valor.appendChild(trend);

    // Sparkline: SVG con un polyline que se redibuja por muestra
    const spark = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    spark.setAttribute("class", "spark");
    spark.setAttribute("viewBox", "0 0 100 30");
    spark.setAttribute("preserveAspectRatio", "none");
    spark.setAttribute("aria-hidden", "true");
    const polyline = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    spark.appendChild(polyline);

    const rango = document.createElement("div");
    rango.className = "range";

    card.append(titulo, valor, spark, rango);
    card.addEventListener("click", () => seleccionarTarjeta(def));

    elementos.set(def.clave, {
        card, val, unit, trend, polyline, rango, def, anterior: null,
    });
    return card;
}

// ------------------------------------------------------------
// ACTUALIZACIÓN CON DATOS DEL WEBSOCKET
// ------------------------------------------------------------

function actualizarDashboard(datos) {
    const ahora = Date.now();
    ultimoDatoMs = ahora;
    ultimoDatos = { ...ultimoDatos, ...datos };

    TARJETAS.forEach(def => {
        const el = elementos.get(def.clave);
        if (!el) return;

        const valor = datos[def.clave];
        actualizarValor(el, valor);

        if (esNumero(valor)) {
            actualizarTendencia(el, valor);
            actualizarSparkline(el, valor);
            actualizarRango(el, valoresSerie(def.clave));
        } else {
            el.trend.textContent = "";
            el.trend.className = "trend";
            el.polyline.setAttribute("points", "");
            el.rango.textContent = "";
        }
    });

    // Quitar el esqueleto de carga al primer dato real
    if (dashboard) dashboard.classList.remove("loading");

    // Footer: última medición (timestamp de adquisición o recepción)
    const lastUpdate = document.getElementById("last-update");
    if (lastUpdate && datos.timestamp) {
        const origenes = {
            "open-meteo (fallback)": " · fallback Open-Meteo",
            "SIGA-INTA (fallback)": " · fallback SIGA-INTA",
        };
        const origen = origenes[datos.fuente_sensores] || "";
        lastUpdate.textContent = formatearFecha(datos.timestamp) + origen;
    }

    if (tarjetaSeleccionada) dibujarDetalle(tarjetaSeleccionada, true);

    if ("alertas" in datos) actualizarAlertas(datos.alertas);
}

// ------------------------------------------------------------
// ALERTAS VISUALES
// ------------------------------------------------------------

// Muestra los mensajes que calcula el backend (mismo texto que el log).
// Si el usuario cierra el banner, permanece oculto hasta que cambie la
// lista; cuando se desactivan todas las alertas, se reinicia el estado.
function actualizarAlertas(alertas) {
    if (!alertasDiv || !alertasLista) return;

    const lista = Array.isArray(alertas)
        ? alertas.filter(mensaje => typeof mensaje === "string" && mensaje.trim())
        : [];

    if (!lista.length) {
        alertasDiv.hidden = true;
        alertasLista.replaceChildren();
        firmaAlertas = "";
        return;
    }

    const firma = lista.join(" | ");

    // Ya visible con el mismo contenido, o cerrado por el usuario: no tocar.
    if (firma === firmaAlertas) return;

    alertasLista.replaceChildren(...lista.map(mensaje => {
        const item = document.createElement("li");
        item.textContent = mensaje;
        return item;
    }));

    firmaAlertas = firma;
    alertasDiv.hidden = false;
    alertasDiv.classList.remove("entrando");
    void alertasDiv.offsetWidth;   // reinicia la animación de entrada
    alertasDiv.classList.add("entrando");

    reproducirAlarma();
}

// ------------------------------------------------------------
// ALARMA SONORA EN EL NAVEGADOR
// ------------------------------------------------------------

let audioAlarma = null;
let sonidoActivado = false;
let ultimaAlarmaSonidoMs = 0;

function reproducirAlarma() {
    if (!sonidoActivado) return;

    const ahora = Date.now();
    if (ahora - ultimaAlarmaSonidoMs < ALARMA_COOLDOWN_MS) return;
    ultimaAlarmaSonidoMs = ahora;

    try {
        if (!audioAlarma) {
            audioAlarma = new Audio(ALARMA_AUDIO_RUTA);
            audioAlarma.preload = "auto";
        }
        audioAlarma.currentTime = 0;
        const promesa = audioAlarma.play();
        if (promesa && typeof promesa.catch === "function") {
            promesa.catch(error => {
                console.warn("[ALERTA] No se pudo reproducir el audio:", error);
            });
        }
    } catch (error) {
        console.warn("[ALERTA] No se pudo reproducir el audio:", error);
    }
}

const btnSonido = document.getElementById("btnSonido");
if (btnSonido) {
    btnSonido.addEventListener("click", () => {
        sonidoActivado = !sonidoActivado;
        btnSonido.textContent = sonidoActivado ? "Sonido: on" : "Sonido: off";
        btnSonido.setAttribute("aria-pressed", String(sonidoActivado));
        btnSonido.classList.toggle("activo", sonidoActivado);

        if (sonidoActivado && firmaAlertas) {
            // El clic habilita el audio en el navegador y permite probarlo
            // si ya hay una alerta activa.
            reproducirAlarma();
        }
    });
}

if (alertasCerrar) {
    alertasCerrar.addEventListener("click", () => {
        if (!alertasDiv) return;
        alertasDiv.hidden = true;
        // firmaAlertas se conserva: si no cambia la lista, no reaparece.
    });
}

function actualizarValor(el, valor) {
    if (valor === null || valor === undefined || valor === "") {
        el.val.textContent = "--";
        return;
    }

    // Salida/puesta del sol, fase lunar y calidad Wi-Fi llegan como texto.
    if (!esNumero(valor)) {
        const texto = String(valor);
        if (el.val.textContent !== texto) {
            el.val.textContent = texto;
            el.val.classList.remove("flash");
            void el.val.offsetWidth;
            el.val.classList.add("flash");
            setTimeout(() => el.val.classList.remove("flash"), duracion(800));
        }
        return;
    }

    const texto = Number(valor).toFixed(el.def.decimales);
    if (el.val.textContent !== texto) {
        el.val.textContent = texto;
        el.val.classList.remove("flash");
        // Forzar reflow para que la animación se reinicie en cada cambio
        void el.val.offsetWidth;
        el.val.classList.add("flash");
        setTimeout(() => el.val.classList.remove("flash"), duracion(800));
    }
}

function actualizarTendencia(el, valor) {
    if (!esNumero(valor)) { el.trend.textContent = ""; return; }

    const actual = Number(valor);
    if (el.anterior === null || Number.isNaN(el.anterior)) {
        el.trend.textContent = "";
    } else if (actual > el.anterior) {
        el.trend.textContent = "▲";
        el.trend.className = "trend up";
    } else if (actual < el.anterior) {
        el.trend.textContent = "▼";
        el.trend.className = "trend down";
    } else {
        el.trend.textContent = "–";
        el.trend.className = "trend";
    }

    el.anterior = actual;
}

function actualizarSparkline(el, valor) {
    if (!esNumero(valor)) return;

    const historial = historiales.get(el.def.clave);
    historial.push(Number(valor));
    if (historial.length > HISTORIA_MAX) historial.shift();

    if (historial.length < 2) return;

    const min = Math.min(...historial);
    const max = Math.max(...historial);
    const rango = (max - min) || 1;   // si todos iguales, línea plana

    // Normalizar cada muestra a un punto dentro del viewBox 100x30
    const puntos = historial.map((v, i) => {
        const x = (i / (historial.length - 1)) * 100;
        const y = 28 - ((v - min) / rango) * 26;   // margen 2 px arriba/abajo
        return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");

    el.polyline.setAttribute("points", puntos);
}

function actualizarRango(el, serie) {
    const def = el.def;
    el.rango.className = "range";

    if (!serie.length) {
        el.rango.textContent = esNumero(valorActual(def, serie))
            ? "sin histórico disponible"
            : "";
        return;
    }

    const min = Math.min(...serie);
    const max = Math.max(...serie);
    let texto = `mín ${formatear(min, def.decimales)} · máx ${formatear(max, def.decimales)}`;

    if (def.clave === "rssi") {
        const valor = valorActual(def, serie);
        if (esNumero(valor)) {
            if (valor >= -60) {
                el.rango.classList.add("q-excelente");
                texto += " · Excelente";
            } else if (valor >= -70) {
                el.rango.classList.add("q-buena");
                texto += " · Buena";
            } else if (valor >= -80) {
                el.rango.classList.add("q-regular");
                texto += " · Regular";
            } else {
                el.rango.classList.add("q-debil");
                texto += " · Débil";
            }
        }
    }

    el.rango.textContent = texto;
}

// ------------------------------------------------------------
// HISTÓRICO PARA EL DETALLE
// ------------------------------------------------------------

async function cargarHistorial() {
    try {
        const respuesta = await fetch(URL_HISTORIAL, { cache: "no-store" });
        if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);

        const filas = await respuesta.json();
        if (!Array.isArray(filas) || filas.length === 0) {
            throw new Error("el backend no devolvió mediciones");
        }

        ultimasFilas = filas;
        TARJETAS.forEach(def => {
            const el = elementos.get(def.clave);
            if (el) actualizarRango(el, valoresSerie(def.clave));
        });
        if (tarjetaSeleccionada) dibujarDetalle(tarjetaSeleccionada, true);
    } catch (error) {
        // El WebSocket sigue alimentando el dashboard: el detalle queda vacío
        // pero no se interrumpe la telemetría en vivo.
        console.warn("[HISTORIAL] No se pudo cargar:", error.message);
    }
}

// ------------------------------------------------------------
// DETALLE: GRÁFICO + ÚLTIMAS 10 MEDICIONES DE LA TARJETA ELEGIDA
// ------------------------------------------------------------

function seleccionarTarjeta(def) {
    tarjetaSeleccionada = def;
    elementos.forEach((el, clave) => {
        const activa = clave === def.clave;
        el.card.classList.toggle("activa", activa);
        el.card.setAttribute("aria-pressed", String(activa));
    });

    detalle.hidden = false;
    detalle.style.setProperty("--c", def.color);
    detalle.classList.remove("sin-animacion");
    detalle.classList.remove("entrando");
    void detalle.offsetWidth;
    detalle.classList.add("entrando");
    dibujarDetalle(def, false);
    detalle.scrollIntoView({
        behavior: reduceMotion.matches ? "auto" : "smooth",
        block: "nearest",
    });
}

function dibujarDetalle(def, silencioso) {
    detalleTitulo.textContent = def.titulo;
    detalleAyuda.textContent = def.ayuda;
    detalleChip.textContent = def.grupo;
    detalle.classList.toggle("sin-animacion", silencioso);

    const serie = valoresSerie(def.clave);
    const valor = valorActual(def, serie);
    const valorCrudo = ultimoDatos[def.clave];
    const esEtiqueta =
        valorCrudo !== null &&
        valorCrudo !== undefined &&
        valorCrudo !== "" &&
        !esNumero(valorCrudo);
    const minimo = serie.length ? Math.min(...serie) : valor;
    const maximo = serie.length ? Math.max(...serie) : valor;

    const datos = [
        ["Último", esEtiqueta ? String(valorCrudo) : (valor === null ? "--" : `${formatear(valor, def.decimales)}${def.unidad}`)],
        ["Mínimo", esEtiqueta || minimo === null ? "--" : `${formatear(minimo, def.decimales)}${def.unidad}`],
        ["Máximo", esEtiqueta || maximo === null ? "--" : `${formatear(maximo, def.decimales)}${def.unidad}`],
        ["Muestras", esEtiqueta ? "--" : String(serie.length)],
    ];

    estadisticasDiv.replaceChildren();
    datos.forEach(([etiqueta, texto]) => {
        const bloque = document.createElement("div");
        bloque.className = "estadistica";
        const nombre = document.createElement("span");
        nombre.textContent = etiqueta;
        const numero = document.createElement("strong");
        numero.textContent = texto;
        bloque.append(nombre, numero);
        estadisticasDiv.appendChild(bloque);
    });

    dibujarGrafico(def, serie, minimo, maximo);
    dibujarTabla(def);

    let notas;
    if (esEtiqueta) {
        notas = [
            "Este campo es una hora o etiqueta calculada: no tiene serie numérica ni gráfico de tendencia.",
        ];
        if (def.grupo === "Día") {
            notas.push("Salida y puesta del sol provienen del modelo Open-Meteo; la hora solar y la fase lunar se calculan localmente.");
        }
        if (def.clave === "calidad") {
            notas.push("Se deriva del RSSI de la estación; durante el fallback de Open-Meteo no hay RSSI local.");
        }
    } else if (!serie.length && valor === null) {
        notas = [
            "El backend aún no expone este valor; la tarjeta quedará en «--» hasta que esté disponible.",
        ];
    } else {
        notas = ["Escala automática sobre las muestras cargadas."];
        if (CLAVES_MODELO.has(def.clave)) {
            notas.push("Valores del modelo Open-Meteo, no medición instrumental local.");
        }
        if (!MAPA_HISTORIAL[def.clave] && !DERIVADAS[def.clave]) {
            notas.push(
                "El histórico no expone la serie de este agregado: la línea muestra el valor actual del backend repetido."
            );
        }
    }
    notaDetalle.textContent = notas.join(" ");
}

function dibujarGrafico(def, serie, minimo, maximo) {
    if (!serie.length) {
        graficoDiv.innerHTML =
            '<p class="grafico-vacio">No hay valores disponibles para esta variable en las últimas mediciones.</p>';
        return;
    }

    const ancho = 720;
    const alto = 280;
    const pad = { izq: 62, der: 18, arr: 18, ab: 52 };
    const anchoUtil = ancho - pad.izq - pad.der;
    const altoUtil = alto - pad.arr - pad.ab;
    const x = (indice) =>
        pad.izq +
        (serie.length === 1 ? anchoUtil / 2 : (anchoUtil * indice) / (serie.length - 1));
    const rango = maximo - minimo || 1;
    const y = (valor) => pad.arr + altoUtil * (1 - (valor - minimo) / rango);

    let svg = `<svg viewBox="0 0 ${ancho} ${alto}" role="img" aria-label="Evolución de ${def.titulo}">`;

    for (let nivel = 0; nivel <= 4; nivel++) {
        const py = pad.arr + (altoUtil * nivel) / 4;
        const valorNivel = maximo - (rango * nivel) / 4;
        svg += `<line x1="${pad.izq}" y1="${py.toFixed(1)}" x2="${ancho - pad.der}" y2="${py.toFixed(1)}" style="stroke: var(--linea)"/>`;
        svg += `<text x="${pad.izq - 8}" y="${(py + 4).toFixed(1)}" text-anchor="end" font-size="11" style="fill: var(--sub)">${formatear(valorNivel, def.decimales)}</text>`;
    }

    const filas = [...ultimasFilas].reverse();
    // Con 100 muestras no caben todas las etiquetas: se reparten según el
    // ancho disponible y se descartan las que quedarían demasiado juntas.
    const minSeparacionPx = 80; // una hora HH:MM:SS ocupa ~50 px + margen
    const paso = Math.max(1, Math.ceil((minSeparacionPx / anchoUtil) * (serie.length - 1)));
    const indicesEtiqueta = new Set([0, serie.length - 1]);
    for (let i = paso; i < serie.length - 1; i += paso) indicesEtiqueta.add(i);
    const ordenados = [...indicesEtiqueta].sort((a, b) => a - b);
    for (let k = ordenados.length - 2; k >= 0; k -= 1) {
        if (x(ordenados[k + 1]) - x(ordenados[k]) < minSeparacionPx) {
            indicesEtiqueta.delete(ordenados[k]);
        }
    }
    serie.forEach((valor, indice) => {
        if (!indicesEtiqueta.has(indice)) return;
        const ultimo = indice === serie.length - 1;
        const hora = formatearHoraGMT3(filas[indice]?.fecha_hora);
        const anclaje = indice === 0 ? "start" : (ultimo ? "end" : "middle");
        svg += `<text x="${x(indice).toFixed(1)}" y="${alto - 26}" text-anchor="${anclaje}" font-size="10" style="fill: var(--sub)">${hora}</text>`;
    });
    svg += `<text x="${ancho / 2}" y="${alto - 6}" text-anchor="middle" font-size="11" style="fill: var(--sub)">hora local (GMT-3)</text>`;

    const coordenadas = serie
        .map((valor, indice) => `${x(indice).toFixed(1)},${y(valor).toFixed(1)}`)
        .join(" ");
    svg += `<polyline class="linea-animada" pathLength="1" points="${coordenadas}" fill="none" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" style="stroke: var(--c); --linea-delay: 0.12s"/>`;

    serie.forEach((valor, indice) => {
        const ultimo = indice === serie.length - 1;
        svg += `<circle class="punto-animado${ultimo ? " punto-actual" : ""}" cx="${x(indice).toFixed(1)}" cy="${y(valor).toFixed(1)}" r="${ultimo ? 4.5 : 3.2}" style="fill: var(--c); --punto-delay:${(0.3 + indice * 0.05).toFixed(3)}s"><title>${def.titulo}: ${formatear(valor, def.decimales)}${def.unidad}</title></circle>`;
    });

    graficoDiv.innerHTML = svg + "</svg>";
}

function dibujarTabla(def) {
    tablaDatos.replaceChildren();
    ultimasFilas.forEach((fila, indice) => {
        const filaHtml = document.createElement("tr");
        filaHtml.style.setProperty(
            "--fila-delay",
            `${(0.08 + indice * 0.045).toFixed(3)}s`
        );

        const numero = document.createElement("td");
        numero.textContent = String(indice + 1);

        const fecha = document.createElement("td");
        fecha.textContent = formatearFechaHoraGMT3(fila.fecha_hora);

        const valor = document.createElement("td");
        const numeroValor = valorFila(fila, def.clave);
        valor.textContent =
            numeroValor === null ? "—" : formatear(numeroValor, def.decimales);

        const fuente = document.createElement("td");
        fuente.textContent = procedencia(fila, def);

        filaHtml.append(numero, fecha, valor, fuente);
        tablaDatos.appendChild(filaHtml);
    });
}

// ------------------------------------------------------------
// ESTADO DE CONEXIÓN
// ONLINE (WebSocket vivo, datos frescos)
// DESACTUALIZADO (WebSocket vivo, sin datos nuevos)
// OFFLINE / ERROR (sin conexión)
// ------------------------------------------------------------

function establecerEstado(estado) {
    const texto = document.getElementById("status-text");
    const dot = document.getElementById("dot");
    if (!texto || !dot) return;

    texto.textContent = estado;

    dot.classList.remove("connected", "stale");
    if (estado === "ONLINE") dot.classList.add("connected");
    if (estado === "DATOS DESACTUALIZADOS") dot.classList.add("stale");

    actualizarAvisoLOS(estado);
}

// Aviso animado "L.O.S" (Loss of Signal). No bloquea la interacción:
// el dashboard sigue visible detrás y el estado real está en la
// cabecera. Los textos acompañan al estado existente.
const TEXTOS_LOS = {
    "DATOS DESACTUALIZADOS": [
        "Sin señal de la estación",
        "Última medición hace más de 30 s.",
    ],
    "OFFLINE": [
        "Señal perdida",
        "Sin conexión con el servidor. Reintentando…",
    ],
    "ERROR": [
        "Error de enlace",
        "No se pudo mantener la conexión. Reintentando…",
    ],
};

function actualizarAvisoLOS(estado) {
    const aviso = document.getElementById("los");
    if (!aviso) return;

    // Sin cambio real: no reescribir ni reiniciar animaciones.
    if (estado === estadoConexion) return;
    estadoConexion = estado;

    if (estado === "ONLINE") {
        aviso.hidden = true;
        return;
    }

    const texto = TEXTOS_LOS[estado] || TEXTOS_LOS.OFFLINE;
    const titulo = document.getElementById("losEstado");
    const detalle = document.getElementById("losDetalle");

    if (titulo) titulo.textContent = texto[0];
    if (detalle) detalle.textContent = texto[1];

    aviso.dataset.modo =
        estado === "DATOS DESACTUALIZADOS" ? "stale" : "offline";

    // Al pasar de oculto a visible la animación de entrada se reinicia
    // sola; si ya estaba visible solo se actualizan color y textos.
    aviso.hidden = false;
}

function revisarEstado() {
    if (!socket || socket.readyState !== WebSocket.OPEN) return;
    if (ultimoDatoMs === 0) return;   // aún no llegó nada: no es "stale", es "esperando"

    const transcurrido = Date.now() - ultimoDatoMs;
    if (transcurrido > STALE_MS) {
        establecerEstado("DATOS DESACTUALIZADOS");
    } else {
        establecerEstado("ONLINE");
    }
}

// ------------------------------------------------------------
// CONEXIÓN WEBSOCKET
// ------------------------------------------------------------

function conectarWebSocket() {
    // URL relativa al origen: funciona en localhost y en producción
    // (http→ws, https→wss) sin hardcodear 127.0.0.1.
    const protocolo = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocolo}//${window.location.host}/ws/clima`;

    console.log("[WEBSOCKET] Conectando a:", url);
    socket = new WebSocket(url);

    socket.onopen = () => {
        console.log("[WEBSOCKET] Conectado");
        establecerEstado("ONLINE");
    };

    socket.onmessage = (event) => {
        try {
            const datos = JSON.parse(event.data);
            actualizarDashboard(datos);
            revisarEstado();
        } catch (error) {
            console.error("[WEBSOCKET] Error procesando datos:", error);
        }
    };

    socket.onerror = () => establecerEstado("ERROR");

    socket.onclose = () => {
        console.warn("[WEBSOCKET] Conexión cerrada — reintentando en 3 s");
        establecerEstado("OFFLINE");
        setTimeout(conectarWebSocket, 3000);
    };
}

// ------------------------------------------------------------
// ADMINISTRACIÓN: LOGIN, RECURSOS DEL SISTEMA Y RESPALDOS
// ------------------------------------------------------------

const panelAdmin = document.getElementById("panelAdmin");
const btnSesion = document.getElementById("btnSesion");
const sesionEstado = document.getElementById("sesionEstado");
const modalLogin = document.getElementById("modalLogin");
const formLogin = document.getElementById("formLogin");
const loginUsuario = document.getElementById("loginUsuario");
const loginPassword = document.getElementById("loginPassword");
const loginError = document.getElementById("loginError");
const btnEntrar = document.getElementById("btnEntrar");
const btnCerrarLogin = document.getElementById("btnCerrarLogin");
const btnVerPassword = document.getElementById("btnVerPassword");
const btnSalir = document.getElementById("btnSalir");
const btnRespaldoAhora = document.getElementById("btnRespaldoAhora");
const metricasSistema = document.getElementById("metricasSistema");
const listaRespaldos = document.getElementById("listaRespaldos");
const listaAuditoria = document.getElementById("listaAuditoria");
const panelNota = document.getElementById("panelNota");
const panelSubtitulo = document.getElementById("panelSubtitulo");

const URL_SESION = "/api/v1/auth/sesion";
const URL_LOGIN = "/api/v1/auth/login";
const URL_LOGOUT = "/api/v1/auth/logout";
const URL_SISTEMA = "/api/v1/admin/sistema";
const URL_RESPALDOS = "/api/v1/admin/respaldos";
const URL_AUDITORIA = "/api/v1/admin/auditoria?limite=80";

let sesionActual = null;
let socketSistema = null;
let temporizadorSistema = null;

function formatearBytes(valor) {
    const numero = Number(valor);
    if (!Number.isFinite(numero) || numero < 0) return "—";

    const unidades = ["B", "KB", "MB", "GB", "TB"];
    let indice = 0;
    let tamano = numero;
    while (tamano >= 1024 && indice < unidades.length - 1) {
        tamano /= 1024;
        indice += 1;
    }
    const decimales = indice === 0 || tamano >= 100 ? 0 : 1;
    return `${tamano.toFixed(decimales)} ${unidades[indice]}`;
}

function formatearDuracion(segundos) {
    const total = Number(segundos);
    if (!Number.isFinite(total) || total < 0) return "—";

    const dias = Math.floor(total / 86400);
    const horas = Math.floor((total % 86400) / 3600);
    const minutos = Math.floor((total % 3600) / 60);

    if (dias > 0) return `${dias} d ${horas} h`;
    if (horas > 0) return `${horas} h ${minutos} min`;
    return `${minutos} min`;
}

function abrirModalLogin() {
    if (!modalLogin) return;
    modalLogin.hidden = false;
    if (loginError) loginError.hidden = true;
    if (formLogin) formLogin.reset();
    if (loginPassword) loginPassword.type = "password";
    if (btnVerPassword) {
        btnVerPassword.textContent = "Mostrar";
        btnVerPassword.setAttribute("aria-pressed", "false");
    }
    if (loginUsuario) loginUsuario.focus();
}

function cerrarModalLogin() {
    if (!modalLogin) return;
    modalLogin.hidden = true;
    if (loginError) loginError.hidden = true;
}

function mostrarErrorLogin(mensaje) {
    if (!loginError) return;
    loginError.textContent = mensaje;
    loginError.hidden = false;
}

function detenerSistema() {
    if (temporizadorSistema) {
        clearTimeout(temporizadorSistema);
        temporizadorSistema = null;
    }
    if (socketSistema) {
        const actual = socketSistema;
        socketSistema = null;
        try { actual.close(); } catch { /* ya cerrado */ }
    }
}

function aplicarSesion(sesion) {
    const autenticado = Boolean(sesion && sesion.autenticado);
    sesionActual = autenticado ? sesion : null;

    if (sesionEstado) {
        sesionEstado.textContent = autenticado
            ? `Admin · ${sesion.usuario}`
            : "Invitado";
    }
    if (btnSesion) {
        btnSesion.textContent = autenticado ? "Panel" : "Ingresar";
        btnSesion.classList.toggle("activo", autenticado);
    }
    if (panelAdmin) panelAdmin.hidden = !autenticado;

    if (!autenticado) {
        detenerSistema();
        return;
    }

    if (panelSubtitulo) {
        const expira = sesion.expira ? formatearFecha(sesion.expira) : "—";
        panelSubtitulo.textContent =
            `Sesión de ${sesion.usuario} (${sesion.rol}) · vence ${expira}`;
    }

    conectarSistemaWS();
    cargarMetricas();
    cargarRespaldos();
    cargarAuditoria();
}

async function verificarSesion() {
    try {
        const respuesta = await fetch(URL_SESION, {
            cache: "no-store",
            credentials: "same-origin",
        });
        if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
        aplicarSesion(await respuesta.json());
    } catch (error) {
        console.warn("[AUTH] No se pudo verificar la sesión:", error.message);
        aplicarSesion({ autenticado: false });
    }
}

async function iniciarSesion(evento) {
    evento.preventDefault();
    if (!loginUsuario || !loginPassword) return;

    if (btnEntrar) {
        btnEntrar.disabled = true;
        btnEntrar.textContent = "Entrando…";
    }
    if (loginError) loginError.hidden = true;

    try {
        const respuesta = await fetch(URL_LOGIN, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({
                usuario: loginUsuario.value.trim(),
                password: loginPassword.value,
            }),
        });

        const cuerpo = await respuesta.json().catch(() => ({}));

        if (!respuesta.ok) {
            throw new Error(cuerpo.detail || `HTTP ${respuesta.status}`);
        }

        cerrarModalLogin();
        aplicarSesion(cuerpo);
    } catch (error) {
        mostrarErrorLogin(error.message || "No se pudo iniciar sesión.");
    } finally {
        if (btnEntrar) {
            btnEntrar.disabled = false;
            btnEntrar.textContent = "Entrar";
        }
    }
}

async function cerrarSesionAdmin() {
    try {
        await fetch(URL_LOGOUT, {
            method: "POST",
            credentials: "same-origin",
        });
    } catch (error) {
        console.warn("[AUTH] Error al cerrar sesión:", error.message);
    }
    aplicarSesion({ autenticado: false });
    if (panelNota) panelNota.textContent = "";
}

function crearMetrica(titulo, valor, detalle, porcentaje, opciones = {}) {
    const bloque = document.createElement("div");
    bloque.className = "metrica";
    if (opciones.alerta) bloque.classList.add("metrica-alerta");

    const nombre = document.createElement("span");
    nombre.className = "metrica-titulo";
    nombre.textContent = titulo;

    const numero = document.createElement("strong");
    numero.className = "metrica-valor";
    numero.textContent = valor;

    const texto = document.createElement("span");
    texto.className = "metrica-detalle";
    texto.textContent = detalle;

    bloque.append(nombre, numero);

    if (Number.isFinite(porcentaje)) {
        const barra = document.createElement("div");
        barra.className = "barra";
        if (porcentaje >= 90) barra.classList.add("barra-bad");
        else if (porcentaje >= 75) barra.classList.add("barra-warn");

        const relleno = document.createElement("span");
        relleno.style.width = `${Math.max(0, Math.min(100, porcentaje))}%`;
        barra.appendChild(relleno);
        bloque.appendChild(barra);
    }

    bloque.appendChild(texto);
    return bloque;
}

function renderMetricas(datos) {
    if (!metricasSistema) return;
    metricasSistema.replaceChildren();

    if (!datos || datos.disponible === false) {
        const aviso = document.createElement("p");
        aviso.className = "nota";
        aviso.textContent = "Métricas del sistema no disponibles en este equipo.";
        metricasSistema.appendChild(aviso);
        return;
    }

    const cpu = datos.cpu || {};
    const memoria = datos.memoria || {};
    const disco = datos.disco || {};
    const red = datos.red || {};
    const proceso = datos.proceso || {};
    const baseDatos = datos.base_datos || {};
    const respaldos = baseDatos.respaldos || {};

    const carga = Array.isArray(cpu.carga) && cpu.carga.length
        ? ` · carga ${cpu.carga.map(v => v.toFixed(2)).join(" / ")}`
        : "";

    metricasSistema.appendChild(crearMetrica(
        "CPU",
        cpu.porcentaje === null || cpu.porcentaje === undefined
            ? "—"
            : `${cpu.porcentaje.toFixed(1)} %`,
        `${cpu.nucleos ?? "—"} núcleos${carga}`,
        Number(cpu.porcentaje),
    ));

    metricasSistema.appendChild(crearMetrica(
        "Memoria RAM",
        memoria.porcentaje === null || memoria.porcentaje === undefined
            ? "—"
            : `${memoria.porcentaje.toFixed(1)} %`,
        `${formatearBytes(memoria.usado)} de ${formatearBytes(memoria.total)}`
            + ` · swap ${memoria.swap_porcentaje ?? "—"} %`,
        Number(memoria.porcentaje),
    ));

    metricasSistema.appendChild(crearMetrica(
        "Disco del sistema",
        disco.porcentaje === null || disco.porcentaje === undefined
            ? "—"
            : `${disco.porcentaje.toFixed(1)} %`,
        `${formatearBytes(disco.usado)} de ${formatearBytes(disco.total)}`
            + ` · libre ${formatearBytes(disco.libre)}`,
        Number(disco.porcentaje),
    ));

    metricasSistema.appendChild(crearMetrica(
        "Red",
        `↑ ${formatearBytes(red.envio_bps)}/s`,
        `↓ ${formatearBytes(red.recepcion_bps)}/s · `
            + `total ↑ ${formatearBytes(red.enviado)} ↓ ${formatearBytes(red.recibido)}`,
    ));

    metricasSistema.appendChild(crearMetrica(
        "Uptime",
        formatearDuracion(datos.uptime_s),
        `Proceso: ${formatearDuracion(proceso.uptime_s)} · PID ${proceso.pid ?? "—"}`,
    ));

    metricasSistema.appendChild(crearMetrica(
        "Proceso backend",
        `${Number(proceso.cpu_porcentaje ?? 0).toFixed(1)} % CPU`,
        `${formatearBytes(proceso.memoria)} RAM · ${proceso.hilos ?? "—"} hilos`,
        Number(proceso.cpu_porcentaje),
    ));

    metricasSistema.appendChild(crearMetrica(
        "Base de datos",
        formatearBytes(baseDatos.bytes),
        `${baseDatos.filas ?? "—"} mediciones · `
            + `${respaldos.cantidad ?? 0} respaldos (${formatearBytes(respaldos.bytes)})`,
    ));

    metricasSistema.appendChild(crearMetrica(
        "Último respaldo",
        respaldos.cuando ? formatearFecha(respaldos.cuando) : "Sin copias",
        respaldos.ultimo || "Todavía no se generó ninguna copia",
    ));

    if (panelNota) {
        const alertas = Array.isArray(datos.alertas) ? datos.alertas : [];
        panelNota.textContent = alertas.length
            ? `Avisos: ${alertas.join(" · ")}`
            : `Snapshot: ${formatearFecha(datos.cuando)}`;
        panelNota.classList.toggle("nota-alerta", alertas.length > 0);
    }
}

async function cargarMetricas() {
    if (!sesionActual) return;
    try {
        const respuesta = await fetch(URL_SISTEMA, {
            cache: "no-store",
            credentials: "same-origin",
        });
        if (respuesta.status === 401) {
            await verificarSesion();
            return;
        }
        if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
        renderMetricas(await respuesta.json());
    } catch (error) {
        console.warn("[SISTEMA] No se pudieron cargar las métricas:", error.message);
    }
}

function conectarSistemaWS() {
    if (!sesionActual) return;
    if (socketSistema &&
        (socketSistema.readyState === WebSocket.OPEN ||
         socketSistema.readyState === WebSocket.CONNECTING)) {
        return;
    }

    const protocolo = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocolo}//${window.location.host}/ws/sistema`;

    try {
        socketSistema = new WebSocket(url);
    } catch (error) {
        console.warn("[SISTEMA] No se pudo abrir el WebSocket:", error.message);
        return;
    }

    socketSistema.onmessage = (evento) => {
        try {
            renderMetricas(JSON.parse(evento.data));
        } catch (error) {
            console.error("[SISTEMA] Mensaje inválido:", error);
        }
    };

    socketSistema.onclose = (evento) => {
        socketSistema = null;
        if (!sesionActual) return;

        if (evento.code === 1008) {
            // La sesión venció o la cookie ya no es válida.
            verificarSesion();
            return;
        }

        temporizadorSistema = setTimeout(() => {
            if (sesionActual) conectarSistemaWS();
        }, 3000);
    };

    socketSistema.onerror = () => {
        // onclose se encarga de reintentar.
    };
}

async function cargarRespaldos() {
    if (!listaRespaldos || !sesionActual) return;
    try {
        const respuesta = await fetch(URL_RESPALDOS, {
            cache: "no-store",
            credentials: "same-origin",
        });
        if (respuesta.status === 401) return verificarSesion();
        if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);

        const datos = await respuesta.json();
        const copias = Array.isArray(datos.respaldos) ? datos.respaldos : [];

        listaRespaldos.replaceChildren();
        if (!copias.length) {
            const item = document.createElement("li");
            item.textContent = "Sin copias todavía.";
            listaRespaldos.appendChild(item);
            return;
        }

        copias.forEach(copia => {
            const item = document.createElement("li");
            const nombre = document.createElement("strong");
            nombre.textContent = copia.archivo;
            const detalle = document.createElement("span");
            detalle.textContent =
                `${formatearBytes(copia.bytes)} · ${formatearFecha(copia.modificado)}`;
            item.append(nombre, detalle);
            listaRespaldos.appendChild(item);
        });
    } catch (error) {
        console.warn("[RESPALDOS] No se pudieron listar:", error.message);
    }
}

async function cargarAuditoria() {
    if (!listaAuditoria || !sesionActual) return;
    try {
        const respuesta = await fetch(URL_AUDITORIA, {
            cache: "no-store",
            credentials: "same-origin",
        });
        if (respuesta.status === 401) return verificarSesion();
        if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);

        const datos = await respuesta.json();
        const eventos = Array.isArray(datos.eventos) ? datos.eventos : [];

        listaAuditoria.replaceChildren();
        if (!eventos.length) {
            const item = document.createElement("li");
            item.textContent = "Sin eventos registrados.";
            listaAuditoria.appendChild(item);
            return;
        }

        eventos.slice(0, 25).forEach(evento => {
            const item = document.createElement("li");
            if (evento.exito === false) item.classList.add("evento-fallido");

            const titulo = document.createElement("strong");
            titulo.textContent = evento.evento;

            const detalle = document.createElement("span");
            detalle.textContent =
                `${formatearFecha(evento.cuando)} · ${evento.usuario || "—"}`
                + ` · ${evento.ip || "—"}`;

            item.append(titulo, detalle);
            listaAuditoria.appendChild(item);
        });
    } catch (error) {
        console.warn("[AUDITORIA] No se pudo cargar:", error.message);
    }
}

async function crearRespaldoManual() {
    if (!btnRespaldoAhora || !sesionActual) return;

    btnRespaldoAhora.disabled = true;
    btnRespaldoAhora.textContent = "Respaldando…";

    try {
        const respuesta = await fetch(URL_RESPALDOS, {
            method: "POST",
            credentials: "same-origin",
        });
        const cuerpo = await respuesta.json().catch(() => ({}));

        if (respuesta.status === 401) {
            await verificarSesion();
            return;
        }
        if (!respuesta.ok) {
            throw new Error(cuerpo.detail || `HTTP ${respuesta.status}`);
        }

        if (panelNota) {
            panelNota.textContent =
                `Respaldo creado: ${cuerpo.archivo} · `
                + `${formatearBytes(cuerpo.bytes)} · `
                + `${cuerpo.filas} filas · integridad ${cuerpo.verificacion}`;
            panelNota.classList.remove("nota-alerta");
        }

        await Promise.all([cargarRespaldos(), cargarMetricas(), cargarAuditoria()]);
    } catch (error) {
        if (panelNota) {
            panelNota.textContent = `No se pudo crear el respaldo: ${error.message}`;
            panelNota.classList.add("nota-alerta");
        }
    } finally {
        btnRespaldoAhora.disabled = false;
        btnRespaldoAhora.textContent = "Respaldar ahora";
    }
}

function alternarPanel() {
    if (!sesionActual) {
        abrirModalLogin();
        return;
    }
    if (!panelAdmin) return;
    panelAdmin.hidden = !panelAdmin.hidden;
    if (!panelAdmin.hidden) {
        panelAdmin.scrollIntoView({
            behavior: reduceMotion.matches ? "auto" : "smooth",
            block: "start",
        });
    }
}

function inicializarAdministracion() {
    if (btnSesion) btnSesion.addEventListener("click", alternarPanel);
    if (formLogin) formLogin.addEventListener("submit", iniciarSesion);
    if (btnCerrarLogin) btnCerrarLogin.addEventListener("click", cerrarModalLogin);
    if (btnSalir) btnSalir.addEventListener("click", cerrarSesionAdmin);
    if (btnRespaldoAhora) {
        btnRespaldoAhora.addEventListener("click", crearRespaldoManual);
    }
    if (btnVerPassword && loginPassword) {
        btnVerPassword.addEventListener("click", () => {
            const visible = loginPassword.type === "text";
            loginPassword.type = visible ? "password" : "text";
            btnVerPassword.textContent = visible ? "Mostrar" : "Ocultar";
            btnVerPassword.setAttribute("aria-pressed", String(!visible));
        });
    }

    if (modalLogin) {
        modalLogin.querySelectorAll("[data-cerrar-login]").forEach(elemento => {
            elemento.addEventListener("click", cerrarModalLogin);
        });
    }

    document.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape" && modalLogin && !modalLogin.hidden) {
            cerrarModalLogin();
        }
    });

    verificarSesion();
}

// ------------------------------------------------------------
// HUEVOS DE PASCUA (ocultos)
// ------------------------------------------------------------

function inicializarHuevosDePascua() {
    // ACME Corporation: 7 clics seguidos sobre el título.
    // THX en celular: mantener presionado el título ~2 segundos.
    const titulo = document.querySelector("h1");
    const credito = document.getElementById("creditoOculto");
    let clicsTitulo = 0;
    let timerTitulo = null;
    let timerThxPress = null;
    if (titulo && credito) {
        titulo.style.cursor = "default";
        titulo.addEventListener("click", () => {
            clicsTitulo += 1;
            clearTimeout(timerTitulo);
            timerTitulo = setTimeout(() => { clicsTitulo = 0; }, 1500);
            if (clicsTitulo >= 7) {
                clicsTitulo = 0;
                credito.classList.toggle("visible");
                credito.setAttribute("aria-hidden", credito.classList.contains("visible") ? "false" : "true");
            }
        });

        const iniciarPressThx = () => {
            clearTimeout(timerThxPress);
            timerThxPress = setTimeout(() => {
                timerThxPress = null;
                clicsTitulo = 0; // evita activar el crédito por mantener presionado
                reproducirThxDeepNote();
            }, 2000);
        };
        const cancelarPressThx = () => {
            clearTimeout(timerThxPress);
            timerThxPress = null;
        };

        titulo.addEventListener("pointerdown", iniciarPressThx);
        titulo.addEventListener("pointerup", cancelarPressThx);
        titulo.addEventListener("pointerleave", cancelarPressThx);
        titulo.addEventListener("pointercancel", cancelarPressThx);
    }

    // THX Deep Note (sintetizada): escribir "thx" fuera de campos de texto.
    let bufferTeclas = "";
    document.addEventListener("keydown", (evento) => {
        const tag = (evento.target && evento.target.tagName || "").toLowerCase();
        if (tag === "input" || tag === "textarea" || tag === "select" || evento.isComposing) return;
        if (evento.ctrlKey || evento.metaKey || evento.altKey) return;
        if (evento.key.length !== 1) return;
        bufferTeclas = (bufferTeclas + evento.key.toLowerCase()).slice(-3);
        if (bufferTeclas === "thx") {
            bufferTeclas = "";
            reproducirThxDeepNote();
        }
    });
}

const THX_AUDIO_RUTA = "/frontend/assets/thx.mp3";
let audioThx = null;

function reproducirThxDeepNote() {
    try {
        if (!audioThx) {
            audioThx = new Audio(THX_AUDIO_RUTA);
            audioThx.preload = "auto";
            audioThx.volume = 1.0;
        }

        // Si ya estaba sonando, reinicia desde el principio.
        audioThx.pause();
        audioThx.currentTime = 0;

        const promesa = audioThx.play();
        if (promesa && typeof promesa.catch === "function") {
            promesa.catch(error => {
                console.warn("[THX] No se pudo reproducir el audio:", error);
            });
        }
    } catch (error) {
        console.warn("[THX] No se pudo reproducir el audio:", error);
    }
}

// ------------------------------------------------------------
// INICIO
// ------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
    console.log("[SYSTEM] Iniciando dashboard...");
    construirDashboard();
    if (dashboard) dashboard.classList.add("entrando");
    conectarWebSocket();
    cargarHistorial();
    inicializarAdministracion();
    inicializarHuevosDePascua();
    setInterval(revisarEstado, CHECK_ESTADO_MS);
    setInterval(cargarHistorial, CARGAR_HISTORIAL_MS);
});
