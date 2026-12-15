const roundedBox = `
float roundedBox(vec2 p, vec2 halfSize, float r) {
  vec2 q = abs(p) - halfSize + r;
  return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
}
`;

const vertexSource = `
attribute vec2 aPosition;
void main() { gl_Position = vec4(aPosition, 0., 1.); }
`;

const sliderFragment = `
precision mediump float;
uniform vec2 uSize;
uniform vec2 uPixels;
uniform vec4 uTrack;
uniform vec2 uPointer;
uniform float uProgress;
uniform float uThumbWidth;

${roundedBox}

float capsule(vec2 p, float left, float right, float y, float r) {
  return length(p - vec2(clamp(p.x, left, right), y)) - r;
}

vec3 rail(vec2 p, vec3 base, float centerX, float centerY) {
  float groove = capsule(p, uTrack.x + 4., uTrack.x + uTrack.z - 4., centerY, 3.6);
  float fill = capsule(p, uTrack.x + 4., centerX, centerY, 3.6);
  float crossSection = clamp((p.y - centerY) / 7.2 + .5, 0., 1.);
  vec3 channel = mix(vec3(.69, .73, .79), vec3(.83, .86, .89), crossSection);
  vec3 active = mix(vec3(.16, .20, .26), vec3(.31, .37, .46), crossSection);
  channel = mix(channel, active, (1. - smoothstep(-.5, .5, fill)) * step(.001, uProgress));
  base = mix(base, vec3(1.), (1. - smoothstep(0., 1.25, groove)) * .65);
  return mix(base, channel, 1. - smoothstep(-.45, .45, groove));
}

void main() {
  vec2 uv = gl_FragCoord.xy / uPixels;
  vec2 p = vec2(uv.x, 1. - uv.y) * uSize;
  vec2 middle = uSize * .5;
  vec2 widget = p / uSize;
  float edge = roundedBox(p - middle, middle, 13.);
  vec2 pointer = mix(vec2(.28, .18), clamp(uPointer / uSize, 0., 1.), step(0., uPointer.x));
  float reflection = 1. - smoothstep(.05, .82, length((widget - pointer) * vec2(1.05, .94)));
  float bevel = smoothstep(-4.8, -.4, edge);
  float rim = exp(-pow(abs(edge + 1.35) * 1.25, 2.));
  float top = 1. - smoothstep(.1, .72, widget.y);
  vec3 fog = mix(vec3(.83, .87, .92), vec3(.97, .98, .99), top);
  vec3 plate = mix(fog, vec3(1.), reflection * .48);
  plate = mix(plate, vec3(.49, .57, .68), bevel * (.08 + widget.y * .18));
  plate = mix(plate, vec3(1.), rim * (.45 + top * .42));

  float centerY = uTrack.y + uTrack.w * .5;
  float centerX = uTrack.x + uThumbWidth * .5 + (uTrack.z - uThumbWidth) * uProgress;
  vec2 local = p - vec2(centerX, centerY);
  float lensRadius = 10.;
  float lensStraight = uThumbWidth * .5 - lensRadius;
  float lens = capsule(local, -lensStraight, lensStraight, 0., lensRadius);
  float shadow = 1. - smoothstep(-2.8, 5., capsule(local, -lensStraight, lensStraight, 2.4, lensRadius));
  vec3 color = rail(p, plate, centerX, centerY);
  color = mix(color, vec3(.19, .25, .34), shadow * .28);

  if (lens < 1.) {
    // The capsule normal bends a second sample of the rail through the thumb.
    vec2 roundPart = vec2(local.x - clamp(local.x, -lensStraight, lensStraight), local.y);
    vec2 normalXY = roundPart / lensRadius;
    float depth = sqrt(max(.01, 1. - dot(normalXY, normalXY)));
    vec3 normal = normalize(vec3(normalXY, depth));
    vec2 samplePoint = p + refract(vec3(0., 0., -1.), normal, .685).xy * 10.;
    vec3 through = rail(samplePoint, plate, centerX, centerY);
    float fresnel = pow(1. - normal.z, 2.2);
    vec3 lightDir = normalize(vec3(clamp(pointer.x * 1.4 - .75, -.65, .65), -.53, .8));
    float glint = pow(max(0., dot(normal, lightDir)), 21.);
    float shoulder = pow(max(0., dot(normal, lightDir)), 4.);
    float upperLip = exp(-pow(abs(lens + 1.2) * 1.2, 2.)) * (1. - smoothstep(-5., 3., local.y));
    vec3 glass = mix(vec3(.88, .92, .98), through, .24 + fresnel * .3);
    glass = mix(glass, vec3(.50, .60, .72), fresnel * smoothstep(-1., 9., local.y) * .48);
    glass = mix(glass, vec3(1.), clamp(shoulder * .29 + glint * .37 + upperLip * .67, 0., 1.));
    color = mix(color, glass, 1. - smoothstep(-.52, .52, lens));
  }
  gl_FragColor = vec4(color, 1. - smoothstep(-.55, .55, edge));
}
`;

