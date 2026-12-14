// Cliente web de ChatCorp.
// - El token se guarda SOLO en memoria (una variable), nunca en localStorage.
// - Todo texto recibido se inserta con textContent: el navegador nunca lo interpreta como HTML.
// - Los formularios se validan aquí para avisar al instante, pero el servidor vuelve a validar todo.
"use strict";

const $ = (id) => document.getElementById(id);
const MAX_TEXTO = 1000;
const ROLES = { estandar: "Estándar", admin: "Administrador" };
const SEDES = { matriz: "Matriz", sucursal: "Sucursal" };
const SEDES_LARGAS = { matriz: "Matriz (Quito)", sucursal: "Sucursal (Sangolquí)" };

const estado = {
  token: null, expiraEn: 0, yo: null,
  canal: "general", nombreCanal: "#general", tipoCanal: "publico",
  ultimoId: 0, ultimoDia: "", vistos: {}, canales: [],
  sondeo: null, renovacion: null, ultimaActividad: Date.now(), enviando: false,
};

// ======================================================================== utilidades

function aviso(id, texto, ok = false) {
  const el = $(id);
  el.textContent = texto || "";
  el.classList.toggle("ok", ok);
}

function errorCampo(inputId, mensaje) {
  const input = $(inputId);
  const p = $(inputId + "-error");
  if (p) p.textContent = mensaje || "";
  if (mensaje) input.setAttribute("aria-invalid", "true");
  else input.removeAttribute("aria-invalid");
  return !mensaje;
}

function cargando(boton, activo) {
  boton.disabled = activo;
  boton.classList.toggle("cargando", activo);
  boton.setAttribute("aria-busy", String(activo));
}

// El servidor guarda el texto escapado (&lt;script&gt;); se pasa a texto plano sin ejecutar nada.
function decodificar(s) {
  return new DOMParser().parseFromString(s, "text/html").documentElement.textContent;
}

function capitalizar(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }

async function api(ruta, opciones = {}) {
  const cab = opciones.headers || {};
  if (estado.token) cab["Authorization"] = "Bearer " + estado.token;
  let resp;
  try {
    resp = await fetch(ruta, { ...opciones, headers: cab });
  } catch (_) {
    $("aviso-red").hidden = false;
    throw Object.assign(new Error("No hay conexión con el servidor. Revise su red e intente de nuevo."), { status: 0 });
  }
  $("aviso-red").hidden = true;
  let datos = null;
  try { datos = await resp.json(); } catch (_) { /* respuesta sin cuerpo JSON */ }
  if (resp.status === 401 && estado.token && !ruta.startsWith("/auth/")) {
    cerrarLocal("Su sesión expiró. Inicie sesión de nuevo.");
  }
  if (!resp.ok) {
    let msg = datos && datos.detail;
    if (!msg || typeof msg !== "string") msg = mensajePorEstado(resp.status);
    throw Object.assign(new Error(msg), { status: resp.status, errores: (datos && datos.errores) || {} });
  }
  return datos;
}

function mensajePorEstado(st) {
  if (st === 429) return "Demasiados intentos. Espere un momento e intente de nuevo.";
  if (st === 413) return "El contenido es demasiado grande.";
  if (st >= 500) return "El servidor tuvo un problema. Intente de nuevo en unos segundos.";
  return "No se pudo completar la acción (código " + st + ").";
}

// ======================================================================== validaciones

function validarUsuario(v) {
  if (!v) return "Escriba un nombre de usuario.";
  if (v.includes("@")) return "Escriba un nombre de usuario (por ejemplo, ana.perez), no un correo electrónico.";
  if (/\s/.test(v)) return "El usuario no puede tener espacios. Use un punto: ana.perez";
  if (/[áéíóúüñ]/i.test(v)) return "El usuario no puede tener tildes ni ñ (use, por ejemplo, jose.nunez).";
  if (v.length < 3 || v.length > 32) return "El usuario debe tener entre 3 y 32 caracteres.";
  if (!/^[a-z]/.test(v)) return "El usuario debe empezar con una letra.";
  if (!/^[a-z][a-z0-9]*([._-][a-z0-9]+)*$/.test(v))
    return "Use solo letras, números y un punto, guion o guion bajo entre palabras (sin repetirlos ni ponerlos al final).";
  return "";
}

