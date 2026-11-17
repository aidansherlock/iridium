// ============================================================================
// flow: the page's ambient light, moving the way the first prototype's backdrop did. Soft forms of light travel through the page,
// stretch, part and rejoin like honey: a slow current carries them, its front advancing first and the body following. The colours
// are the dashboard's own two and nothing else: every lit pixel is rgb(56,221,248) or rgb(178,154,255) at some strength over
// graphite, so the hues cannot shift. Cyan keeps the left of the page and violet the right (the sides the still picture and the
// cards' edge rings are lit from); they meet only along a soft band that wanders, and neither is ever laid over the other at strength.
// The interface's accent (volt) is deliberately not in the light: it was tried as a thread along that band and taken out.
//
// It begins as the stylesheet's still picture (the same two sources app.css paints: same shapes, stops and colours) and the moving
// field gathers out of it over a few seconds, so taking over from the still picture never jumps. With Motion reduced, or without
// WebGL, there is no canvas and the still picture stays (motion.js).
//
// Cost: drawn at half the window size, at most 30 times a second, and not at all while the tab is hidden. It used to be a quarter,
// on the idea that soft light upscales for free; but a form's edge can be three drawn pixels wide, and at a quarter each of those is
// stretched over 8 screen pixels on a sharp display, which showed as stairs along the edge and as blocky grain. A very large window
// is capped at MAX_PX drawn pixels, and a machine that cannot keep up drops back to a quarter by itself.
// ============================================================================
const SPEED = 0.5;             // pace of the current, as a fraction of the first prototype's (1.0). Lower is slower.
const CYAN_MAX = [0.152, 0.086]; // strength of a cyan form's body and of its brighter core. Together they stay under 0.24, where the
const VIOLET_MAX = [0.198, 0.09]; // dimmest label colour still reads at 4.5:1 over the light; violet's limit is 0.29. Both sit just under their limits.
// A surge: when a page is chosen in the sidebar the current runs ahead for a moment, then eases back to its own pace. The light
// never jumps: its clock only ever runs faster or slower, so the forms travel the same paths, sooner.
const SURGE = {peak: 11, rise: 140, fall: 480};   // up to 12 times the pace, reached in 140 ms, then falling away (480 ms time constant)
const FOOT = 0.58;             // how much of its strength the light keeps at the foot of the page (1 at the top)
const START = 782;           // where in the field's life a page load begins: chosen so both colours are on the page from the first seconds, at desktop and phone shapes
const SCALE = 0.5, LOW = 0.25, MAX_PX = 600000, FRAME_MS = 33, GATHER_MS = 3200;
// A frame that takes about twice its slot is slow; thirty more slow than quick ones and the light drops to LOW. A much longer gap is
// the browser throttling a covered or background window, not a slow machine, and counts as neither.
const SLOW_MS = [60, 250], SLOW_FRAMES = 30;

