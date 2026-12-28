/* Panel de clientes. Los permisos los decide el servidor: aquí solo se muestra lo que él entrega. */
(function () {
  'use strict';
  var PERFIL = { consultor: 'Consultor', gerencia: 'Gerencia', administrador: 'Administrador', lectura: 'Lectura' };
  var ACTIVIDAD = { contrato: 'Contrato y anexos', datos: 'Datos de arranque', formulario: 'Formulario de arranque', reglas: 'Sesión de arranque y reglas' };
  var yo = null, lista = [], personas = [], nuevo = { tocado: false };
  function $(id) { return document.getElementById(id); }

  function h(tag, attrs) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === 'onclick' || k === 'onsubmit') e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? '' : v);
    });
    Array.prototype.slice.call(arguments, 2).forEach(function (x) {
      [].concat(x).forEach(function (y) { if (y || y === 0) e.appendChild(y.nodeType ? y : document.createTextNode(y)); });
    });
    return e;
  }

  function pedir(metodo, url, cuerpo) {
    return fetch(url, { method: metodo, credentials: 'same-origin',
      headers: cuerpo ? { 'Content-Type': 'application/json' } : {}, body: cuerpo ? JSON.stringify(cuerpo) : undefined })
      .catch(function () { throw new Error('No se pudo conectar con el servidor. Revise la VPN.'); })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error(j.error || 'El servidor respondió con el error ' + r.status + '.');
          return j;
        });
      });
  }

  function fecha(iso, hora) {
    if (!iso) return '—';
    var soloDia = /^\d{4}-\d{2}-\d{2}$/.test(iso), d = new Date(soloDia ? iso + 'T12:00:00' : iso);
    if (isNaN(d)) return '—';
    var o = { day: '2-digit', month: '2-digit', year: 'numeric' };
    if (hora) { o.hour = '2-digit'; o.minute = '2-digit'; o.hourCycle = 'h23'; }
    return d.toLocaleString('es-CO', o);
  }
  function plural(n, uno, varios) { return n + ' ' + (n === 1 ? uno : varios); }
  function tareas(c) { return c.avance.reduce(function (n, a) { return n + a.tareas; }, 0); }
  function ultima(c) { return c.avance.map(function (a) { return a.ultima || ''; }).sort().pop() || null; }
  function direccion(c, pagina) { return 'p/' + c.codigo + '/' + (pagina === 'taller' ? 'taller/' : ''); }
  function aviso(txt) {
    var t = $('toast'); t.firstElementChild.textContent = txt; t.hidden = false;
    clearTimeout(aviso.t); aviso.t = setTimeout(function () { t.hidden = true; }, 5000);
  }
  function error(caja, e) { caja.textContent = e ? e.message : ''; caja.hidden = !e; }
  function cabeza(sobre, titulo, texto, acciones) {
    return h('header', { class: 'ap-pagina' },
      h('div', { class: 'ap-pagina__titulo' }, h('span', { class: 'ap-antetitulo' }, sobre), h('h1', null, titulo), texto ? h('p', null, texto) : null),
      acciones ? h('div', { class: 'ap-acciones' }, acciones) : null);
  }
  function pintar() {
    var v = $('vista'); v.textContent = '';
    [].concat.apply([], arguments).forEach(function (x) { if (x) v.appendChild(x); });
  }

  function navegar() {
    var cod = decodeURIComponent(location.hash.slice(1)), nav = $('nav');
    nav.textContent = '';
    nav.appendChild(h('a', { href: '#', 'aria-current': cod ? null : 'page' }, h('span', null, 'Todos los clientes')));
    lista.forEach(function (c) { nav.appendChild(h('a', { href: '#' + c.codigo, 'aria-current': cod === c.codigo ? 'page' : null }, h('span', null, c.nombre))); });
    var c = lista.filter(function (x) { return x.codigo === cod; })[0];
    document.title = (c ? c.nombre : 'Clientes') + ' · Agneex Activa';
    if (c) verCliente(c); else verLista();
  }

  function verLista() {
    var boton = yo.gestiona ? h('button', { class: 'ap-btn ap-btn--primario', type: 'button', onclick: abrirNuevo }, 'Nuevo cliente') : null;
    var cab = cabeza('Agneex Activa', 'Clientes', null, boton);
    if (!lista.length) {
      return pintar(cab, h('div', { class: 'ap-panel' }, h('div', { class: 'ap-vacio' }, h('h2', null, 'Todavía no hay clientes'),
        h('p', null, yo.gestiona ? 'Cree el primero y asígnele un consultor.' : 'Cuando lo asignen a un cliente, aparecerá aquí.'))));
    }
    pintar(cab, h('div', { class: 'ap-tabla-marco' }, h('div', { class: 'ap-tabla-desplaza' }, h('table', { class: 'ap-tabla' },
      h('thead', null, h('tr', null, h('th', null, 'Cliente'), h('th', null, 'Avance'), h('th', null, 'Última tarea'), yo.gestiona ? h('th', null, 'Consultor') : null)),
      h('tbody', null, lista.map(function (c) {
        var n = tareas(c), cs = (c.equipo || []).filter(function (m) { return m.rol === 'consultor'; });
        return h('tr', null, h('td', { class: 'ap-sub' }, h('a', { href: '#' + c.codigo }, c.nombre), h('small', null, c.codigo)),
          h('td', null, n ? plural(n, 'tarea hecha', 'tareas hechas') : 'Sin empezar'), h('td', { class: 'ap-mono' }, fecha(ultima(c))),
          yo.gestiona ? h('td', null, cs.map(function (m) { return m.persona; }).join(', ')) : null);
      }))))));
  }

  function verCliente(c) {
    var enlaces = c.paginas.map(function (p) {
      return h('a', { class: 'ap-btn' + (p === 'tablero' ? ' ap-btn--primario' : ''), href: direccion(c, p) }, p === 'tablero' ? 'Abrir el tablero' : 'Abrir el taller');
    });
    var avance = h('section', { class: 'ap-panel' }, h('div', { class: 'ap-panel__cab' }, h('h2', null, 'Avance')),
      h('div', { class: 'ap-panel__cuerpo' }, c.avance.length
        ? h('dl', { class: 'ap-lista-datos' }, c.avance.map(function (a) {
          return h('div', null, h('dt', null, ACTIVIDAD[a.actividad] || a.actividad), h('dd', null, plural(a.tareas, 'tarea', 'tareas') + ' · ' + fecha(a.ultima))); }))
        : h('p', { class: 'pn-nota' }, 'El consultor aún no ha marcado tareas.')));
    var sinPagina = !enlaces.length && yo.roles.some(function (r) { return r === 'consultor' || r === 'gerencia'; })
      ? h('div', { class: 'ap-aviso' }, h('span', null, 'El tablero aún no está publicado. El consultor lo sube con ', h('code', null, 'publicar.sh ' + c.codigo + ' tablero'), '.')) : null;
    pintar(cabeza(c.codigo, c.nombre, 'Creado el ' + fecha(c.creado), enlaces), sinPagina,
      h('div', { class: 'pn-dos' }, avance, yo.gestiona ? verEquipo(c) : null), yo.gestiona ? verBitacora(c) : null);
  }

  function opciones(rol) {
    var ps = personas.filter(function (p) { return p.roles.indexOf(rol) >= 0; });
    return [h('option', { value: '' }, ps.length ? 'Elija una cuenta' : 'No hay cuentas con ese perfil')].concat(ps.map(function (p) { return h('option', { value: p.persona }, p.persona); }));
  }

  function verEquipo(c) {
    var caja = h('div', { class: 'ap-aviso ap-aviso--error', role: 'alert', hidden: true });
    var rol = h('select', { class: 'ap-select', id: 'e-rol' }, h('option', { value: 'consultor' }, 'Consultor'), h('option', { value: 'lectura' }, 'Lectura'));
    var quien = h('select', { class: 'ap-select', id: 'e-quien' }, opciones('consultor'));
    rol.addEventListener('change', function () { quien.textContent = ''; opciones(rol.value).forEach(function (o) { quien.appendChild(o); }); });
    var form = h('form', { class: 'pn-fila', onsubmit: function (ev) {
      ev.preventDefault();
      if (!quien.value) return error(caja, new Error('Elija una cuenta.'));
      var p = quien.value;
      pedir('PUT', 'api/clientes/' + c.codigo + '/equipo/' + encodeURIComponent(p), { rol: rol.value })
        .then(cargar).then(function () { aviso(p + ' quedó en el equipo de ' + c.nombre + '.'); }).catch(function (e) { error(caja, e); });
    } }, h('div', { class: 'ap-campo' }, h('label', { for: 'e-rol' }, 'Perfil'), rol), h('div', { class: 'ap-campo' }, h('label', { for: 'e-quien' }, 'Cuenta'), quien),
      h('button', { class: 'ap-btn', type: 'submit' }, 'Asignar'));
    return h('section', { class: 'ap-panel' }, h('div', { class: 'ap-panel__cab' }, h('h2', null, 'Equipo')),
      h('div', { class: 'ap-panel__cuerpo' }, h('div', null, c.equipo.map(function (m) {
        return h('div', { class: 'pn-persona' }, h('span', null, m.persona),
          m.vigente ? h('span', { class: 'ap-chip' }, PERFIL[m.rol]) : h('span', { class: 'ap-chip ap-chip--alerta' }, PERFIL[m.rol] + ' · sin acceso'),
          h('button', { class: 'ap-btn ap-btn--sm', type: 'button', 'aria-label': 'Retirar a ' + m.persona, onclick: function () { abrirRetirar(c, m); } }, 'Retirar'));
      })), form, caja));
  }

  function verBitacora(c) {
    var cuerpo = h('tbody', null, h('tr', null, h('td', { colspan: 4 }, 'Cargando…')));
    pedir('GET', 'api/clientes/' + c.codigo + '/bitacora').then(function (j) {
      cuerpo.textContent = '';
      j.filas.forEach(function (f) {
        cuerpo.appendChild(h('tr', null, h('td', { class: 'ap-mono' }, fecha(f.fecha, true)), h('td', null, f.persona),
          h('td', null, f.accion === 'negado' ? h('span', { class: 'ap-chip ap-chip--alerta' }, 'Acceso negado') : f.accion.charAt(0).toUpperCase() + f.accion.slice(1)), h('td', { class: 'ap-mono' }, f.ruta)));
      });
    }).catch(function (e) { cuerpo.textContent = ''; cuerpo.appendChild(h('tr', null, h('td', { colspan: 4 }, e.message))); });
    return h('section', { class: 'ap-tabla-marco' }, h('div', { class: 'ap-tabla-marco__barra' }, h('h2', null, 'Bitácora'), h('span', null, 'Últimos 200 registros. Una lectura repetida se anota una vez por hora.')),
      h('div', { class: 'ap-tabla-desplaza pn-bitacora', tabindex: '0', role: 'region', 'aria-label': 'Bitácora' }, h('table', { class: 'ap-tabla' },
        h('thead', null, h('tr', null, h('th', null, 'Fecha'), h('th', null, 'Cuenta'), h('th', null, 'Acción'), h('th', null, 'Dónde'))), cuerpo)));
  }

  /* ---------- diálogos ---------- */
  function abrirNuevo() {
    $('f-nuevo').reset(); nuevo.tocado = false; error($('n-error'));
    var s = $('n-consultor'); s.textContent = ''; opciones('consultor').forEach(function (o) { s.appendChild(o); });
    $('d-nuevo').showModal(); $('n-nombre').focus();
  }
  function codigoDe(nombre) {
    return nombre.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 63).replace(/-+$/, '');
  }
  $('n-nombre').addEventListener('input', function () { if (!nuevo.tocado) $('n-codigo').value = codigoDe(this.value); });
  $('n-codigo').addEventListener('input', function () { nuevo.tocado = this.value !== ''; });
  $('f-nuevo').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var d = { nombre: $('n-nombre').value.trim(), codigo: $('n-codigo').value.trim(), consultor: $('n-consultor').value };
    if (!d.nombre || !d.codigo || !d.consultor) return error($('n-error'), new Error('Complete el nombre, el código y el consultor.'));
    $('n-crear').disabled = true;
    pedir('POST', 'api/clientes', d).then(function () {
      $('d-nuevo').close(); aviso('Se creó ' + d.nombre + '.');
      return cargar(d.codigo);
    }).catch(function (e) { error($('n-error'), e); }).then(function () { $('n-crear').disabled = false; });
  });
  function abrirRetirar(c, m) {
    error($('r-error'));
    $('r-texto').textContent = m.persona + ' dejará de ver a ' + c.nombre + '. Lo que haya registrado se conserva.';
    $('r-si').onclick = function () {
      pedir('DELETE', 'api/clientes/' + c.codigo + '/equipo/' + encodeURIComponent(m.persona))
        .then(function () { $('d-retirar').close(); aviso(m.persona + ' salió del equipo.'); return cargar(); }).catch(function (e) { error($('r-error'), e); });
    };
    $('d-retirar').showModal();
  }
  document.querySelectorAll('[data-cierra]').forEach(function (b) { b.addEventListener('click', function () { b.closest('dialog').close(); }); });

  function cargar(ir) {
    return Promise.all([pedir('GET', 'api/clientes'), yo.gestiona ? pedir('GET', 'api/personas') : { personas: [] }]).then(function (r) {
      lista = r[0].clientes; personas = r[1].personas;
      if (typeof ir === 'string' && location.hash !== '#' + ir) location.hash = ir; else navegar();
    });
  }
  pedir('GET', 'api/yo').then(function (j) {
    yo = j; $('yo-persona').textContent = j.persona;
    $('yo-roles').textContent = j.roles.map(function (r) { return PERFIL[r]; }).join(', ') || 'Sin perfil';
    if (!j.roles.length) return pintar(cabeza('Agneex Activa', 'Su cuenta no tiene un perfil', 'Pida a quien administra el servidor que le asigne uno.'));
    window.addEventListener('hashchange', navegar);
    return cargar();
  }).catch(function (e) { pintar(cabeza('Agneex Activa', 'No se pudo abrir el panel', e.message)); });
})();