function reglasClave(clave, usuario) {
  const partes = (usuario || "").split(/[._-]/).filter((p) => p.length >= 4);
  const baja = clave.toLowerCase();
  return {
    largo: clave.length >= 10,
    mayus: /[A-ZÁÉÍÓÚÑ]/.test(clave),
    minus: /[a-záéíóúñ]/.test(clave),
    numero: /\d/.test(clave),
    usuario: !usuario || (!baja.includes(usuario) && !partes.some((p) => baja.includes(p))),
  };
}

function pintarReglas() {
  const r = reglasClave($("reg-clave").value, $("reg-usuario").value.trim().toLowerCase());
  document.querySelectorAll("#reg-reglas li").forEach((li) => {
    const ok = r[li.dataset.regla];
    li.classList.toggle("cumple", ok);
    li.setAttribute("aria-label", `${li.textContent}: ${ok ? "cumplido" : "pendiente"}`);
  });
  return Object.values(r).every(Boolean);
}

// ======================================================================== pestañas y formularios de acceso

function mostrarPestana(cual) {
  const login = cual === "login";
  $("tab-login").setAttribute("aria-selected", String(login));
  $("tab-registro").setAttribute("aria-selected", String(!login));
  $("tab-login").tabIndex = login ? 0 : -1;
  $("tab-registro").tabIndex = login ? -1 : 0;
  $("panel-login").hidden = !login;
  $("panel-registro").hidden = login;
  if (esEscritorio()) (login ? $("login-usuario") : $("reg-usuario")).focus();
}
$("tab-login").addEventListener("click", () => mostrarPestana("login"));
$("tab-registro").addEventListener("click", () => mostrarPestana("registro"));
document.querySelector(".pestanas").addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    mostrarPestana($("tab-login").getAttribute("aria-selected") === "true" ? "registro" : "login");
  }
});

// Mostrar / ocultar contraseña
document.querySelectorAll(".ver-clave").forEach((b) => {
  b.addEventListener("click", () => {
    const input = $(b.dataset.para);
    const ver = input.type === "password";
    input.type = ver ? "text" : "password";
    b.textContent = ver ? "Ocultar" : "Mostrar";
    b.setAttribute("aria-pressed", String(ver));
    b.setAttribute("aria-label", ver ? "Ocultar contraseña" : "Mostrar contraseña");
    input.focus();
  });
});

// Aviso de Bloq Mayús en los campos de contraseña
[["login-clave", "login-mayus"], ["reg-clave", "reg-mayus"], ["reg-clave2", "reg-mayus"]].forEach(([campo, avisoId]) => {
  const revisar = (e) => { if (e.getModifierState) $(avisoId).hidden = !e.getModifierState("CapsLock"); };
  $(campo).addEventListener("keydown", revisar);
  $(campo).addEventListener("keyup", revisar);
  $(campo).addEventListener("blur", () => { $(avisoId).hidden = true; });
});

// El usuario se escribe siempre en minúsculas y sin espacios al inicio
["login-usuario", "reg-usuario"].forEach((id) => {
  $(id).addEventListener("input", () => {
    const el = $(id);
    const pos = el.selectionStart;
    const limpio = el.value.toLowerCase().replace(/^\s+/, "");
    if (limpio !== el.value) { el.value = limpio; el.setSelectionRange(pos, pos); }
    errorCampo(id, "");
  });
});
$("reg-usuario").addEventListener("blur", () => {
  const v = $("reg-usuario").value.trim();
  if (v) errorCampo("reg-usuario", validarUsuario(v));
  pintarReglas();
});
$("reg-clave").addEventListener("input", () => { pintarReglas(); errorCampo("reg-clave", ""); });
$("reg-clave2").addEventListener("input", () => errorCampo("reg-clave2", ""));
$("reg-sede").addEventListener("change", () => errorCampo("reg-sede", ""));
$("login-clave").addEventListener("input", () => errorCampo("login-clave", ""));