function compile(gl: WebGLRenderingContext, type: number, source: string) {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
  gl.deleteShader(shader);
  return null;
}

function createRenderer(gl: WebGLRenderingContext, fragmentSource: string) {
  const vertex = compile(gl, gl.VERTEX_SHADER, vertexSource);
  const fragment = compile(gl, gl.FRAGMENT_SHADER, fragmentSource);
  const program = vertex && fragment && gl.createProgram();
  if (program) {
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
  }
  gl.deleteShader(vertex);
  gl.deleteShader(fragment);
  if (!program) return null;
  const buffer = gl.getProgramParameter(program, gl.LINK_STATUS) ? gl.createBuffer() : null;
  if (!buffer) {
    gl.deleteProgram(program);
    return null;
  }
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "aPosition");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  return {
    uniform: (name: string) => gl.getUniformLocation(program, name),
    dispose() { gl.deleteBuffer(buffer); gl.deleteProgram(program); },
  };
}

function mountGlass(
  canvas: HTMLCanvasElement,
  fragment: string,
  bind: (gl: WebGLRenderingContext, uniform: (name: string) => WebGLUniformLocation | null) => (bounds: DOMRect, widget: HTMLElement) => void,
) {
  const widget = canvas.parentElement;
  const context = canvas.getContext("webgl", { antialias: false, premultipliedAlpha: false, powerPreference: "low-power" });
  if (!context || !widget) return null;
  const gl = context;

  function prepare() {
    const renderer = createRenderer(gl, fragment);
    return renderer && {
      size: renderer.uniform("uSize"),
      pixels: renderer.uniform("uPixels"),
      pointer: renderer.uniform("uPointer"),
      update: bind(gl, renderer.uniform),
      dispose: renderer.dispose,
    };
  }

  let renderer = prepare();
  let frame = 0;
  let pointer: { x: number; y: number } | null = null;
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const paint = () => {
    frame = 0;
    const bounds = canvas.getBoundingClientRect();
    if (!renderer || !bounds.width || !bounds.height) return;
    const dpr = Math.min(window.devicePixelRatio, 2);
    const width = Math.max(1, Math.round(bounds.width * dpr));
    const height = Math.max(1, Math.round(bounds.height * dpr));
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    gl.viewport(0, 0, width, height);
    gl.uniform2f(renderer.size, bounds.width, bounds.height);
    gl.uniform2f(renderer.pixels, width, height);
    gl.uniform2f(renderer.pointer, pointer ? pointer.x - bounds.left : -1, pointer ? pointer.y - bounds.top : -1);
    renderer.update(bounds, widget);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    widget.dataset.glass = "";
  };
  const draw = () => {
    if (!frame) frame = requestAnimationFrame(paint);
  };
  const onPointer = (event: PointerEvent) => {
    if (reducedMotion.matches) return;
    pointer = { x: event.clientX, y: event.clientY };
    draw();
  };
  const onLeave = () => { pointer = null; draw(); };
  const onLost = (event: Event) => {
    event.preventDefault();
    renderer = null;
    delete widget.dataset.glass;
  };
  const onRestored = () => { renderer = prepare(); draw(); };
  const resize = new ResizeObserver(draw);
  resize.observe(canvas);
  widget.addEventListener("pointermove", onPointer);
  widget.addEventListener("pointerleave", onLeave);
  canvas.addEventListener("webglcontextlost", onLost);
  canvas.addEventListener("webglcontextrestored", onRestored);
  draw();
  return {
    draw,
    dispose() {
      cancelAnimationFrame(frame);
      resize.disconnect();
      widget.removeEventListener("pointermove", onPointer);
      widget.removeEventListener("pointerleave", onLeave);
      canvas.removeEventListener("webglcontextlost", onLost);
      canvas.removeEventListener("webglcontextrestored", onRestored);
      delete widget.dataset.glass;
      renderer?.dispose();
    },
  };
}


