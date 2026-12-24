// ============================================================================
// flow: the page's ambient light, moving the way the first prototype's backdrop did. Soft forms of light travel through the page,
// stretch, part and rejoin like honey: a slow current carries them, its front advancing first and the body following. The light
// is the mark's glow, cyan into blue into violet, as one field. Graphite shows only in the soft troughs. A hue never switches
// the light off, and one colour is never laid over another as a black hole. Blue keeps the left and violet the right. The
// interface's accent (volt) is not in the light: it was tried on 2 December 2026, as patches, a seam and flecks, and taken out at the owner's word.
//
// It begins as the stylesheet's still picture (the same two sources app.css paints: same shapes, stops and colours) and the moving
// field gathers out of it over a few seconds, so taking over from the still picture never jumps. With Motion reduced, or without
// WebGL, there is no canvas and the still picture stays (motion.js).
//
// Cost: drawn near the window's own size, at most 30 times a second, and not at all while the tab is hidden. A very large window
// is capped at MAX_PX. A machine that cannot keep up lengthens the frame gap before it drops toward LOW, and a buffer that is
// smaller than the window is blurred on the way up so the stretch cannot become a mesh.
// ============================================================================
const SPEED = 0.62;            // pace of the current, as a fraction of the first prototype's (1.0). Lower is slower.
const CYAN_MAX = [0.152, 0.086]; // kept so the uniform call stays put. The fragment shader bakes its own caps:
const VIOLET_MAX = [0.198, 0.09]; // the dimmest label stays at or above 4.5:1, and these two arrays are no longer the light.
// A surge: when a page is chosen in the sidebar the current runs ahead for a moment, then eases back to its own pace. The light
// never jumps: its clock only ever runs faster or slower, so the forms travel the same paths, sooner.
const SURGE = {peak: 11, rise: 140, fall: 480};   // up to 12 times the pace, reached in 140 ms, then falling away (480 ms time constant)
const FOOT = 0.58;             // how much of its strength the light keeps at the foot of the page (1 at the top)
const START = 782;           // where in the field's life a page load begins: chosen so both colours are on the page from the first seconds, at desktop and phone shapes
const SCALE = 1, LOW = 0.7, MAX_PX = 2200000, FRAME_MS = 33, GATHER_MS = 3200;   // 1920x1080 fits, so a normal window is drawn 1:1 and needs no blur filter (that filter flashed black as the canvas appeared)
// A frame that takes about twice its slot is slow. Thirty more slow than quick ones and the gap lengthens; only after that does
// the buffer drop toward LOW. A much longer gap is the browser throttling a covered window, and counts as neither.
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
float grain(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }      // per-pixel dither only
// The lattice value under the noise. Whole numbers in, whole-number arithmetic throughout (every product stays far below 2^24),
// so a lattice point gets exactly the same value from each of the four cells that share it. The fract-based one above could
// differ by a rounding step between two cells and, where that step crossed a whole number, cut a hard curved thread into the light.
float perm(float x) { return mod((x * 34.0 + 1.0) * x, 289.0); }
float hash(vec2 p) { return perm(perm(perm(mod(p.x, 289.0)) + mod(p.y, 289.0)) + 71.0) / 289.0; }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p), u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
float field(vec2 p) { return 0.62 * noise(p) + 0.38 * noise(p * 1.9 + 11.3); }
// the larger of two, rounded where they meet. A plain max leaves a crease along the line where the two are equal, and that
// crease showed on the page as a thin curved thread.
float smax(float a, float b, float k) { float h = clamp(0.5 + 0.5 * (a - b) / k, 0.0, 1.0); return mix(b, a, h) + k * h * (1.0 - h); }
// still picture and moving field share one glow: logo cyan, through logo blue, into logo violet.
// a0 at the centre, a1 at 46%, a2 at 68%, clear from 84% out. The falloff is long so the edge is not a lip.
float stops(float d, float a0, float a1, float a2) {
  float x = clamp(d / 1.15, 0.0, 1.0);
  return mix(mix(mix(a0, a1, smoothstep(0.0, 0.42, x)), a2, smoothstep(0.28, 0.7, x)), 0.0, smoothstep(0.55, 1.0, x));
}
void main() {
  vec2 uv = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y) / uRes;      // 0-1, y down
  vec2 w = uv * uView, vw = uView * 0.01;
  vec3 cCyan = vec3(34.0, 211.0, 238.0) / 255.0;
  vec3 cBlue = vec3(96.0, 165.0, 250.0) / 255.0;
  vec3 cViolet = vec3(167.0, 139.0, 250.0) / 255.0;
  // three wide sources. Where they overlap the hue is their mix and the strength is the strongest one, so they grade
  // into each other instead of one punching the other out.
  float sC = stops(length((w - vec2(22.0 * vw.x, 8.0 * vw.y)) / vec2(min(1400.0, 96.0 * vw.x), 980.0)), 0.26, 0.12, 0.04);
  float sB = stops(length((w - vec2(50.0 * vw.x, 16.0 * vw.y)) / vec2(min(1200.0, 88.0 * vw.x), 900.0)), 0.22, 0.10, 0.03);
  float sV = stops(length((w - vec2(92.0 * vw.x, 6.0 * vw.y)) / vec2(min(1400.0, 96.0 * vw.x), 980.0)), 0.32, 0.14, 0.04);
  float sSum = sC + sB + sV;
  vec3 restHue = sSum > 0.0 ? (cCyan * sC + cBlue * sB + cViolet * sV) / sSum : cBlue;
  float restA = min(0.32, max(sC, max(sB, sV)));
  float t = uT;
  vec2 p = vec2(uv.x * uView.x / uView.y, uv.y) * 1.2;
  // honey: the current surges and waits (lead) while the forms keep a slow, steady pace, so a form's front advances first and its body follows
  float lead = t + 1.1 * sin(t * 0.33);
  vec2 cur = vec2(field(p * 0.72 + vec2(0.0, lead * 0.085)), field(p * 0.72 + vec2(5.2, -lead * 0.07))) - 0.5;
  vec2 q = p + cur * 1.8 + vec2(t * 0.034, -t * 0.022);
  // hue only. It steers which logo colour is here. It does not switch the light off, so graphite is a soft trough.
  float o = 0.5 + (field(p * 0.85 + cur * 0.9 + vec2(21.0 + t * 0.010, 4.0 - t * 0.008)) - 0.5) * 0.5 + (uv.x - 0.5 + (uv.y - 0.5) * 0.22 * sin(t * 0.021)) * 0.9;
  float hueT = smoothstep(0.08, 0.92, o);
  float bodyA = field(q * 1.15 + vec2(t * 0.030, 3.1));
  float bodyB = field(q * 1.20 + vec2(8.7 - t * 0.036, t * 0.026));
  float body = smax(bodyA, bodyB, 0.16);
  float lit = smoothstep(0.08, 0.88, body);
  float hot = smoothstep(0.46, 0.96, body);
  float high = mix(1.0, uFoot, smoothstep(0.05, 1.0, uv.y));
  // Blue keeps the left of the page and violet the right, and those two are the whole light. Colour only: the shape and the
  // pace of the forms are untouched.
  float side = smoothstep(0.40, 0.64, o);                                // 0 on the blue side, 1 on the violet side
  vec3 moveHue = mix(mix(cCyan, cBlue, smoothstep(0.0, 0.30, o)), cViolet, side);
  float cap = mix(0.26, 0.32, side);                                     // dimmest label stays at least 4.5:1 on the page canvas
  float raw = (lit * 0.25 + hot * 0.15) * high;
  float moveA = -smax(-raw, -cap, 0.04);      // the smaller of the two, rounded where they meet: a hard clamp left an edge where the cap was reached
  float a = mix(restA, moveA, uMove);
  vec3 hue = mix(restHue, moveHue, uMove);
  vec3 base = vec3(10.0, 13.0, 19.0) / 255.0;
  vec3 col = mix(base, hue, clamp(a, 0.0, 1.0));
  col += (grain(gl_FragCoord.xy) - 0.5) / 255.0;
  gl_FragColor = vec4(col, 1.0);
}`;
const VERT = "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }";

export function createFlow() {
  const canvas = document.createElement("canvas"); canvas.id = "flow"; canvas.setAttribute("aria-hidden", "true");
  const gl = canvas.getContext("webgl", {antialias: false, alpha: false, depth: false, stencil: false, powerPreference: "low-power"});
  if (!gl) return null;
  const U = {};
  // Building the program is split in two. begin() hands the two shaders to the graphics driver; finish() asks whether they linked.
  // Asking is what waits for the driver, a quarter of a second on some machines, and it used to land in the middle of the opening
  // mark and stall it. Where the browser can say when the driver is done, the first build waits for that instead of blocking.
  function begin() {
    const shader = (type, src) => { const s = gl.createShader(type); if (!s) return null; gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { gl.deleteShader(s); return null; } return s; };
    const vs = shader(gl.VERTEX_SHADER, VERT), fs = shader(gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return false;
    const prog = gl.createProgram();
    if (!prog) return false;
    gl.attachShader(prog, vs); gl.attachShader(prog, fs);
    gl.bindAttribLocation(prog, 0, "a"); gl.linkProgram(prog);
    gl.deleteShader(vs); gl.deleteShader(fs);
    return prog;
  }
  function finish(prog) {
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { gl.deleteProgram(prog); return false; }
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);      // one triangle that covers the canvas
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    for (const n of ["uRes", "uView", "uT", "uMove", "uCyanMax", "uVioletMax", "uFoot"]) U[n] = gl.getUniformLocation(prog, n);
    gl.uniform2f(U.uCyanMax, ...CYAN_MAX); gl.uniform2f(U.uVioletMax, ...VIOLET_MAX); gl.uniform1f(U.uFoot, FOOT);
    return true;
  }
  const arm = () => { const p = begin(); return !!p && finish(p); };
  const par = gl.getExtension("KHR_parallel_shader_compile");
  const first = begin();
  if (!first) return null;
  let live = false, onReady = null;
  const ready = new Promise(r => { onReady = r; });

  let raf = 0, running = false, wanted = false, last = 0, drawn = 0, ms = GATHER_MS;      // already gathered: the intro video covers the first frames, so the desk never shows the still picture's edge
  let clock = 0, surgeAt = -1e9, surgeFrom = 0;                                  // clock: where the current is, in seconds at its own pace; a surge adds to it
  const boost = now => { const age = now - surgeAt; if (age > 6000) return 0; const k = Math.min(1, age / SURGE.rise), top = surgeFrom + (SURGE.peak - surgeFrom) * k * k * (3 - 2 * k); return age <= SURGE.rise ? top : SURGE.peak * Math.exp(-(age - SURGE.rise) / SURGE.fall); };
  let scale = SCALE, slow = 0, frameGap = FRAME_MS;
  const view = () => [canvas.clientWidth || document.documentElement.clientWidth || innerWidth, canvas.clientHeight || document.documentElement.clientHeight || innerHeight];
  function resize() {
    const [vw, vh] = view();
    const s = Math.max(LOW, Math.min(scale, Math.sqrt(MAX_PX / Math.max(1, vw * vh))));
    const w = Math.max(48, Math.round(vw * s)), h = Math.max(48, Math.round(vh * s));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
    canvas.style.filter = s < 0.85 ? `blur(${((1 / s - 1) * 6).toFixed(1)}px)` : "none";
  }
  function draw() {
    const [vw, vh] = view();
    gl.uniform2f(U.uRes, canvas.width, canvas.height); gl.uniform2f(U.uView, vw, vh);
    gl.uniform1f(U.uT, START + clock * SPEED);
    const k = Math.min(1, ms / GATHER_MS); gl.uniform1f(U.uMove, k * k * (3 - 2 * k));
    gl.clearColor(10 / 255, 13 / 255, 19 / 255, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const b = boost(now);
    if (now - drawn < (b > 0.05 ? 15 : frameGap)) return;      // while it surges every frame is drawn, so the faster travel stays smooth
    const gap = now - last, dt = Math.min(100, gap); last = drawn = now;  // after a stall the light resumes where it was; it does not jump
    ms += dt; clock += dt / 1000 * (1 + b);
    if (gap > SLOW_MS[0] && gap < SLOW_MS[1]) { if (++slow > SLOW_FRAMES) { slow = 0; if (frameGap < 50) frameGap = 50; else if (scale > LOW) { scale = LOW; resize(); } } } else if (gap <= SLOW_MS[0] && slow > 0) slow--;
    draw();
  }
  const start = () => { if (running || !live) return; running = true; last = drawn = performance.now(); raf = requestAnimationFrame(frame); };
  const stop = () => { running = false; cancelAnimationFrame(raf); };
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); else if (wanted) start(); });
  addEventListener("resize", () => { if (!live) return; resize(); if (!running) draw(); });
  let resume = false;
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); resume = wanted; wanted = false; stop(); document.documentElement.classList.remove("flowing"); });
  canvas.addEventListener("webglcontextrestored", () => { if (!arm()) return; resize(); draw(); if (resume && !document.hidden) { wanted = true; start(); document.documentElement.classList.add("flowing"); } });
  const settle = () => { if (!finish(first)) { onReady(false); return false; } document.body.prepend(canvas); resize(); draw(); live = true; onReady(true); if (wanted && !document.hidden) start(); return true; };
  if (par) (function poll() { if (gl.getProgramParameter(first, par.COMPLETION_STATUS_KHR)) settle(); else requestAnimationFrame(poll); })();
  else if (!settle()) return null;
  return {
    canvas,
    /** Resolves true once the first picture is drawn, false if the program would not link. */
    ready,
    get running() { return running; },
    play() { wanted = true; if (!document.hidden) start(); },
    pause() { wanted = false; stop(); },
    /** The current runs ahead for a moment. A second call in the middle carries on from the pace it has reached. */
    surge() { const now = performance.now(); surgeFrom = boost(now); surgeAt = now; },
    get clock() { return clock; },
  };
}