$("form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  aviso("msg-login", "");
  const usuario = $("login-usuario").value.trim();
  const clave = $("login-clave").value;
  const ok1 = errorCampo("login-usuario", usuario ? "" : "Escriba su usuario.");
  const ok2 = errorCampo("login-clave", clave ? "" : "Escriba su contraseña.");
  if (!ok1 || !ok2) { (ok1 ? $("login-clave") : $("login-usuario")).focus(); return; }
  if (usuario.includes("@")) {
    errorCampo("login-usuario", "Inicie sesión con su nombre de usuario (por ejemplo, ana.perez), no con su correo.");
    $("login-usuario").focus();
    return;
  }
  const boton = $("btn-entrar");
  cargando(boton, true);
  try {
    const r = await api("/auth/login", {
      method: "POST", body: new URLSearchParams({ username: usuario, password: clave }),
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
    guardarToken(r);
    $("login-clave").value = "";
    await entrar();
  } catch (err) {
    aviso("msg-login", err.message);
    $("login-clave").select();
  } finally {
    cargando(boton, false);
  }
});

$("form-registro").addEventListener("submit", async (e) => {
  e.preventDefault();
  aviso("msg-registro", "");
  const usuario = $("reg-usuario").value.trim().toLowerCase();
  const clave = $("reg-clave").value;
  const clave2 = $("reg-clave2").value;
  const sede = $("reg-sede").value;

  const errores = {
    "reg-usuario": validarUsuario(usuario),
    "reg-clave": !clave ? "Escriba una contraseña."
      : clave !== clave.trim() ? "La contraseña no puede empezar ni terminar con espacios."
      : !pintarReglas() ? "La contraseña todavía no cumple los requisitos marcados con ○." : "",
    "reg-clave2": !clave2 ? "Repita la contraseña." : clave2 !== clave ? "Las contraseñas no coinciden." : "",
    "reg-sede": sede ? "" : "Seleccione la sede en la que trabaja.",
  };
  let primero = null;
  for (const [id, msg] of Object.entries(errores)) {
    if (!errorCampo(id, msg) && !primero) primero = id;
  }
  if (primero) { $(primero).focus(); return; }

  const boton = $("btn-registrar");
  cargando(boton, true);
  try {
    await api("/auth/register", {
      method: "POST", body: JSON.stringify({ username: usuario, password: clave, sede }),
      headers: { "Content-Type": "application/json" },
    });
    $("form-registro").reset();
    pintarReglas();
    mostrarPestana("login");
    $("login-usuario").value = usuario;
    aviso("msg-login", `Cuenta "${usuario}" creada. Escriba su contraseña para entrar.`, true);
    $("login-clave").focus();
  } catch (err) {
    // El servidor indica qué campo falló: el mensaje se muestra junto a ese campo.
    const mapa = { username: "reg-usuario", password: "reg-clave", sede: "reg-sede" };
    let ubicado = false;
    for (const [campo, msg] of Object.entries(err.errores || {})) {
      if (mapa[campo]) { errorCampo(mapa[campo], msg); if (!ubicado) $(mapa[campo]).focus(); ubicado = true; }
    }
    if (err.status === 409) { errorCampo("reg-usuario", err.message); $("reg-usuario").focus(); ubicado = true; }
    if (!ubicado) aviso("msg-registro", err.message);
  } finally {
    cargando(boton, false);
  }
});

// ======================================================================== sesión

function guardarToken(r) {
  estado.token = r.access_token;
  estado.expiraEn = Date.now() + (r.expires_in || 900) * 1000;
  clearTimeout(estado.renovacion);
  // Se renueva 2 minutos antes de vencer, solo si la persona estuvo activa;
  // una pestaña abandonada deja vencer la sesión (seguridad).
  const espera = Math.max(30, (r.expires_in || 900) - 120) * 1000;
  estado.renovacion = setTimeout(renovarSesion, espera);
}

async function renovarSesion() {
  if (!estado.token) return;
  const inactivo = Date.now() - estado.ultimaActividad > 15 * 60 * 1000;
  if (inactivo) {
    const aviso = $("aviso-sesion");
    aviso.textContent = "Su sesión está por vencer por inactividad. Mueva el ratón o escriba algo para continuar.";
    aviso.hidden = false;
    estado.renovacion = setTimeout(() => {
      if (Date.now() - estado.ultimaActividad > 15 * 60 * 1000) cerrarLocal("Su sesión se cerró por inactividad.");
      else renovarSesion();
    }, 100 * 1000);
    return;
  }
  try {
    guardarToken(await api("/auth/refresh", { method: "POST" }));
    $("aviso-sesion").hidden = true;
  } catch (_) {
    cerrarLocal("Su sesión expiró. Inicie sesión de nuevo.");
  }
}

["pointerdown", "keydown", "mousemove", "focus"].forEach((ev) =>
  window.addEventListener(ev, () => {
    estado.ultimaActividad = Date.now();
    if (!$("aviso-sesion").hidden && estado.token) renovarSesion();
  }, { passive: true }));

async function entrar() {
  estado.yo = await api("/api/me");
  const quien = $("quien");
  quien.replaceChildren();
  const nombre = document.createElement("strong");
  nombre.textContent = estado.yo.username;
  quien.append(nombre, ` · ${ROLES[estado.yo.rol] || estado.yo.rol} · ${SEDES_LARGAS[estado.yo.sede] || estado.yo.sede}`);
  $("sesion").hidden = false;
  $("vista-acceso").hidden = true;
  $("vista-chat").hidden = false;
  const esAdmin = estado.yo.rol === "admin";
  $("panel-admin").hidden = !esAdmin;
  $("vista-chat").classList.toggle("con-admin", esAdmin);
  estado.vistos = {};
  await Promise.all([cargarDirectorio(), cargarCanales(true)]);
  await cambiarCanal("general", "#general", "publico");
  estado.sondeo = setInterval(sondear, 2000);
  if (esAdmin) { cargarEstadisticas(); cargarUsuarios(); }
  if (esEscritorio()) $("texto").focus();
}

function cerrarLocal(motivo) {
  clearInterval(estado.sondeo);
  clearTimeout(estado.renovacion);
  Object.assign(estado, { token: null, yo: null, ultimoId: 0, ultimoDia: "", vistos: {}, canales: [] });
  $("sesion").hidden = true;
  $("vista-chat").hidden = true;
  $("aviso-sesion").hidden = true;
  $("vista-acceso").hidden = false;
  $("mensajes").replaceChildren();
  $("texto").value = "";
  actualizarContador();
  document.title = "ChatCorp – Chat empresarial";
  mostrarPestana("login");
  aviso("msg-login", motivo || "", /correctamente/.test(motivo || ""));
}

$("btn-salir").addEventListener("click", async () => {
  try { await api("/auth/logout", { method: "POST" }); } catch (_) { /* igual se cierra localmente */ }
  cerrarLocal("Sesión cerrada correctamente.");
});

$("btn-tamano").addEventListener("click", (e) => {
  const grande = document.body.classList.toggle("grande");
  e.currentTarget.setAttribute("aria-pressed", String(grande));
  e.currentTarget.title = grande ? "Volver al tamaño normal de letra" : "Aumentar el tamaño de la letra";
});

// ======================================================================== canales

function descripcionCanal(id, tipo, nombre) {
  if (tipo === "privado") return `Chat privado: solo usted y ${nombre.replace("@", "")} pueden leerlo.`;
  if (id === "sede-matriz") return "Visible solo para el personal de la Matriz y la administración.";
  if (id === "sede-sucursal") return "Visible solo para el personal de la Sucursal y la administración.";
  return "Visible para todo el personal de las dos sedes.";
}

async function cargarCanales(inicial = false) {
  const canales = await api("/api/channels");
  estado.canales = canales;
  if (inicial) canales.forEach((c) => { estado.vistos[c.id] = c.ultimo_id; });
  const publicos = $("lista-canales"), privados = $("lista-privados");
  publicos.replaceChildren(); privados.replaceChildren();
  let totalNoLeidos = 0;
  for (const c of canales) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.dataset.id = c.id;
    const nombre = document.createElement("span");
    nombre.textContent = c.nombre;
    b.appendChild(nombre);
    const nuevos = c.id !== estado.canal && c.ultimo_id > (estado.vistos[c.id] || 0);
    if (nuevos) {
      totalNoLeidos++;
      b.classList.add("no-leido");
      const ins = document.createElement("span");
      ins.className = "insignia";
      ins.textContent = "nuevo";
      b.appendChild(ins);
      b.setAttribute("aria-label", `${c.nombre}, mensajes nuevos`);
    }
    b.setAttribute("aria-current", String(c.id === estado.canal));
    b.addEventListener("click", () => cambiarCanal(c.id, c.nombre, c.tipo));
    li.appendChild(b);
    (c.tipo === "privado" ? privados : publicos).appendChild(li);
  }
  $("sin-privados").hidden = privados.children.length > 0;
  document.title = (totalNoLeidos ? `(${totalNoLeidos}) ` : "") + "ChatCorp – Chat empresarial";
}