export function mountSliderGlass(canvas: HTMLCanvasElement, input: HTMLInputElement) {
  return mountGlass(canvas, sliderFragment, (gl, uniform) => {
    const track = uniform("uTrack");
    const progress = uniform("uProgress");
    const thumbWidth = uniform("uThumbWidth");
    return bounds => {
      const rail = input.getBoundingClientRect();
      gl.uniform4f(track, rail.left - bounds.left, rail.top - bounds.top, rail.width, rail.height);
      gl.uniform1f(progress, (input.valueAsNumber - Number(input.min)) / (Number(input.max) - Number(input.min)));
      gl.uniform1f(thumbWidth, parseFloat(getComputedStyle(input).getPropertyValue("--thumb-width")));
    };
  });
}

const inboxFragment = `
precision highp float;
uniform vec2 uSize, uPixels, uPointer;
uniform float uRadius, uOpacity;
uniform vec3 uShoulderTint, uRimTint;

${roundedBox}

void main() {
  vec2 uv = vec2(gl_FragCoord.x / uPixels.x, 1. - gl_FragCoord.y / uPixels.y);
  vec2 p = (uv - .5) * uSize;
  vec2 q = abs(p) - uSize * .5 + uRadius;
  float edge = roundedBox(p, uSize * .5, uRadius);
  vec2 corner = max(q, 0.);
  vec2 n = sign(p) * (length(corner) > .001 ? normalize(corner) : (q.x > q.y ? vec2(1.,0.) : vec2(0.,1.)));
  vec2 light = uPointer.x < 0. ? vec2(-.71,-.7) : normalize(uPointer - uSize * .5 + vec2(.01));
  float depth = max(0., -edge);
  float spec = pow(max(dot(n,light),0.), 3.) + .8 * pow(max(dot(n,-light),0.), 6.);
  float rim = exp(-depth / 1.65), shoulder = exp(-depth / 6.8);
  float reflection = (.77 * rim + .29 * shoulder) * spec;
  vec3 tint = mix(uShoulderTint, uRimTint, rim);
  gl_FragColor = vec4(tint, min(.98, reflection) * smoothstep(0., .45, uOpacity) * (1. - smoothstep(-.6,.4,edge)));
}
`;

export function mountInboxGlass(canvas: HTMLCanvasElement) {
  const glass = mountGlass(canvas, inboxFragment, (gl, uniform) => {
    const radius = uniform("uRadius");
    const opacity = uniform("uOpacity");
    const shoulderTint = uniform("uShoulderTint");
    const rimTint = uniform("uRimTint");
    return (bounds, widget) => {
      const style = getComputedStyle(widget);
      gl.uniform1f(radius, parseFloat(style.borderTopLeftRadius) * bounds.width / canvas.clientWidth);
      gl.uniform1f(opacity, Number(style.getPropertyValue("--inbox-opacity")));
      gl.uniform3fv(shoulderTint, style.getPropertyValue("--lens-shoulder-tint").trim().split(/\s+/).map(Number));
      gl.uniform3fv(rimTint, style.getPropertyValue("--lens-rim-tint").trim().split(/\s+/).map(Number));
    };
  });
  if (!glass) return null;
  const theme = new MutationObserver(glass.draw);
  theme.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  return {
    draw: glass.draw,
    dispose() {
      theme.disconnect();
      glass.dispose();
    },
  };
}
