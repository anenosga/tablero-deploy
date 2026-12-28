/* Adaptador: da a la página la misma interfaz que le daba claude.ai
   (window.claude.use('db' | 'assets' | 'downloads' | 'user' | 'mcp')),
   pero hablando con el servidor propio. Las páginas no se modifican. */
(function () {
  'use strict';
  /* La página vive en <prefijo>/p/<programa>/ y la API en <prefijo>/api/p/<programa>/.
     El prefijo (por ejemplo /tablero) lo pone el proxy; se saca de la propia dirección. */
  var m = location.pathname.match(/^(.*?)\/p\/([^/]+)/) || [];
  var BASE = (m[1] || '') + '/api/p/' + (m[2] || '') + '/';
  var CADA_MS = 3000;
  var oyentes = [];

  function pedir(metodo, url, cuerpo, esForm) {
    var o = { method: metodo, credentials: 'same-origin', headers: {} };
    if (cuerpo !== undefined) {
      if (esForm) o.body = cuerpo; else { o.body = JSON.stringify(cuerpo); o.headers['Content-Type'] = 'application/json'; }
    }
    return fetch(url, o).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) { var e = new Error(j.error || ('HTTP ' + r.status)); e.code = j.code || 'unavailable'; e.status = r.status; throw e; }
        return j;
      });
    });
  }

  function instantaneaDoc(j) { return { exists: !!j.exists, id: j.id, data: function () { return j.data; } }; }
  function instantaneaCol(j) {
    return { docs: (j.docs || []).map(function (d) { return { id: d.id, exists: true, data: function () { return d.data; } }; }) };
  }

  function escuchar(leer, convertir, cb, err) {
    var ultimo = null, vivo = true, fallando = false;
    function ciclo() {
      if (!vivo) return Promise.resolve();
      return leer().then(function (j) {
        fallando = false;
        var firma = JSON.stringify(j);
        if (firma !== ultimo) { ultimo = firma; cb(convertir(j)); }
      }, function (e) { if (!fallando && err) err(e); fallando = true; });
    }
    var o = { ciclo: ciclo };
    oyentes.push(o);
    ciclo();
    var t = setInterval(ciclo, CADA_MS);
    return function () { vivo = false; clearInterval(t); oyentes = oyentes.filter(function (x) { return x !== o; }); };
  }
  function refrescar() { oyentes.forEach(function (o) { o.ciclo(); }); }

  /* Quién puede leer y escribir lo decide el servidor. Aquí se avisa, y no se piden los datos de personas que el perfil
     no muestra: así en la bitácora «negado» queda solo para intentos de verdad. */
  var permisos = pedir('GET', BASE + 'permisos').catch(function () { return { escribe: false, personas: false, sinRespuesta: true }; });
  var DE_PERSONAS = /^programa\/(ficha|respuesta|formulario)$/;
  var TAPADO = { docs: [{ id: 'gerencia', data: { nombre: 'Reservado', cargo: 'Reservado', correo: 'reservado@example.invalid' } }] };
  function oculto(si) { return permisos.then(function (p) { return si && !p.personas && !p.sinRespuesta; }); }

  var db = {
    doc: function (ruta) {
      var url = BASE + 'doc/' + ruta;
      /* Lo que el perfil no deja ver llega como si no existiera: así la página sigue mostrando lo demás. */
      function leer() {
        var nada = { exists: false, id: ruta.split('/').pop(), data: null };
        return oculto(DE_PERSONAS.test(ruta)).then(function (si) {
          return si ? nada : pedir('GET', url).catch(function (e) { if (e.code === 'reservado') return nada; throw e; });
        });
      }
      return {
        id: ruta.split('/').pop(),
        get: function () { return leer().then(instantaneaDoc); },
        set: function (datos) { return pedir('PUT', url, datos).then(function (r) { refrescar(); return r; }); },
        remove: function () { return pedir('DELETE', url).then(function (r) { refrescar(); return r; }); },
        onSnapshot: function (cb, err) { return escuchar(leer, instantaneaDoc, cb, err); }
      };
    },
    collection: function (nombre) {
      var url = BASE + 'col/' + nombre;
      /* Sin contactos, la página abriría la ficha para llenarla en vez del calendario: se le da uno tapado. */
      function leer() { return oculto(nombre === 'contactos').then(function (si) { return si ? TAPADO : pedir('GET', url); }); }
      return {
        get: function () { return leer().then(instantaneaCol); },
        onSnapshot: function (cb, err) { return escuchar(leer, instantaneaCol, cb, err); }
      };
    }
  };

  var assets = {
    upload: function (archivo) {
      var f = new FormData(); f.append('archivo', archivo, archivo.name || 'archivo');
      return pedir('POST', BASE + 'assets', f, true);
    }
  };

  /* La página enlaza las pruebas como /_blob/<id> (así las sirve claude.ai): aquí se cambia por la dirección propia
     justo antes de usar el enlace, también con teclado, botón central o menú contextual. */
  function enlacePropio(ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest('a[href^="/_blob/"]') : null;
    if (a) a.setAttribute('href', BASE + 'assets/' + encodeURIComponent(a.getAttribute('href').slice(7)));
  }
  ['pointerdown', 'mousedown', 'focusin', 'click', 'auxclick'].forEach(function (t) { document.addEventListener(t, enlacePropio, true); });

  var downloads = {
    save: function (o) {
      var blob = o.data instanceof Blob ? o.data : new Blob([o.data]);
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = o.filename || 'archivo';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000);
      return Promise.resolve({ ok: true });
    }
  };

  var user = { can: function () { return permisos.then(function (p) { return p.escribe; }); } };
  permisos.then(function (p) {
    if (p.escribe || p.sinRespuesta) return;
    function poner() {
      var d = document.createElement('div');
      d.setAttribute('role', 'note');
      d.style.cssText = 'background:#FBF1E3;color:#8A4F0F;padding:10px 16px;font:15px/1.4 system-ui,sans-serif;text-align:center';
      d.textContent = 'Solo lectura: lo que marque no se guarda.' + (p.personas ? '' : ' Su perfil no muestra contactos, participantes ni la ficha; esos campos se ven vacíos o como «Reservado».');
      document.body.insertBefore(d, document.body.firstChild);
    }
    if (document.body) poner(); else document.addEventListener('DOMContentLoaded', poner);
  });

  /* Sin conector de Microsoft 365: la página cae al «Excel descargado». */
  window.claude = window.claude || {};
  window.claude.use = function (nombre) {
    switch (nombre) {
      case 'db': return Promise.resolve(db);
      case 'assets': return Promise.resolve(assets);
      case 'downloads': return Promise.resolve(downloads);
      case 'user': return Promise.resolve(user);
      default: return Promise.resolve(null);
    }
  };
})();