async function cargarDirectorio() {
  const sel = $("dm-con");
  const elegido = sel.value;
  sel.replaceChildren(new Option("Elija un compañero", "", true, !elegido));
  sel.options[0].disabled = true;
  try {
    const usuarios = await api("/users/directory");
    const otros = usuarios.filter((u) => u.username !== estado.yo.username);
    if (!otros.length) sel.options[0].textContent = "Todavía no hay otros usuarios";
    for (const u of otros) {
      const o = new Option(`${u.username} (${SEDES[u.sede] || u.sede})`, u.username);
      if (u.username === elegido) o.selected = true;
      sel.appendChild(o);
    }
  } catch (_) { sel.options[0].textContent = "No se pudo cargar la lista"; }
}
$("dm-con").addEventListener("focus", cargarDirectorio);

$("form-dm").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!$("dm-con").value) { aviso("msg-chat", "Elija con quién quiere abrir el chat privado."); $("dm-con").focus(); return; }
  try {
    const c = await api("/api/dm", { method: "POST", body: JSON.stringify({ con: $("dm-con").value }),
      headers: { "Content-Type": "application/json" } });
    $("dm-con").selectedIndex = 0;
    await cambiarCanal(c.id, c.nombre, "privado");
    await cargarCanales();
    $("texto").focus();
  } catch (err) { aviso("msg-chat", err.message); }
});

