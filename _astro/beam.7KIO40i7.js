async function e(e){let t=document.createElement(`canvas`),n=t.getContext(`webgl`,{antialias:!1,alpha:!1,powerPreference:`low-power`});if(!n)return null;let r=(e,t)=>{let r=n.createShader(e);return n.shaderSource(r,t),n.compileShader(r),r},i=n.createProgram();n.attachShader(i,r(n.VERTEX_SHADER,`attribute vec2 a; void main(){ gl_Position = vec4(a, 0., 1.); }`)),n.attachShader(i,r(n.FRAGMENT_SHADER,`precision mediump float;
uniform vec2 r; uniform float t;
float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = .5, s = 0.; for (int i = 0; i < 3; i++) { s += a*n(p); p = p*2.03 + 11.7; a *= .5; } return s; }
void main(){
  vec2 uv = gl_FragCoord.xy / r;
  vec2 p = (gl_FragCoord.xy - .5*r) / r.y;
  float d = p.x*.788 - p.y*.616;                          // across the beam, which runs from the lower left to the upper right
  float s = p.x*.616 + p.y*.788;                          // along it, foot to head
  d += .05 * sin(t*.42) + .03 * sin(s*2.2 + t*.6);        // the whole beam swings slowly from side to side, and bends a little as it goes
  float soft = fbm(vec2(d*3.2, s*.55 - t*.3));           // broad, soft folds of light, long along the beam, drifting toward the head
  float core = exp(-d*d / .05) * (.3 + 1.25*soft*soft) * (.9 + .1*sin(t*.5 + 1.3));   // and it breathes
  float glow = exp(-d*d / .16);
  float ends = mix(.5, 1., smoothstep(1., .86, uv.y));   // corner to corner: only dimmed behind the header's text (the fade above the footer is in the CSS)
  float k = clamp(s/1.5 + .5, 0., 1.);
  vec3 col = mix(vec3(.569,.918,.435), vec3(.149,.816,.937), smoothstep(.08, .36, k));   // the brand gradient, stop for stop
  col = mix(col, vec3(.357,.663,.980), smoothstep(.36, .66, k));
  col = mix(col, vec3(.553,.576,.980), smoothstep(.66, .95, k));
  float a = min(.56*core + .12*glow, .66) * ends;
  vec3 c = mix(vec3(.0392,.0510,.0745), col, a);
  c += (h(gl_FragCoord.xy + t) - .5) / 255.;              // one step of grain, so the fades do not band
  gl_FragColor = vec4(c, 1.);
}`)),n.linkProgram(i);let a=n.getExtension(`KHR_parallel_shader_compile`);if(a)for(;!n.getProgramParameter(i,a.COMPLETION_STATUS_KHR);)await new Promise(e=>requestAnimationFrame(e));if(!n.getProgramParameter(i,n.LINK_STATUS))return null;n.useProgram(i),n.bindBuffer(n.ARRAY_BUFFER,n.createBuffer()),n.bufferData(n.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),n.STATIC_DRAW);let o=n.getAttribLocation(i,`a`);n.enableVertexAttribArray(o),n.vertexAttribPointer(o,2,n.FLOAT,!1,0,0);let s=n.getUniformLocation(i,`r`),c=n.getUniformLocation(i,`t`),l=.5,u=r=>{let i=Math.max(2,Math.round(e.clientWidth*l)),a=Math.max(2,Math.round(e.clientHeight*l));(t.width!==i||t.height!==a)&&(t.width=i,t.height=a,n.viewport(0,0,i,a)),n.uniform2f(s,i,a),n.uniform1f(c,r),n.drawArrays(n.TRIANGLES,0,3)},d=0,f=0,p=0,m=!1,h=!1,g=e=>{d=requestAnimationFrame(g),e-f<33||(p+=Math.min(100,e-f)/1e3,f=e,u(p))},_=e=>{h||e===m||((m=e)?(f=performance.now(),d=requestAnimationFrame(g)):cancelAnimationFrame(d))};return t.addEventListener(`webglcontextlost`,()=>{_(!1),h=!0,t.remove(),e.classList.remove(`is-gl`)}),u(0),e.appendChild(t),requestAnimationFrame(()=>e.classList.add(`is-gl`)),{play:_}}export{e as mountBeam};