var e={bg:`#0A0D13`,blue:{hex:`#5C9DFF`,max:.3},purple:{hex:`#B29AFF`,max:.28},lime:{hex:`#C6F432`,max:.15}},t=e=>[1,3,5].map(t=>(parseInt(e.slice(t,t+2),16)/255).toFixed(4)).join(`,`),n=`precision mediump float;
uniform vec2 r; uniform float t; uniform vec2 m;
float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = .5, s = 0.; for (int i = 0; i < 4; i++) { s += a*n(p); p = p*2.03 + 11.7; a *= .5; } return s; }
void main(){
  vec2 uv = gl_FragCoord.xy / r;
  vec2 p = (gl_FragCoord.xy - .5*r) / r.y;
  p += (m - .5) * .06;                                   // the light leans a little toward the pointer
  vec2 q = p * 1.15;
  q += .42 * vec2(fbm(q + vec2(0., t*.05)), fbm(q + vec2(5.2, -t*.04)));   // folded once, so it flows instead of sliding
  float nb = fbm(q*1.1 + vec2(t*.03, 0.));
  float np = fbm(q*.95 + vec2(3.1, 1.7 - t*.025));
  float nv = fbm(q*1.5 + vec2(7.3 + t*.04, 2.9));
  float wb = smoothstep(.62, 0., uv.x) * (.35 + 1.1*nb);                 // blue: the left wall
  float wp = smoothstep(.38, 1., uv.x) * (.35 + 1.1*np);                 // purple: the right wall
  float y = p.y - .12 - .2*sin(p.x*1.3 + t*.11) - (nv - .5)*.55;
  float wv = exp(-y*y / .075) * smoothstep(-.75, .1, p.x) * smoothstep(1.25, .25, p.x) * (.8 + .8*nv);   // lime: one broad ribbon between them
  wb *= 1. - .85*min(wv, 1.);                                           // lime takes blue's place where they meet, so the two never mix to teal
  float fade = smoothstep(0., .5, uv.y);                                // into the page colour at the bottom
  vec3 c = vec3(${t(e.bg)});
  c = mix(c, vec3(${t(e.blue.hex)}), min(wb, 1.) * ${e.blue.max.toFixed(2)} * fade);
  c = mix(c, vec3(${t(e.purple.hex)}), min(wp, 1.) * ${e.purple.max.toFixed(2)} * fade);
  c = mix(c, vec3(${t(e.lime.hex)}), min(wv, 1.) * ${e.lime.max.toFixed(2)} * fade);
  c += (h(gl_FragCoord.xy + t) - .5) / 255.;             // one step of grain, so the fades do not band
  gl_FragColor = vec4(c, 1.);
}`;function r(e){let t=document.createElement(`canvas`),r=t.getContext(`webgl`,{antialias:!1,alpha:!1,powerPreference:`low-power`});if(!r)return null;let i=(e,t)=>{let n=r.createShader(e);return r.shaderSource(n,t),r.compileShader(n),n},a=r.createProgram();if(r.attachShader(a,i(r.VERTEX_SHADER,`attribute vec2 a; void main(){ gl_Position = vec4(a, 0., 1.); }`)),r.attachShader(a,i(r.FRAGMENT_SHADER,n)),r.linkProgram(a),!r.getProgramParameter(a,r.LINK_STATUS))return null;r.useProgram(a),r.bindBuffer(r.ARRAY_BUFFER,r.createBuffer()),r.bufferData(r.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),r.STATIC_DRAW);let o=r.getAttribLocation(a,`a`);r.enableVertexAttribArray(o),r.vertexAttribPointer(o,2,r.FLOAT,!1,0,0);let s=r.getUniformLocation(a,`r`),c=r.getUniformLocation(a,`t`),l=r.getUniformLocation(a,`m`),u=.5,d=()=>{let n=Math.max(2,Math.round(e.clientWidth*u)),i=Math.max(2,Math.round(e.clientHeight*u));(t.width!==n||t.height!==i)&&(t.width=n,t.height=i,r.viewport(0,0,n,i))},f=new ResizeObserver(d);f.observe(e);let p=.5,m=.5,h=.5,g=.5,_=e=>{h=e.clientX/innerWidth,g=1-e.clientY/innerHeight},v=0,y=0,b=0,x=!1,S=!1,C=e=>{v=requestAnimationFrame(C),e-y<33||(b+=2.4*Math.min(100,e-y)/1e3,y=e,p+=(h-p)*.04,m+=(g-m)*.04,r.uniform2f(s,t.width,t.height),r.uniform1f(c,b),r.uniform2f(l,p,m),r.drawArrays(r.TRIANGLES,0,3))},w=e=>{S||e===x||((x=e)?(y=performance.now(),v=requestAnimationFrame(C),addEventListener(`pointermove`,_,{passive:!0})):(cancelAnimationFrame(v),removeEventListener(`pointermove`,_)))};return t.addEventListener(`webglcontextlost`,()=>{w(!1),S=!0,t.remove(),e.classList.remove(`is-gl`)}),d(),r.uniform2f(s,t.width,t.height),r.uniform1f(c,0),r.uniform2f(l,.5,.5),r.drawArrays(r.TRIANGLES,0,3),e.appendChild(t),requestAnimationFrame(()=>e.classList.add(`is-gl`)),{play:w,destroy:()=>{w(!1),S=!0,f.disconnect(),t.remove(),e.classList.remove(`is-gl`),r.getExtension(`WEBGL_lose_context`)?.loseContext()}}}export{r as mountLight};