import {
  Camera, FramebufferTexture, LinearFilter, Mesh, NoBlending, PlaneGeometry,
  Scene, ShaderMaterial, Vector2, Vector4, type WebGLRenderer,
} from "three";
import type { LayoutCache } from "./layoutCache";

// Sample the composited Earth (including the atmosphere and comets) before the
// browser lays out form controls. All coordinates below are framebuffer pixels.
export function createCheckerLens(renderer: WebGLRenderer, layout: LayoutCache) {
  const scene = new Scene();
  const camera = new Camera();
  const geometry = new PlaneGeometry(2, 2);
  let texture: FramebufferTexture | null = null;
  const uniforms = {
    sceneColor: { value: null as FramebufferTexture | null },
    lens: { value: new Vector4() },
    bufferSize: { value: new Vector2() },
    copyOrigin: { value: new Vector2() },
    copySize: { value: new Vector2() },
    radius: { value: 0 },
    dispersion: { value: 0 },
  };
  const material = new ShaderMaterial({
    uniforms, depthTest: false, depthWrite: false, blending: NoBlending,
    vertexShader: `
      uniform vec4 lens;
      uniform vec2 bufferSize;
      void main(){
        vec2 pixel = lens.xy + position.xy * lens.zw;
        gl_Position = vec4(pixel / bufferSize * 2. - 1., 0., 1.);
      }`,
    fragmentShader: `
      uniform sampler2D sceneColor;
      uniform vec4 lens;
      uniform vec2 copyOrigin, copySize;
      uniform float radius, dispersion;
      void main(){
        vec2 p = gl_FragCoord.xy - lens.xy;
        vec2 q = abs(p) - lens.zw + radius;
        vec2 corner = max(q, 0.);
        float depth = radius - length(corner) - min(max(q.x, q.y), 0.);
        if (depth < 0.) discard;
        vec2 direction = length(corner) > .001 ? normalize(corner)
          : (q.x > q.y ? vec2(1.,0.) : vec2(0.,1.));
        // Across a quarter-circle bevel the horizontal normal falls from one
        // at the outside to zero on the flat face, as on the Blender master.
        float bevel = clamp(1. - depth / (radius * .64), 0., 1.);
        vec2 normal = direction * sign(p) * bevel;
        vec2 uv = (gl_FragCoord.xy - copyOrigin - p * .065 - normal * radius * .94) / copySize;
        vec2 spread = normal * radius * dispersion / copySize;
        vec4 center = texture2D(sceneColor, uv);
        vec4 red = texture2D(sceneColor, uv - spread);
        vec4 blue = texture2D(sceneColor, uv + spread);
        gl_FragColor = vec4(min(vec3(red.r, center.g, blue.b), vec3(center.a)), center.a);
      }`,
  });
  const quad = new Mesh(geometry, material);
  quad.frustumCulled = false;
  scene.add(quad);

  function draw(element: HTMLElement, dispersion: number) {
    layout.sync();
    const { area, corner, border } = layout.read(element, () => ({
      area: element.getBoundingClientRect(),
      corner: parseFloat(getComputedStyle(element).borderTopLeftRadius),
      border: element.offsetWidth,
    }));
    const canvas = layout.read(renderer.domElement, () => renderer.domElement.getBoundingClientRect());
    if (!canvas.width || !canvas.height || !area.width || !area.height) return;
    const size = renderer.getDrawingBufferSize(uniforms.bufferSize.value);
    const sx = size.x / canvas.width, sy = size.y / canvas.height;
    const left = (area.left - canvas.left) * sx, bottom = (canvas.bottom - area.bottom) * sy;
    const w = area.width * sx, h = area.height * sy;
    const x = Math.max(0, Math.floor(left)), y = Math.max(0, Math.floor(bottom));
    const cw = Math.min(size.x, Math.ceil(left + w)) - x;
    const ch = Math.min(size.y, Math.ceil(bottom + h)) - y;
    if (cw <= 0 || ch <= 0) return;
    if (texture?.image.width !== cw || texture?.image.height !== ch) {
      texture?.dispose();
      texture = new FramebufferTexture(cw, ch);
      texture.minFilter = texture.magFilter = LinearFilter;
      uniforms.sceneColor.value = texture;
    }
    uniforms.lens.value.set(left + w / 2, bottom + h / 2, w / 2, h / 2);
    uniforms.radius.value = Math.min(w / 2, h / 2, corner * w / border);
    uniforms.copySize.value.set(cw, ch);
    uniforms.dispersion.value = dispersion;
    renderer.copyFramebufferToTexture(texture, uniforms.copyOrigin.value.set(x, y));
    renderer.autoClear = false;
    renderer.render(scene, camera);
    renderer.autoClear = true;
  }
  return { draw, dispose() { texture?.dispose(); material.dispose(); geometry.dispose(); } };
}
