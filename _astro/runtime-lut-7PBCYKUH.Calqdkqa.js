import{n as e,t}from"./runtime-chunk-ZUHRLVOX.CTmMMbKo.js";import{t as n}from"./runtime-chunk-MOUH5ZQS.Da_20_2B.js";import{i as r,l as i}from"./runtime-chunk-FKSX7UED.Vk0QOlGm.js";import{a,r as o}from"./runtime-chunk-FET6WSRM.JSw2bsHO.js";import{ht as s,r as c,rr as l}from"./runtime-chunk-RL4LLH2Q.B43WjNRb.js";var u=class extends r{constructor(){super(`SplineLutEffect`,`
uniform highp sampler3D lutTexture;
uniform vec3 lutScale;
uniform vec3 lutOffset;
uniform vec2 lutTexel;
uniform float lutIntensity;

void mainImage(const in vec4 inputColor, const in vec2 uv, out vec4 outputColor) {
	vec3 lutCoord = clamp(inputColor.rgb * lutScale + lutOffset, 0.0, 1.0) * lutTexel.x + lutTexel.y;
	vec3 lutGraded = texture(lutTexture, lutCoord).rgb;
	outputColor = vec4(mix(inputColor.rgb, lutGraded, lutIntensity), inputColor.a);
}
`,{blendFunction:i.NORMAL,uniforms:new Map([[`lutTexture`,new s(null)],[`lutScale`,new s(new l(1,1,1))],[`lutOffset`,new s(new l(0,0,0))],[`lutTexel`,new s(new c(1,0))],[`lutIntensity`,new s(0)]])})}},d=class extends n{constructor(){super(u),this._look=``,this._intensity=1,this._active=!1}get look(){return this._look}set look(n){if(n===this._look)return;this._look=n;let r=this.effect.uniforms,i=typeof n==`string`?e(n):null;if(i){let e=t(i.lut);this._active=!0,r.get(`lutTexture`).value=i.texture,r.get(`lutScale`).value.fromArray(e.scale),r.get(`lutOffset`).value.fromArray(e.offset),r.get(`lutTexel`).value.set(e.texelScale,e.texelOffset)}else this._active=!1,r.get(`lutTexture`).value=null,o(`lut look "${String(n)}"`,`webgl`);this._syncIntensity()}get intensity(){return this._intensity}set intensity(e){this._intensity=typeof e==`number`&&Number.isFinite(e)?Math.min(1,Math.max(0,e)):1,this._syncIntensity()}_syncIntensity(){this.effect.uniforms.get(`lutIntensity`).value=this._active?this._intensity:0}};a(`lut`,()=>new d);