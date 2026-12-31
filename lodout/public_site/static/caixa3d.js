/* A caixa do rodapé em 3D de verdade (30/12, pedido do usuário): gira sozinha
   e, segurando com o mouse ou o dedo, cresce e gira em todos os ângulos.

   Sem biblioteca: a placa de vídeo desenha a mesma caixa do ícone
   (scripts/gerar_icone_caixa.py), descrita por distâncias, num canvas
   pequeno. Só liga quando o rodapé aparece na tela e para fora dela. Sem
   WebGL, ou com "reduzir movimento" até alguém tocar, fica a imagem parada. */
(function () {
  "use strict";
  var lugar = document.querySelector("[data-caixa3d]");
  if (!lugar || !window.IntersectionObserver) return;
  var canvas = lugar.querySelector("canvas");
  var parado = window.matchMedia("(prefers-reduced-motion: reduce)");

  var VERTICE = "attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";
  /* g = 0 bem pequena (fechos e símbolo reforçados), 1 a partir de 60 px. */
  var FRAGMENTO = `
    precision highp float;
    uniform float lado; uniform float g; uniform mat3 m; uniform sampler2D s;
    const vec3 W = vec3(1.18, .86, .92);
    float bloco(vec3 p, vec3 c, vec3 h, float r) {
      vec3 q = abs(p - c) - h + r;
      return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - r;
    }
    float traco(vec2 p, float larg) {
      float e = CAMPO_L / larg;
      vec2 u = vec2((p.x / larg + .5) * CAMPO_L, p.y * e + CAMPO_A * .5);
      vec2 t = (u + 20.) / vec2(CAMPO_L + 40., CAMPO_A + 40.);
      vec2 fora = max(abs(t - .5) - .5, 0.) * vec2(CAMPO_L + 40., CAMPO_A + 40.);
      return (25. - texture2D(s, clamp(t, 0., 1.)).r * 40. + length(fora)) / e;
    }
    vec2 junta(vec2 a, float d, float k) { return d < a.x ? vec2(d, k) : a; }
    vec2 cena(vec3 p) {
      vec3 a = abs(p);
      float v = mix(.055, .024, g), n = mix(.02, .055, g);
      float d = bloco(p, vec3(0., (.52 - v - W.y) * .5, 0.), vec3(W.x, (W.y + .52 - v) * .5, W.z), .05);
      d = min(d, bloco(p, vec3(0., (.52 + v + W.y) * .5, 0.), vec3(W.x + .05, (W.y - .52 - v) * .5, W.z + .05), .07));
      d = min(d, bloco(vec3(a.x, p.y, a.z), vec3(1.062, -.17, W.z), vec3(.085, .64, n), .02));
      d = min(d, bloco(vec3(a.x, p.y, a.z), vec3(.773, -.17, W.z), vec3(.07, .64, n), .02));
      d = min(d, bloco(vec3(a.x, p.y, a.z), vec3(W.x, -.17, .8), vec3(n, .64, .075), .02));
      float o = min(a.z, min(abs(a.z - .313), abs(a.z - .626)));
      d = min(d, bloco(vec3(p.x, p.y, o), vec3(0., W.y, 0.), vec3(W.x - .06, .035, .106), .03));
      vec2 r = vec2(d, 0.);
      r = junta(r, bloco(p, vec3(0., .52, 0.), vec3(W.x - .05, .16, W.z - .05), .02), 1.);
      vec3 f = vec3(a.x, p.y, a.z);
      float c = mix(.88, .773, g);
      float k = bloco(f, vec3(c, .62, W.z + .06), vec3(mix(.11, .105, g), .075, mix(.07, .05, g)), .02);
      k = min(k, bloco(f, vec3(c, .47, W.z + .075), vec3(mix(.11, .075, g), .115, .045), .02));
      float h = bloco(f, vec3(W.x, -.06, 0.), vec3(.045, .17, .24), .03);
      h = max(h, -bloco(f, vec3(W.x + .06, -.06, 0.), vec3(.05, .11, .18), .02));
      k = min(k, min(h, bloco(f, vec3(W.x + .045, -.01, 0.), vec3(.03, .035, .19), .025)));
      r = junta(r, k, 2.);
      if (a.z > .7) {
        vec2 q = vec2(traco(vec2(p.x * sign(p.z), p.y + .17), mix(1.5, 1.35, g)) + mix(.01, .025, g), a.z - W.z - .025);
        r = junta(r, (length(max(q, 0.)) + min(max(q.x, q.y), 0.) - .03) * .8, 3.);
      }
      return r;
    }
    vec3 reta(vec3 c) { return pow(c, vec3(2.2)); }
    float faixa(float v, float c, float h, float e) { return smoothstep(h + e, h - e, abs(v - c)); }
    void main() {
      vec2 t = (gl_FragCoord.xy / lado - .5) * 3.6;
      vec3 olho = m * vec3(0., 0., 9.), raio = normalize(m * vec3(t, -9.));
      float z = 7., perto = 1.; vec2 d;
      for (int i = 0; i < 70; i++) {
        d = cena(olho + raio * z);
        perto = min(perto, d.x);
        if (d.x < .0015 || z > 11.2) break;
        z += d.x * .93;
      }
      float cobre = d.x < .01 ? 1. : smoothstep(2.6 / lado, 0., perto);
      if (cobre <= 0. || z > 11.2 && perto > .03) { gl_FragColor = vec4(0.); return; }
      vec3 p = olho + raio * z; vec2 e = vec2(.006, 0.);
      vec3 n = normalize(vec3(cena(p + e.xyy).x - cena(p - e.xyy).x, cena(p + e.yxy).x - cena(p - e.yxy).x, cena(p + e.yyx).x - cena(p - e.yyx).x) + 1e-6);
      vec3 luz = normalize(vec3(-.55, .80, .75)), l = m * luz;
      float som = 1., q = .04;
      for (int i = 0; i < 16; i++) { float x = cena(p + n * .012 + l * q).x; som = min(som, clamp(8. * x / q, 0., 1.)); q += clamp(x, .025, .16); }
      float ao = clamp(1. - (.05 - cena(p + n * .05).x) / .05 * .5 - (.17 - cena(p + n * .17).x) / .17 * .42, .1, 1.);
      vec3 nc = n * m, rc = reflect(raio, n) * m;
      float re = .30 + .55 * max(rc.y, 0.) + 1.5 * faixa(rc.y, .62, .2, .12) * faixa(rc.x, -.25, .55, .2) + .9 * faixa(rc.x, -.8, .12, .12) * faixa(rc.y, .1, .5, .2);
      re *= (.35 + .65 * ao) * (.5 + .5 * som);
      float di = (.44 + .28 * nc.y + .16 * nc.z) * ao + 1.2 * max(dot(nc, luz), 0.) * som;
      vec3 c;
      if (d.y < .5) c = reta(vec3(.976, .675, .05)) * (di + re * .16) + re * .05;
      else if (d.y < 1.5) c = reta(vec3(.08, .07, .04)) * di;
      else if (d.y < 2.5) c = mix(vec3(.004), reta(vec3(.33, .34, .37)) * (di * .35 + re * .95), g);
      else c = reta(vec3(.045, .05, .06)) * di + re * .02 * g;
      c = pow(clamp(c, 0., 1.), vec3(1. / 2.2));
      gl_FragColor = vec4(c * cobre, cobre);
    }`;

  /* A cena sai maior, fora da tela, e cada pixel do canvas é a média exata dos
     k x k pontos dela (31/12: o navegador encolhia pulando pontos, e a borda
     ficava serrilhada). */
  var REDUZ = `
    precision highp float;
    uniform float lado; uniform float k; uniform sampler2D s;
    void main() {
      vec2 canto = floor(gl_FragCoord.xy) * k + .5;
      vec4 soma = vec4(0.);
      for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) {
        vec2 o = vec2(float(x), float(y));
        if (o.x < k && o.y < k) soma += texture2D(s, (canto + o) / lado);
      }
      gl_FragColor = soma / (k * k);
    }`;

  /* ---- giro: quatérnios [x, y, z, w] ---- */
  function eixo(x, y, z, a) { var s = Math.sin(a / 2); return [x * s, y * s, z * s, Math.cos(a / 2)]; }
  function vezes(a, b) {
    return [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
      a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
      a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
      a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
  }
  function mistura(a, b, t) {
    var s = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3] < 0 ? -1 : 1;
    var r = a.map(function (v, i) { return v + (b[i] * s - v) * t; });
    var n = Math.hypot.apply(null, r) || 1;
    return r.map(function (v) { return v / n; });
  }
  /* Da câmera para a caixa: a inversa do giro, em colunas. */
  function matriz(q) {
    var x = q[0], y = q[1], z = q[2], w = q[3];
    return [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
      2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
      2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)];
  }
  function dePe(volta) { return vezes(eixo(1, 0, 0, 0.4), eixo(0, 1, 0, volta)); }

  var gl = null, u = {}, r = {}, prog, reduz, simbolo, grande, quadroGrande, ladoGrande = 0, pronto = false, ligando = false;
  var volta = 0, giro = dePe(volta), vx = 0, vy = 0, solta = 0;
  var segura = null, visivel = false, laco = 0, antes = 0, g = 0, precisa = true;

  function programa(fragmento) {
    var p = gl.createProgram();
    [[gl.VERTEX_SHADER, VERTICE], [gl.FRAGMENT_SHADER, fragmento]].forEach(function (par) {
      var sh = gl.createShader(par[0]);
      gl.shaderSource(sh, par[1]);
      gl.compileShader(sh);
      gl.attachShader(p, sh);
    });
    gl.bindAttribLocation(p, 0, "p");
    gl.linkProgram(p);
    return gl.getProgramParameter(p, gl.LINK_STATUS) ? p : null;
  }
  function textura(filtro) {
    var t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T].forEach(function (k) { gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); });
    [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER].forEach(function (k) { gl.texParameteri(gl.TEXTURE_2D, k, filtro); });
    return t;
  }

  function ligar() {
    if (ligando) return;
    ligando = true;
    gl = canvas.getContext("webgl", { antialias: false, powerPreference: "low-power" });
    if (!gl) return;
    var campo = [Number(lugar.dataset.larg), Number(lugar.dataset.alt)];
    prog = programa(FRAGMENTO.replace(/CAMPO_L/g, campo[0].toFixed(1)).replace(/CAMPO_A/g, campo[1].toFixed(1)));
    reduz = programa(REDUZ);
    if (!prog || !reduz) { gl = null; return; }
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    ["lado", "g", "m"].forEach(function (n) { u[n] = gl.getUniformLocation(prog, n); });
    ["lado", "k"].forEach(function (n) { r[n] = gl.getUniformLocation(reduz, n); });
    grande = textura(gl.NEAREST);
    quadroGrande = gl.createFramebuffer();
    var img = new Image();
    img.onload = function () {
      simbolo = textura(gl.LINEAR);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, gl.LUMINANCE, gl.UNSIGNED_BYTE, img);
      pronto = true;
      acordar();
    };
    img.src = lugar.dataset.simbolo;
  }

  function desenhar() {
    var tam = canvas.clientWidth;
    /* O canvas tem os pixels reais da tela; k = quantos pontos por pixel. */
    var px = Math.round(tam * Math.min(window.devicePixelRatio || 1, tam < 120 ? 3 : 2.5));
    var k = Math.max(1, Math.min(4, Math.floor(440 / px))), lado = px * k;
    if (canvas.width !== px) { canvas.width = canvas.height = px; }
    if (ladoGrande !== lado) {
      gl.bindTexture(gl.TEXTURE_2D, grande);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, lado, lado, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      ladoGrande = lado;
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, quadroGrande);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, grande, 0);
    gl.viewport(0, 0, lado, lado);
    gl.useProgram(prog);
    gl.bindTexture(gl.TEXTURE_2D, simbolo);
    gl.uniform1f(u.lado, lado);
    gl.uniform1f(u.g, g);
    gl.uniformMatrix3fv(u.m, false, matriz(giro));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, px, px);
    gl.useProgram(reduz);
    gl.bindTexture(gl.TEXTURE_2D, grande);
    gl.uniform1f(r.lado, lado);
    gl.uniform1f(r.k, k);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    lugar.classList.add("caixa3d-viva");
  }

  function quadro(agora) {
    laco = 0;
    if (!pronto || !visivel) return;
    var dt = Math.min(agora - antes, 60);
    var solto = !segura && !lugar.classList.contains("caixa3d-aberta");
    if (solto && !precisa && dt < 30) { laco = requestAnimationFrame(quadro); return; }
    antes = agora;
    g += ((canvas.clientWidth > 60 ? 1 : 0) - g) * Math.min(1, dt / 90);
    if (!segura) {
      if (agora - solta < 1400 && (Math.abs(vx) > 0.0002 || Math.abs(vy) > 0.0002)) {
        giro = vezes(vezes(eixo(0, 1, 0, vx * dt), eixo(1, 0, 0, vy * dt)), giro);
        var freio = Math.pow(0.996, dt);
        vx *= freio;
        vy *= freio;
        volta = Math.atan2(2 * (giro[0] * giro[2] + giro[3] * giro[1]), 1 - 2 * (giro[0] * giro[0] + giro[1] * giro[1]));
      } else {
        lugar.classList.remove("caixa3d-aberta");
        if (!parado.matches) volta += dt * 0.0011;
        giro = mistura(giro, dePe(volta), Math.min(1, dt / 160));
      }
    }
    desenhar();
    precisa = false;
    if (!parado.matches || segura || lugar.classList.contains("caixa3d-aberta") || agora - solta < 4000) {
      laco = requestAnimationFrame(quadro);
    }
  }
  function acordar() {
    precisa = true;
    if (!laco && pronto && visivel) { antes = performance.now(); laco = requestAnimationFrame(quadro); }
  }

  lugar.addEventListener("pointerdown", function (e) {
    if (e.button) return;
    ligar();
    if (!gl) return;
    e.preventDefault();
    segura = { x: e.clientX, y: e.clientY, t: e.timeStamp };
    vx = vy = 0;
    lugar.setPointerCapture(e.pointerId);
    lugar.classList.add("caixa3d-aberta", "caixa3d-segura");
    acordar();
  });
  lugar.addEventListener("pointermove", function (e) {
    if (!segura) return;
    var dx = (e.clientX - segura.x) * 0.012, dy = (e.clientY - segura.y) * 0.012;
    var dt = Math.max(1, e.timeStamp - segura.t);
    giro = vezes(vezes(eixo(0, 1, 0, dx), eixo(1, 0, 0, dy)), giro);
    vx = vx * 0.5 + dx / dt * 0.5;
    vy = vy * 0.5 + dy / dt * 0.5;
    segura = { x: e.clientX, y: e.clientY, t: e.timeStamp };
  });
  function soltar(e) {
    if (!segura) return;
    if (e.timeStamp - segura.t > 90 || parado.matches) vx = vy = 0;
    segura = null;
    solta = performance.now();
    lugar.classList.remove("caixa3d-segura");
    acordar();
  }
  lugar.addEventListener("pointerup", soltar);
  lugar.addEventListener("pointercancel", soltar);
  canvas.addEventListener("webglcontextlost", function () {
    pronto = false;
    lugar.classList.remove("caixa3d-viva", "caixa3d-aberta", "caixa3d-segura");
  });

  new IntersectionObserver(function (lista) {
    visivel = lista[lista.length - 1].isIntersecting;
    if (visivel && !parado.matches) ligar();
    if (visivel) acordar();
  }).observe(lugar);
})();
