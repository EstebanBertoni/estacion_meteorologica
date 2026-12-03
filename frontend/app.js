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
const HISTORIA_MAX = 40;

// Intervalo de revisión del estado (stale/offline).
const CHECK_ESTADO_MS = 5000;

// Intervalo de refresco del histórico usado por el detalle.
const CARGAR_HISTORIAL_MS = 15000;

// Persistencia del tema claro/oscuro.
const TEMA_KEY = "estacion-meteo-tema";

// Ruta relativa: el dashboard se sirve desde el mismo backend.
const URL_HISTORIAL = "/api/v1/historial?limite=10";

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
    { clave: "Max_viento",         titulo: "Velocidad Maxima de viento", unidad: "Km/h", decimales: 2, color:"var(--brand-3)", grupo: "Viento",   ayuda:"Máximo diario del modelo Open-Meteo"},

    { clave: "lux",                titulo: "Luz", unidad: " lx", decimales: 2, color:"var(--brand-4)", grupo: "Luz", ayuda: "Iluminancia medida por el BH1750 (sensor local)"},

    { clave: "dia",                titulo: "Salida del sol",        unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Dia",     ayuda: "Horario de la salida del sol"},
    { clave: "noche",              titulo: "Puesta del sol",        unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Dia",     ayuda: "Horario de la puesta del sol"},
    { clave: "lunar",              titulo: "Fase Lunar",            unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Dia",     ayuda: "Fase lunar activa"},
    { clave: "h_solar",            titulo: "Hora solar",            unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Dia",     ayuda: "Hora solar actual"},
    { clave: "med-solar",          titulo: "Mediodia solar",        unidad: "",  decimales: 0, color:"var(--brand-4)",         grupo: "Dia",     ayuda: "Hora del mediodia solar"},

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
    vel_viento: "viento_velocidad",
    raf_viento: "viento_rafaga",
    lluvia_mm_h: "lluvia_mm_h",
};

// Salida del MODELO Open-Meteo, nunca medición instrumental local.
const CLAVES_MODELO = new Set([
    "lluvia_mm_h", "acum_lluvia", "prob_lluvia",
    "vel_viento", "raf_viento", "Max_viento",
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
    const fecha = new Date(valor);
    if (Number.isNaN(fecha.getTime())) return String(valor);

    return fecha.toLocaleString("es-AR", {
        dateStyle: "short",
        timeStyle: "medium",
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
        actualizarTendencia(el, valor);
        actualizarSparkline(el, valor);
        actualizarRango(el, valoresSerie(def.clave));
    });

    // Quitar el esqueleto de carga al primer dato real
    if (dashboard) dashboard.classList.remove("loading");

    // Footer: última medición (timestamp de adquisición o recepción)
    const lastUpdate = document.getElementById("last-update");
    if (lastUpdate && datos.timestamp) {
        const origen =
            datos.fuente_sensores === "open-meteo (fallback)"
                ? " · fallback Open-Meteo"
                : "";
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
}

if (alertasCerrar) {
    alertasCerrar.addEventListener("click", () => {
        if (!alertasDiv) return;
        alertasDiv.hidden = true;
        // firmaAlertas se conserva: si no cambia la lista, no reaparece.
    });
}

function actualizarValor(el, valor) {
    if (!esNumero(valor)) {
        el.val.textContent = "--";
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
    const minimo = serie.length ? Math.min(...serie) : valor;
    const maximo = serie.length ? Math.max(...serie) : valor;

    const datos = [
        ["Último", valor === null ? "--" : `${formatear(valor, def.decimales)}${def.unidad}`],
        ["Mínimo", minimo === null ? "--" : `${formatear(minimo, def.decimales)}${def.unidad}`],
        ["Máximo", maximo === null ? "--" : `${formatear(maximo, def.decimales)}${def.unidad}`],
        ["Muestras", String(serie.length)],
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
    if (!serie.length && valor === null) {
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
    const paso = serie.length <= 6 ? 1 : 2;
    serie.forEach((valor, indice) => {
        if (indice % paso !== 0 && indice !== serie.length - 1) return;
        const hora = filas[indice]?.fecha_hora
            ? String(filas[indice].fecha_hora).slice(11, 19)
            : "—";
        svg += `<text x="${x(indice).toFixed(1)}" y="${alto - 26}" text-anchor="middle" font-size="10" style="fill: var(--sub)">${hora}</text>`;
    });
    svg += `<text x="${ancho / 2}" y="${alto - 6}" text-anchor="middle" font-size="11" style="fill: var(--sub)">hora UTC</text>`;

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
        fecha.textContent = fila.fecha_hora ?? "—";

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
// INICIO
// ------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
    console.log("[SYSTEM] Iniciando dashboard...");
    construirDashboard();
    if (dashboard) dashboard.classList.add("entrando");
    conectarWebSocket();
    cargarHistorial();
    setInterval(revisarEstado, CHECK_ESTADO_MS);
    setInterval(cargarHistorial, CARGAR_HISTORIAL_MS);
});