async function cambiarCanal(id, nombre, tipo) {
  Object.assign(estado, { canal: id, nombreCanal: nombre, tipoCanal: tipo || "publico", ultimoId: 0, ultimoDia: "" });
  $("titulo-canal").textContent = nombre;
  $("desc-canal").textContent = descripcionCanal(id, estado.tipoCanal, nombre);
  $("mensajes").replaceChildren();
  $("vacio-canal").hidden = true;
  aviso("msg-chat", "");
  document.querySelectorAll(".lista-canales button").forEach((b) => b.setAttribute("aria-current", String(b.dataset.id === id)));
  // La administración no puede borrar chats privados: el botón ni se ofrece.
  $("btn-borrar").disabled = estado.tipoCanal === "privado";
  $("btn-borrar").title = estado.tipoCanal === "privado" ? "Los chats privados no se pueden borrar desde la administración" : "";
  await sondear();
  await cargarCanales();
}

// ======================================================================== mensajes

const fmtHora = new Intl.DateTimeFormat("es-EC", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const fmtCorto = new Intl.DateTimeFormat("es-EC", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const fmtDia = new Intl.DateTimeFormat("es-EC", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

function etiquetaDia(fecha) {
  const hoy = new Date(); const ayer = new Date(); ayer.setDate(hoy.getDate() - 1);
  const mismo = (a, b) => a.toDateString() === b.toDateString();
  if (mismo(fecha, hoy)) return "Hoy";
  if (mismo(fecha, ayer)) return "Ayer";
  return capitalizar(fmtDia.format(fecha));
}

function pintar(m) {
  const fecha = new Date(m.creado);
  const dia = fecha.toDateString();
  const lista = $("mensajes");
  if (dia !== estado.ultimoDia) {
    estado.ultimoDia = dia;
    const sep = document.createElement("li");
    sep.className = "separador-dia";
    sep.setAttribute("role", "separator");
    const s = document.createElement("span");
    s.textContent = etiquetaDia(fecha);
    sep.appendChild(s);
    lista.appendChild(sep);
  }
  const li = document.createElement("li");
  li.className = "mensaje" + (m.autor === estado.yo.username ? " propio" : "");
  const cab = document.createElement("div");
  cab.className = "cab";
  const autor = document.createElement("span");
  autor.className = "autor";
  autor.textContent = m.autor === estado.yo.username ? `${m.autor} (usted)` : m.autor;
  const sede = document.createElement("span");
  sede.className = "sede";
  sede.textContent = SEDES[m.sede] || m.sede;
  const hora = document.createElement("time");
  hora.className = "hora";
  hora.dateTime = m.creado;
  hora.textContent = fmtHora.format(fecha);
  hora.title = fecha.toLocaleString("es-EC");
  cab.append(autor, sede, hora);
  const texto = document.createElement("span");
  texto.className = "texto";
  texto.textContent = decodificar(m.texto);
  li.append(cab, texto);
  lista.appendChild(li);
}

let contadorSondeo = 0;
async function sondear() {
  if (!estado.token) return;
  const canal = estado.canal;
  try {
    const msgs = await api(`/api/messages?canal=${encodeURIComponent(canal)}&desde=${estado.ultimoId}`);
    if (canal !== estado.canal) return;
    const lista = $("mensajes");
    const alFinal = lista.scrollTop + lista.clientHeight >= lista.scrollHeight - 40;
    for (const m of msgs) { pintar(m); estado.ultimoId = Math.max(estado.ultimoId, m.id); }
    estado.vistos[canal] = Math.max(estado.vistos[canal] || 0, estado.ultimoId);
    $("vacio-canal").hidden = lista.children.length > 0;
    if (msgs.length && (alFinal || msgs.some((m) => m.autor === estado.yo.username))) lista.scrollTop = lista.scrollHeight;
    if (++contadorSondeo % 3 === 0) await cargarCanales(); // insignias de "nuevo" en otros canales
  } catch (err) {
    if (err.status === 403) aviso("msg-chat", err.message);
  }
}

function actualizarContador() {
  const n = [...$("texto").value].length;
  const c = $("contador");
  c.textContent = `${n} / ${MAX_TEXTO}`;
  c.classList.toggle("cerca", n > MAX_TEXTO * 0.9 && n <= MAX_TEXTO);
  c.classList.toggle("excede", n > MAX_TEXTO);
  $("btn-enviar").disabled = !$("texto").value.trim() || n > MAX_TEXTO || estado.enviando;
  if (n > MAX_TEXTO) $("texto").setAttribute("aria-invalid", "true");
  else $("texto").removeAttribute("aria-invalid");
}
$("texto").addEventListener("input", () => { actualizarContador(); if ($("msg-chat").textContent) aviso("msg-chat", ""); });

$("form-mensaje").addEventListener("submit", async (e) => {
  e.preventDefault();
  const texto = $("texto").value;
  if (!texto.trim() || estado.enviando) return;
  if ([...texto].length > MAX_TEXTO) {
    aviso("msg-chat", `El mensaje tiene ${[...texto].length} caracteres; el máximo es ${MAX_TEXTO}. Divídalo en varios mensajes.`);
    return;
  }
  estado.enviando = true;
  const boton = $("btn-enviar");
  cargando(boton, true);
  try {
    await api("/api/messages", { method: "POST", body: JSON.stringify({ canal: estado.canal, texto }),
      headers: { "Content-Type": "application/json" } });
    $("texto").value = "";      // solo se borra si el servidor lo guardó
    aviso("msg-chat", "");
    await sondear();
  } catch (err) {
    aviso("msg-chat", err.message); // el texto se conserva para no perder lo escrito
  } finally {
    estado.enviando = false;
    cargando(boton, false);
    actualizarContador();
    if (esEscritorio()) $("texto").focus();
  }
});

$("texto").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("form-mensaje").requestSubmit(); }
});