const FRAG = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform vec2 uRes;         // canvas pixels
uniform vec2 uView;        // window size in CSS pixels
uniform float uT;          // the current's clock
uniform float uMove;       // 0 = the still picture, 1 = the moving field
uniform vec2 uCyanMax;
uniform vec2 uVioletMax;
uniform float uFoot;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p), u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
float field(vec2 p) { return 0.62 * noise(p) + 0.38 * noise(p * 1.9 + 11.3); }
// the alpha of app.css's radial gradients: a0 at the centre, a1 at 30%, a2 at 55%, clear from 72% out
float stops(float d, float a0, float a1, float a2) {
  return d < 0.30 ? mix(a0, a1, d / 0.30) : (d < 0.55 ? mix(a1, a2, (d - 0.30) / 0.25) : (d < 0.72 ? mix(a2, 0.0, (d - 0.55) / 0.17) : 0.0));
}
void main() {
  vec2 uv = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y) / uRes;      // 0-1, y down
  vec2 w = uv * uView, vw = uView * 0.01;
  // ---- the still picture: body::before (cyan, upper left) and html::before (violet, upper right) exactly as the stylesheet draws them
  float c1 = stops(length((w - vec2(15.0 * vw.x, -10.0 * vw.y)) / vec2(min(900.0, 62.0 * vw.x), 620.0)), 0.5, 0.26, 0.09);
  float c2 = 0.07 * (1.0 - min(1.0, length(w / vec2(64.0 * vw.x, 150.0))));
  float restC = c1 + c2 * (1.0 - c1);
  float restV = stops(length((w - vec2(90.0 * vw.x, -12.0 * vw.y)) / vec2(min(820.0, 57.0 * vw.x), 580.0)), 0.54, 0.28, 0.1);
  // ---- the moving field
  float t = uT;
  vec2 p = vec2(uv.x * uView.x / uView.y, uv.y) * 1.2;
  // honey: the current surges and waits (lead) while the forms keep a slow, steady pace, so a form's front advances first and its body follows
  float lead = t + 1.1 * sin(t * 0.33);
  vec2 cur = vec2(field(p * 0.72 + vec2(0.0, lead * 0.085)), field(p * 0.72 + vec2(5.2, -lead * 0.07))) - 0.5;
  vec2 q = p + cur * 1.8 + vec2(t * 0.034, -t * 0.022);
  // each place belongs to one colour: cyan to the left, violet to the right. The border wanders far more slowly than the forms and
  // leans a little either way, and the two only meet in the thin band where ownership changes hands, both faint there.
  float o = 0.5 + (field(p * 0.85 + cur * 0.9 + vec2(21.0 + t * 0.010, 4.0 - t * 0.008)) - 0.5) * 0.5 + (uv.x - 0.5 + (uv.y - 0.5) * 0.22 * sin(t * 0.021)) * 0.9;
  float ownV = smoothstep(0.45, 0.57, o), ownC = smoothstep(0.51, 0.39, o);
  float bodyV = field(q * 2.0 + vec2(t * 0.030, 3.1)) + 0.08 * ownV;      // a little lift inside its own side, so a colour never dies out there
  float bodyC = field(q * 2.1 + vec2(8.7 - t * 0.036, t * 0.026)) + 0.08 * ownC;
  // lit only where a form's own field is high: everything below the threshold stays graphite, between the colours included
  float violet = smoothstep(0.55, 0.76, bodyV) * ownV, coreV = smoothstep(0.66, 0.84, bodyV) * ownV * ownV;
  float cyan = smoothstep(0.56, 0.77, bodyC) * ownC, coreC = smoothstep(0.67, 0.85, bodyC) * ownC * ownC;
  float high = mix(1.0, uFoot, smoothstep(0.1, 1.0, uv.y));                 // the light is strongest toward the top of the page, as in the still picture
  float moveC = (cyan * uCyanMax.x + coreC * uCyanMax.y) * high;
  float moveV = (violet * uVioletMax.x + coreV * uVioletMax.y) * high;
  // ---- the field gathers out of the still picture
  float aC = mix(restC, moveC, uMove), aV = mix(restV, moveV, uMove);
  // break up banding on the strength only, so each pixel stays exactly one source colour
  float n = (hash(gl_FragCoord.xy + fract(t) * 61.0) - 0.5) / 255.0;
  aC = aC > 0.0 ? max(0.0, aC + n) : 0.0; aV = aV > 0.0 ? max(0.0, aV - n) : 0.0;
  vec3 cCyan = vec3(56.0, 221.0, 248.0) / 255.0, cViolet = vec3(178.0, 154.0, 255.0) / 255.0;
  gl_FragColor = vec4(cCyan * aC + cViolet * aV * (1.0 - aC), aC + aV * (1.0 - aC));      // cyan over violet, premultiplied: the stacking the stylesheet has
}`;
const VERT = "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }";

export function createFlow() {
  const canvas = document.createElement("canvas"); canvas.id = "flow"; canvas.setAttribute("aria-hidden", "true");
  const gl = canvas.getContext("webgl", {antialias: false, alpha: true, premultipliedAlpha: true, depth: false, stencil: false, powerPreference: "low-power"});
  if (!gl) return null;
  const shader = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, shader(gl.VERTEX_SHADER, VERT)); gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, FRAG));
  gl.bindAttribLocation(prog, 0, "a"); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);      // one triangle that covers the canvas
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const U = {}; for (const n of ["uRes", "uView", "uT", "uMove", "uCyanMax", "uVioletMax", "uFoot"]) U[n] = gl.getUniformLocation(prog, n);
  gl.uniform2f(U.uCyanMax, ...CYAN_MAX); gl.uniform2f(U.uVioletMax, ...VIOLET_MAX); gl.uniform1f(U.uFoot, FOOT);
  document.body.prepend(canvas);

  let raf = 0, running = false, wanted = false, last = 0, drawn = 0, ms = 0;      // ms: how long the light has been moving; it resumes where it stopped
  let clock = 0, surgeAt = -1e9, surgeFrom = 0;                                  // clock: where the current is, in seconds at its own pace; a surge adds to it
  const boost = now => { const age = now - surgeAt; if (age > 6000) return 0; const k = Math.min(1, age / SURGE.rise), top = surgeFrom + (SURGE.peak - surgeFrom) * k * k * (3 - 2 * k); return age <= SURGE.rise ? top : SURGE.peak * Math.exp(-(age - SURGE.rise) / SURGE.fall); };
  let scale = SCALE, slow = 0;
  function resize() {
    const s = Math.max(LOW, Math.min(scale, Math.sqrt(MAX_PX / Math.max(1, innerWidth * innerHeight))));
    const w = Math.max(48, Math.round(innerWidth * s)), h = Math.max(48, Math.round(innerHeight * s));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
  }
  function draw() {
    gl.uniform2f(U.uRes, canvas.width, canvas.height); gl.uniform2f(U.uView, innerWidth, innerHeight);
    gl.uniform1f(U.uT, START + clock * SPEED);
    const k = Math.min(1, ms / GATHER_MS); gl.uniform1f(U.uMove, k * k * (3 - 2 * k));
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const b = boost(now);
    if (now - drawn < (b > 0.05 ? 15 : FRAME_MS)) return;      // while it surges every frame is drawn, so the faster travel stays smooth
    const gap = now - last, dt = Math.min(100, gap); last = drawn = now;  // after a stall the light resumes where it was; it does not jump
    ms += dt; clock += dt / 1000 * (1 + b);
    if (gap > SLOW_MS[0] && gap < SLOW_MS[1]) { if (++slow > SLOW_FRAMES && scale > LOW) { scale = LOW; resize(); } } else if (gap <= SLOW_MS[0] && slow > 0) slow--;
    draw();
  }
  const start = () => { if (running) return; running = true; last = drawn = performance.now(); raf = requestAnimationFrame(frame); };
  const stop = () => { running = false; cancelAnimationFrame(raf); };
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); else if (wanted) start(); });
  addEventListener("resize", () => { resize(); if (!running) draw(); });
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); wanted = false; stop(); document.documentElement.classList.remove("flowing"); });      // the still picture takes over
  resize(); draw();
  return {
    canvas,
    get running() { return running; },
    play() { wanted = true; if (!document.hidden) start(); },
    pause() { wanted = false; stop(); },
    /** The current runs ahead for a moment. A second call in the middle carries on from the pace it has reached. */
    surge() { const now = performance.now(); surgeFrom = boost(now); surgeAt = now; },
    get clock() { return clock; },
  };
}