// ======================================================================== administración

const ETIQUETAS_STATS = [
  ["usuarios_activos", "Usuarios activos"], ["usuarios_registrados", "Usuarios registrados"],
  ["mensajes_almacenados", "Mensajes guardados"], ["logins_exitosos", "Inicios de sesión"],
  ["logins_fallidos", "Intentos fallidos"], ["bloqueos", "Cuentas bloqueadas"],
  ["accesos_denegados", "Accesos denegados"], ["errores_5xx", "Errores del servidor"],
];

async function cargarEstadisticas() {
  try {
    const [a, c] = await Promise.all([api("/admin/stats"), api("/api/admin/metrics")]);
    const datos = { ...a, ...c };
    const dl = $("stats");
    dl.replaceChildren();
    for (const [clave, etiqueta] of ETIQUETAS_STATS) {
      if (!(clave in datos)) continue;
      const d = document.createElement("div");
      const dt = document.createElement("dt"); dt.textContent = etiqueta;
      const dd = document.createElement("dd"); dd.textContent = Number(datos[clave]).toLocaleString("es-EC");
      d.append(dt, dd); dl.appendChild(d);
    }
    const sedes = a.por_sede || {};
    const d = document.createElement("div");
    const dt = document.createElement("dt"); dt.textContent = "Por sede";
    const dd = document.createElement("dd");
    dd.textContent = `Matriz ${sedes.matriz || 0} · Sucursal ${sedes.sucursal || 0}`;
    dd.classList.add("pequeno");
    d.append(dt, dd); dl.appendChild(d);
    aviso("msg-admin", `Actualizado a las ${fmtHora.format(new Date())}.`, true);
  } catch (err) { aviso("msg-admin", err.message); }
}
$("btn-stats").addEventListener("click", () => { cargarEstadisticas(); cargarUsuarios(); });

async function cargarUsuarios() {
  let usuarios;
  try { usuarios = await api("/admin/users"); } catch (err) { aviso("msg-admin", err.message); return; }
  const tb = $("tabla-usuarios");
  tb.replaceChildren();
  for (const u of usuarios) {
    const tr = document.createElement("tr");
    const td = (txt) => { const c = document.createElement("td"); c.textContent = txt; return c; };
    tr.append(td(u.username), td(SEDES[u.sede] || u.sede));

    const tdRol = document.createElement("td");
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", `Rol de ${u.username}`);
    for (const [v, t] of Object.entries(ROLES)) sel.appendChild(new Option(t, v, false, u.rol === v));
    sel.disabled = u.username === estado.yo.username;
    if (sel.disabled) sel.title = "No puede cambiar su propio rol";
    sel.addEventListener("change", async () => {
      const nuevo = sel.value;
      if (!window.confirm(`¿Cambiar el rol de ${u.username} a ${ROLES[nuevo]}?`)) { sel.value = u.rol; return; }
      try {
        await api(`/admin/users/${encodeURIComponent(u.username)}/role`, { method: "PATCH",
          body: JSON.stringify({ rol: nuevo }), headers: { "Content-Type": "application/json" } });
        aviso("msg-admin", `${u.username} ahora es ${ROLES[nuevo]}.`, true);
        u.rol = nuevo;
      } catch (err) { sel.value = u.rol; aviso("msg-admin", err.message); }
    });
    tdRol.appendChild(sel);

    const tdEstado = document.createElement("td");
    const b = document.createElement("button");
    b.type = "button";
    const pintarEstado = () => {
      b.textContent = u.activo ? "Activo" : "Inactivo";
      b.className = u.activo ? "" : "estado-inactivo";
      b.setAttribute("aria-label", `${u.username}: ${u.activo ? "activo, pulse para desactivar" : "inactivo, pulse para activar"}`);
    };
    pintarEstado();
    b.disabled = u.username === estado.yo.username;
    b.addEventListener("click", async () => {
      const accion = u.activo ? "desactivar" : "activar";
      if (!window.confirm(`¿Seguro que desea ${accion} la cuenta de ${u.username}?`)) return;
      try {
        await api(`/admin/users/${encodeURIComponent(u.username)}/active?activo=${!u.activo}`, { method: "PATCH" });
        u.activo = u.activo ? 0 : 1;
        pintarEstado();
        aviso("msg-admin", `Cuenta de ${u.username} ${u.activo ? "activada" : "desactivada"}.`, true);
      } catch (err) { aviso("msg-admin", err.message); }
    });
    tdEstado.appendChild(b);

    const acceso = u.ultimo_acceso ? fmtCorto.format(new Date(u.ultimo_acceso)) : "Nunca";
    tr.append(tdRol, tdEstado, td(acceso));
    tb.appendChild(tr);
  }
}

$("btn-borrar").addEventListener("click", async () => {
  if (estado.tipoCanal === "privado") return;
  if (!window.confirm(`¿Borrar todo el historial de ${estado.nombreCanal}? No se puede deshacer y queda registrado en la auditoría.`)) return;
  try {
    const r = await api(`/api/admin/messages?canal=${encodeURIComponent(estado.canal)}`, { method: "DELETE" });
    aviso("msg-admin", `Se borraron ${r.borrados} ${r.borrados === 1 ? "mensaje" : "mensajes"} de ${estado.nombreCanal}.`, true);
    await cambiarCanal(estado.canal, estado.nombreCanal, estado.tipoCanal);
    cargarEstadisticas();
  } catch (err) { aviso("msg-admin", err.message); }
});

// ======================================================================== inicio
// En pantallas pequeñas no se da foco automático: abriría el teclado del teléfono
// y desplazaría la página sin que la persona lo pida.
const esEscritorio = () => window.matchMedia("(min-width: 761px)").matches;
pintarReglas();
actualizarContador();
if (esEscritorio()) $("login-usuario").focus();
