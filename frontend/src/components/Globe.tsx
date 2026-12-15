import { createCheckerLens } from "../lib/checkerLens";
import { createLayoutCache } from "../lib/layoutCache";
import { basePlacement, type Placement } from "./LayoutControls";
import previewSurfaceUrl from "../assets/earth-surface-preview.webp";
import previewLayersUrl from "../assets/earth-layers-preview.webp";
import surfaceUrl from "../assets/earth-surface.webp";
import layersUrl from "../assets/earth-layers.webp";
import { useEffect, useRef } from "react";
import { useReducedMotion } from "motion/react";
import {
  TextureLoader, AdditiveBlending, AlwaysStencilFunc, BackSide, type Blending, BufferAttribute, BufferGeometry, Color, ColorManagement, DoubleSide, EqualStencilFunc, Group, InvertStencilOp, Line,
  LineBasicMaterial, LineLoop, LineSegments, LinearSRGBColorSpace, type Material, Mesh, MeshBasicMaterial, NormalBlending, PerspectiveCamera, PlaneGeometry, Points,
  Scene, ShaderMaterial, SphereGeometry, type Texture, Vector2, Vector3, Vector4, WebGLRenderer,
} from "three";
import { DESKTOP_POINTS, HALO_FS, networkGeometry, PHONE_POINTS, sparkleGeometry, SPARKLE_FS, SPARKLE_VS, SURFACE_VS } from "../lib/globeShell";
import type { Theme } from "../lib/theme";
import type { Pt, Side } from "../lib/themeSwitch";

// The dotted globe from the prototype (docs/design/prototype-globe.html, "globe"), ported as is: same geometry, colours, timings and
// weights. Changes: everything it creates is disposed on unmount, one animation loop at most (the prototype could start a second one
// when a tab came back), pointercancel ends a drag, and with reduced motion the static globe is drawn only when it is dragged or resized.
// Colours (2026-10-18): read from the theme's --globe-* / --arc-* tokens in styles.css (the dark values are the prototype's) and re-read when
// the theme changes, without rebuilding the scene. The light theme draws with normal blending: additive light vanishes on a light page.
// The light theme uses the satellite maps from the Blender Earth study. Both styles share
// the rotating geographic coordinate system, live arcs and view-transition stencil.
type RouteKind = "wci" | "ddos";

/* Simulation driven by real published rankings (a snapshot, not live; decision G2):
   red    = cybercrime hubs, World Cybercrime Index (Bruce et al., PLOS ONE, 2024). Scores 1-5 as published; ranks 6-10 in published order, weights estimated.
   orange = top-10 DDoS source countries, Cloudflare DDoS threat report Q4 2025 (ranked, no shares published -> weight 10..1).
   every line lands in Cloudflare's top-10 most attacked locations, Q4 2025 (ranked -> weight 10..1). */
const P = {
  CN: [[39.9, 116.4], [31.23, 121.47], [23.13, 113.26]], US: [[40.71, -74.0], [37.77, -122.42], [41.88, -87.63], [29.76, -95.37]],
  RU: [[55.75, 37.62], [59.94, 30.31], [56.84, 60.6]], UA: [[50.45, 30.52], [49.99, 36.23], [46.48, 30.72]], NG: [[6.52, 3.38], [9.08, 7.4]],
  RO: [[44.43, 26.1], [46.77, 23.6]], KP: [[39.03, 125.75]], GB: [[51.51, -0.13], [53.48, -2.24]], BR: [[-23.55, -46.63], [-22.91, -43.17], [-15.79, -47.88]],
  IN: [[28.61, 77.21], [19.08, 72.88], [12.97, 77.59], [22.57, 88.36]], BD: [[23.81, 90.41]], EC: [[-0.18, -78.47], [-2.19, -79.89]],
  ID: [[-6.2, 106.85], [-7.25, 112.75]], AR: [[-34.6, -58.38]], HK: [[22.32, 114.17]], VN: [[21.03, 105.85], [10.82, 106.63]],
  TW: [[25.03, 121.56]], SG: [[1.35, 103.82]], PE: [[-12.05, -77.04]], DE: [[52.52, 13.4], [50.11, 8.68]], AZ: [[40.41, 49.87]],
} satisfies Record<string, [number, number][]>;
type Code = keyof typeof P;
const NAME: Record<Code, string> = { CN: "China", US: "United States", RU: "Russia", UA: "Ukraine", NG: "Nigeria", RO: "Romania", KP: "North Korea", GB: "UK", BR: "Brazil", IN: "India",
  BD: "Bangladesh", EC: "Ecuador", ID: "Indonesia", AR: "Argentina", HK: "Hong Kong", VN: "Vietnam", TW: "Taiwan", SG: "Singapore", PE: "Peru", DE: "Germany", AZ: "Azerbaijan" };
const WCI: [Code, number][] = [["RU", 58.39], ["UA", 36.44], ["CN", 27.84], ["US", 25.01], ["NG", 21.28], ["RO", 15], ["KP", 11], ["GB", 9], ["BR", 8.5], ["IN", 6]];
const ranked = (codes: Code[]): [Code, number][] => codes.map((c, i) => [c, 10 - i]);
const CF_SRC = ranked(["BD", "EC", "ID", "AR", "HK", "UA", "VN", "TW", "SG", "PE"]);
const CF_TGT = ranked(["CN", "HK", "DE", "BR", "US", "GB", "VN", "AZ", "IN", "SG"]);

const R = 100;   // globe radius
const N = 72;    // points per arc

function vec(lat: number, lon: number, r = R) {
  const phi = (90 - lat) * Math.PI / 180, th = (lon + 180) * Math.PI / 180;
  return new Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th));
}
function pick(list: [Code, number][]): Code {
  const tot = list.reduce((a, [, w]) => a + w, 0); let r = Math.random() * tot;
  for (const [c, w] of list) { if ((r -= w) <= 0) return c; }
  return list[0][0];
}
function spot(c: Code) {
  const p = P[c][Math.floor(Math.random() * P[c].length)];
  return vec(p[0] + (Math.random() - .5) * 2.2, p[1] + (Math.random() - .5) * 2.2).normalize();
}
// Blue Marble (August 2004), Black Marble (2016), MODIS clouds and GEBCO relief.
const EARTH_VS = `varying vec2 vUv; varying vec3 vNormal; varying vec3 vEye;
void main(){
  vUv = uv;
  vNormal = normalMatrix * normal;
  vec4 viewPosition = modelViewMatrix * vec4(position,1.);
  vEye = -viewPosition.xyz;
  gl_Position = projectionMatrix * viewPosition;
}`;
const EARTH_FS = `uniform sampler2D surfaceMap, layersMap;
uniform float photo;
varying vec2 vUv; varying vec3 vNormal; varying vec3 vEye;
void main(){
  vec3 n = normalize(vNormal);
  vec3 sun = normalize(vec3(-.94,.43,-.16));
  float solar = dot(n,sun);
  float day = smoothstep(-.11,.52,solar);
  vec3 color = mix(vec3(.006,.011,.025),vec3(.030,.106,.24),day);
  if (photo > 0.) {
    vec2 surfaceUV = vUv;
    vec3 maps = texture2D(layersMap,surfaceUV).rgb;
    vec3 surface = texture2D(surfaceMap,surfaceUV).rgb;
    float relief = maps.b - texture2D(layersMap,surfaceUV+vec2(.0005,.00035)).b;
    float clouds = smoothstep(.04,.88,maps.g);
    vec3 base = mix(surface * (1.+clamp(relief,-.2,.2)), vec3(.90,.95,1.),clouds);
    vec3 satellite = base * mix(vec3(.047,.071,.105),vec3(.88,.95,1.07),day);
    satellite += mix(vec3(1.,.52,.23),vec3(1.,.92,.74),maps.r) * pow(maps.r,1.28) * 2.1
                 * (1.-smoothstep(-.20,.09,solar)) * (1.-.91*clouds);
    color = mix(color,satellite,photo);
  }
  float limb = pow(1.-max(0.,dot(n,normalize(vEye))),2.8);
  color += vec3(.17,.64,.99) * limb * (.03+1.25*smoothstep(-.15,.65,solar));
  color += vec3(.027,.082,.16)*day;
  gl_FragColor=vec4(color,1.);
}`;

function dispose(o: Mesh | Points | Line) {
  o.geometry.dispose();
  (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose());
}

// The glowing part of the comet follows the leading section of the same arc as the origin line.
const tracerVertex = `
  uniform vec3 tip, middle, back;
  varying vec2 profile;
  void main() {
    float t = uv.x;
    vec3 control = middle * 2. - (tip + back) * .5;
    vec3 center = mix(mix(back, control, t), mix(control, tip, t), t);
    vec4 mv = modelViewMatrix * vec4(center, 1.);
    vec3 tangent = mat3(modelViewMatrix) * mix(control-back, tip-control, t);
    vec2 screenTangent = tangent.xy - mv.xy * (tangent.z / mv.z);
    vec2 side = vec2(-screenTangent.y, screenTangent.x) / max(length(screenTangent), .0001);
    float across = uv.y * 2. - 1.;
    mv.xy += side * across * mix(.45, 2.25, t);
    profile = vec2(t, across);
    gl_Position = projectionMatrix * mv;
  }`;
const tracerFragment = `
  uniform vec3 tint;
  varying vec2 profile;
  void main() {
    float t = profile.x;
    float across = abs(profile.y);
    float nose = 1. - smoothstep(.86, 1., t);
    float fade = smoothstep(0., .9, t) * nose;
    float halo = exp(-across * across * 3.8) * (1. - smoothstep(.72, 1., across));
    float core = exp(-across * across * 38.);
    float hot = core * smoothstep(.32, .86, t);
    vec3 color = mix(tint, vec3(1.), .68 * hot);
    gl_FragColor = vec4(color, fade * mix(.52 * halo, 1., core));
  }`;

// A spherical cap follows the globe's curvature, including at grazing angles.
const impactRadius = .36;
const impactVertex = `
  varying float angle;
  void main() {
    angle = (1. - uv.y) * ${impactRadius};
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
  }`;
const impactFragment = `
  varying float angle;
  uniform float age;
  uniform vec3 tint;
  float ring(float radius, float width) {
    float d = (angle - radius) / width;
    return exp(-d*d);
  }
  float shock(float delay, float reach, float width) {
    float t = clamp((age-delay)/1.4, 0., 1.);
    float radius = reach * (1.-pow(1.-t,3.));
    return step(delay,age) * ring(radius,width) * pow(1.-t,1.1);
  }
  void main() {
    float flash = exp(-angle*angle*1800.) * pow(max(0.,1.-age/.6),2.);
    float rings = shock(0.,.14,.006);
    float alpha = clamp(flash + rings,0.,1.);
    gl_FragColor = vec4(mix(tint,vec3(1.),.6*flash),alpha);
  }`;

type Arc = { id: number; line: Line<BufferGeometry, LineBasicMaterial>; tip: Vector3;
  trail: Mesh<PlaneGeometry, ShaderMaterial>; pts: Float32Array; tipIndex: number; b: Vector3; kind: RouteKind; t: number; dur: number; hit: boolean; ev: [Code, Code] };
type Ripple = { m: Mesh<SphereGeometry, ShaderMaterial>; t: number; kind: RouteKind; location: Vector3; label: HTMLSpanElement; width: number };

// The theme's globe colours, from the tokens on <html> (styles.css). Colours are "#rrggbb" or CSS rgb() with percentages, which three's Color reads.
function readPalette() {
  const cs = getComputedStyle(document.documentElement), v = (name: string) => cs.getPropertyValue(name).trim();
  const color = (name: string) => new Color().setStyle(v(name)), shaded = v("--globe-style") === "shaded";
  return {
    rim: color("--globe-rim"), rimGain: parseFloat(v("--globe-rim-gain")),
    blending: (v("--globe-blend") === "normal" ? NormalBlending : AdditiveBlending) as Blending,
    shaded, lensDispersion: Number(v("--lens-dispersion")),
    rimMid: parseFloat(v("--globe-rim-mid")) || 0, rimReach: parseFloat(v("--globe-rim-reach")) || 1,
    arc: { wci: color("--arc-wci"), ddos: color("--arc-ddos") } as Record<RouteKind, Color>, arcOpacity: parseFloat(v("--arc-opacity")),
  };
}
type Palette = ReturnType<typeof readPalette>;
type Look = Palette;
// Blending is GL state that three reads at every draw; only an opaque material's shader depends on it (three's "opaque" program parameter), and
// needsUpdate would make three look the shader up again. The theme switch changes the blending twice a frame, so it is set without it here.
function blend(m: Material, b: Blending) {
  if (m.blending !== b) { m.blending = b; if (!m.transparent) m.needsUpdate = true; }
}

type Props = { placement?: Placement; dim?: boolean; theme?: Theme };

// The theme switch (lib/themeSwitch.ts) talks to the mounted globe through these; with no globe (no WebGL) they return null / do nothing.
// The switch clips snapshots of the page (View Transitions) along a moving edge. The globe is not in those snapshots: its stage has a group of
// its own whose live view shows in both themes, and while the switch runs the globe draws itself twice a frame through a stencil cut from the
// page's clip polygon, the old theme's look on one side and the new theme's on the other. So it keeps turning (and can be dragged) and still
// changes along exactly the page's edge. The switch draws those frames itself (clipGlobe), so the globe and the page use the same polygon in
// the same frame. No arc starts during a switch; the ones in flight hurry (1.5 x) and land as usual.
const SWITCH_RATIO = 1;   // the globe's pixel ratio while the theme switch draws it
export type GlobeCircle = { cx: number; cy: number; r: number };   // CSS px from the top left of the screen
let link: { circle: () => GlobeCircle; begin: (newInside: boolean) => void; retheme: () => void; clip: (now: number, pts: Pt[], side: Side) => void; end: () => void } | null = null;
/** The globe's circle on screen (centre and radius), from its camera. */
export const globeCircle = (): GlobeCircle | null => link?.circle() ?? null;
/** A switch begins, before the old page is snapshotted: the globe keeps the old theme's look, starts no new arcs and speeds up the ones in
    flight. newInside: the new theme is the one inside the clip polygon (the comet), else the old one is (the black hole). */
export const beginGlobeSwitch = (newInside: boolean) => link?.begin(newInside);
/** The theme has changed (in the switch's callback): reads the new theme's look. */
export const rethemeGlobe = () => link?.retheme();
/** One frame of the switch at `now` (performance.now()): moves the globe on and draws it, the inside theme within `pts` (the page's clip polygon,
    screen px) and the other one outside; `side`: where the globe's reach lies against it (drawn once when all of it is on one side). From the
    first call on, the switch draws every frame and the globe's own loop waits. */
export const clipGlobe = (now: number, pts: Pt[], side: Side) => link?.clip(now, pts, side);
/** The switch is over: one look again, new arcs again, and the globe's own loop again, counting the time since the switch's last frame. */
export const endGlobeSwitch = () => link?.end();

// Keep one scene mounted as the user moves between the input and its result.
export default function Globe({ dim = false, theme, placement = basePlacement }: Props) {
  const placementRef = useRef(placement);
  const updateCameras = useRef<(() => void) | null>(null);
  useEffect(() => {
    placementRef.current = placement;
    updateCameras.current?.();
  }, [placement]);
  const stageRef = useRef<HTMLDivElement>(null);
  const repaint = useRef<(() => void) | null>(null);   // re-reads the palette; set while the scene exists
  const reduced = useReducedMotion() ?? false;   // read once at mount, like the prototype's RM

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    // Keep palette colors in their CSS color space for the globe shaders.
    ColorManagement.enabled = false;
    let renderer: WebGLRenderer;
    try {
      renderer = new WebGLRenderer({ antialias: true, alpha: true, stencil: true });   // the stencil: the theme switch's two sides
    } catch {
      return;   // no WebGL: the page works without the globe
    }
    renderer.outputColorSpace = LinearSRGBColorSpace;
    const canvas = renderer.domElement, html = document.documentElement;
    stage.appendChild(canvas);
    const scene = new Scene();
    const camera = new PerspectiveCamera(42, 1, 1, 2000);
    const globe = new Group();
    scene.add(globe);

    let look = readPalette(), pal = look;
    let disposed = false;
    const loader = new TextureLoader();
    const earthUniforms = {
      surfaceMap: { value: null as Texture | null },
      layersMap: { value: null as Texture | null },
      photo: { value: 0 },
    };
    const shadedMat = new ShaderMaterial({vertexShader: EARTH_VS, fragmentShader: EARTH_FS,
      uniforms: earthUniforms});
    let earthTier: 0 | 1 | 2 = 0;
    let loadingEarth = false;
    let detailTimer = 0;

    async function loadEarth(tier: 1 | 2) {
      loadingEarth = true;
      const urls = tier === 1 ? [previewSurfaceUrl, previewLayersUrl] : [surfaceUrl, layersUrl];
      const [surface, layers] = await Promise.allSettled(urls.map(url => loader.loadAsync(url)));
      loadingEarth = false;
      if (disposed || surface.status === "rejected" || layers.status === "rejected") {
        if (surface.status === "fulfilled") surface.value.dispose();
        if (layers.status === "fulfilled") layers.value.dispose();
        return;
      }
      // Swap the matching terrain and packed layers together, including during a theme switch.
      earthUniforms.surfaceMap.value?.dispose();
      earthUniforms.layersMap.value?.dispose();
      earthUniforms.surfaceMap.value = surface.value;
      earthUniforms.layersMap.value = layers.value;
      earthTier = tier;
      if (reduced) {
        earthUniforms.photo.value = 1;
        redraw();
      }
      requestEarth();
    }

    function requestEarth() {
      if (!look.shaded || document.hidden) {
        clearTimeout(detailTimer);
        detailTimer = 0;
        return;
      }
      if (disposed || loadingEarth) return;
      if (earthTier === 0) void loadEarth(1);
      else if (earthTier === 1 && innerWidth >= 1050 && !detailTimer) {
        // Let the lightweight view paint before requesting the larger desktop maps.
        detailTimer = window.setTimeout(() => {
          detailTimer = 0;
          if (look.shaded && !document.hidden && innerWidth >= 1050) void loadEarth(2);
        }, 1000);
      }
    }
    const daylightCamera = camera.clone();
    const shadedCore = new Mesh(new SphereGeometry(R, 96, 96), shadedMat);
    globe.add(shadedCore);
    // Dark landing and results share the same shell and materials.
    const styles = getComputedStyle(html);
    const read = (name: string) => styles.getPropertyValue(name).trim();
    const color = (name: string) => new Color().setStyle(read(name));
    const darkShell = new Group();
    darkShell.scale.setScalar(R);
    const dotUniforms = {
      uSize: { value: 1 }, uPR: { value: 1 }, uTime: { value: 0 },
      uOcean: { value: color("--landing-ocean") }, uLand: { value: color("--landing-land") },
      uIndia: { value: color("--landing-india") }, uWarm: { value: color("--landing-warm") },
      uOceanOpacity: { value: .62 }, uLandOpacity: { value: 1 },
      uContinentBrightness: { value: 2 },
      uImpactColor: { value: color("--landing-impact") }, uImpactBoost: { value: .45 },
      uImp: { value: Array.from({ length: 8 }, () => new Vector4(0, 0, 1, -99)) },
    };
    const dots = new Points(sparkleGeometry(), new ShaderMaterial({
      uniforms: dotUniforms, vertexShader: SPARKLE_VS, fragmentShader: SPARKLE_FS,
      transparent: true, depthWrite: false, blending: AdditiveBlending,
    }));
    const network = new LineSegments(networkGeometry(), new LineBasicMaterial({
      color: color("--landing-mesh"), opacity: .13, transparent: true, depthWrite: false, blending: AdditiveBlending,
    }));
    const orbits = new Group();
    const orbitMaterial = new LineBasicMaterial({
      color: color("--landing-orbit"), opacity: .16, transparent: true, depthWrite: false, blending: AdditiveBlending,
    });
    for (const [radius, tilt, slant] of [[1.34, 1.25, .2], [1.55, 1.42, -.35]]) {
      const points = Array.from({ length: 240 }, (_, i) => {
        const angle = i / 240 * Math.PI * 2;
        return new Vector3(Math.cos(angle) * radius, 0, Math.sin(angle) * radius);
      });
      const orbit = new LineLoop(new BufferGeometry().setFromPoints(points), orbitMaterial);
      orbit.rotation.set(tilt, 0, slant);
      orbits.add(orbit);
    }
    darkShell.add(dots, network, orbits);
    globe.add(darkShell);

    // The opaque core hides back-side dots.
    const core = new Mesh(new SphereGeometry(R * 0.985, 64, 64), new MeshBasicMaterial({ color: color("--landing-core") }));
    globe.add(core);
    const rimMat = new ShaderMaterial({
      transparent: true, side: BackSide, depthWrite: false, blending: AdditiveBlending,
      uniforms: {
        uCool: { value: color("--globe-rim") }, uWarm: { value: color("--landing-halo-warm") },
        uGain: { value: .55 }, uOpacity: { value: 1 }, uAdditive: { value: 1 },
      },
      vertexShader: SURFACE_VS, fragmentShader: HALO_FS,
    });
    // the shaded style's glow, worn by the same rim sphere: the rim colour blended normally, its alpha by the distance from the globe's centre on
    // screen in globe radii (uCenter, uRadius in buffer pixels, set in resize()), uGain from 0.96 radii, uMid a third of the way out, 0 at uReach
    // (the reference's 2D gradient); the sphere is scaled up so its back faces reach that far, and drawn first, under the dots.
    const glowMat = new ShaderMaterial({
      transparent: true, side: BackSide, depthWrite: false,
      uniforms: { uColor: { value: new Color() }, uGain: { value: 0 }, uMid: { value: 0 }, uReach: { value: 1 }, uCenter: { value: new Vector2() }, uRadius: { value: 1 } },
      vertexShader: "void main(){ gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
      fragmentShader: `uniform vec3 uColor; uniform float uGain; uniform float uMid; uniform float uReach; uniform vec2 uCenter; uniform float uRadius;
void main(){
  float u = clamp((distance(gl_FragCoord.xy, uCenter) / uRadius - 0.96) / (uReach - 0.96), 0.0, 1.0);
  gl_FragColor = vec4(uColor, u < 0.35 ? mix(uGain, uMid, u / 0.35) : mix(uMid, 0.0, (u - 0.35) / 0.65));
}`,
    });
    const rim = new Mesh<SphereGeometry, ShaderMaterial>(new SphereGeometry(R * 1.16, 64, 64), rimMat);
    scene.add(rim);

    // face India
    const india = vec(20, 79);
    globe.rotation.order = "XYZ";
    globe.rotation.y = -Math.atan2(india.x, india.z);
    globe.rotation.x = -14 * Math.PI / 180;   // India sits high on the visible face, just below the input

    const arcs: Arc[] = [], ripples: Ripple[] = [];
    // e2e/switch.mjs reads the globe through window.__ssTest, which only that test defines (before the page loads); nothing here otherwise
    const probe = (window as unknown as { __ssTest?: Record<string, unknown> }).__ssTest;
    const events: [string, number, number][] | null = probe ? [] : null;   // [what, arc id, time]: born, land, ripple, hit
    let nextId = 0, nextImpact = 0;

    function spawn() {
      const kind = Math.random() < 0.5 ? "wci" : "ddos";
      const src = pick(kind === "wci" ? WCI : CF_SRC);
      let tgt = pick(CF_TGT), guard = 0; while (tgt === src && guard++ < 8) tgt = pick(CF_TGT);
      if (tgt === src) return;
      const a = spot(src), b = spot(tgt);
      const ang = a.angleTo(b); if (ang < 0.25) return;
      const pts = new Float32Array(N * 3), h = R * (0.08 + 0.32 * ang / Math.PI);
      for (let i = 0; i < N; i++) {
        const t = i / (N - 1), s = Math.sin(ang);
        const p = a.clone().multiplyScalar(Math.sin((1 - t) * ang) / s).add(b.clone().multiplyScalar(Math.sin(t * ang) / s));
        p.multiplyScalar(R + h * Math.sin(Math.PI * t)); pts.set([p.x, p.y, p.z], i * 3);
      }
      const lg = new BufferGeometry(); lg.setAttribute("position", new BufferAttribute(pts.slice(), 3)); lg.setDrawRange(0, 0);
      const line = new Line(lg, new LineBasicMaterial({ color: pal.arc[kind], transparent: true, opacity: pal.arcOpacity, blending: pal.blending, depthWrite: false }));
      const tip = new Vector3().fromArray(pts);
      const trail = new Mesh(new PlaneGeometry(1, 1, 14, 1), new ShaderMaterial({
        vertexShader: tracerVertex, fragmentShader: tracerFragment, side: DoubleSide,
        transparent: true, depthWrite: false, blending: pal.blending, uniforms: {
          tint: { value: pal.arc[kind].clone() }, tip: { value: tip },
          middle: { value: tip.clone() }, back: { value: tip.clone() },
        },
      }));
      trail.frustumCulled = false; // Its vertices are positioned along the route in the shader.
      globe.add(line, trail);
      const id = ++nextId;
      arcs.push({ id, line, tip, trail, pts, tipIndex: 0, b, kind, t: 0, dur: 1.4 + ang * 0.6, hit: false, ev: [src, tgt] });
      events?.push(["born", id, performance.now()]);
    }

    const north = new Vector3(0, 1, 0);
    function ripple(at: Vector3, kind: RouteKind, source: Code, destination: Code) {
      dotUniforms.uImp.value[nextImpact++ % 8].set(at.x, at.y, at.z, dotUniforms.uTime.value);
      const cap = new SphereGeometry(R * 1.005, 48, 12, 0, Math.PI*2, 0, impactRadius);
      const material = new ShaderMaterial({
        vertexShader: impactVertex, fragmentShader: impactFragment,
        uniforms: { age: { value: 0 }, tint: { value: pal.arc[kind].clone() } },
        transparent: true, depthWrite: false, blending: pal.blending,
      });
      const m = new Mesh(cap, material);
      m.quaternion.setFromUnitVectors(north, at);
      globe.add(m);
      const label = document.createElement("span");
      label.className = `impact-label ${kind}`;
      const category = kind === "ddos" ? "DDoS" : "Cybercrime";
      label.textContent = `${category} · ${NAME[source]} → ${NAME[destination]}`;
      label.style.visibility = "hidden";
      canvas.after(label);
      ripples.push({ m, t: 0, kind, location: at, label, width: label.offsetWidth });
    }

    let raf = 0, last = performance.now(), running = !document.hidden, dragging = false, vel = 0;
    let sw: { from: Look; to: Look | null; pts: Pt[] | null; side: Side; newInside: boolean } | null = null;   // a theme switch is running
    let driven = false;   // the switch draws the frames (clipGlobe); the globe's own loop waits

    // A look onto the scene: every colour, blending mode and texture, arcs and ripples in flight included. Cheap (no parsing, no shader
    // change), so the theme switch can put on its two looks in turn every frame.
    function use(l: Look) {
      const p = pal = l;
      const gu = glowMat.uniforms;
      gu.uColor.value.copy(p.rim); gu.uGain.value = p.rimGain; gu.uMid.value = p.rimMid; gu.uReach.value = p.rimReach;
      core.visible = darkShell.visible = rim.visible = !p.shaded;
      shadedCore.visible = p.shaded;
      rim.material = p.shaded ? glowMat : rimMat; rim.scale.setScalar(p.shaded ? 1.32 / 1.16 : 1); rim.renderOrder = p.shaded ? -1 : 0;
      for (const a of arcs) {
        a.line.material.color.copy(p.arc[a.kind]);
        a.line.material.opacity = p.arcOpacity * Math.max(0, 1 - Math.max(0, a.t - 1)/.7);
        blend(a.line.material, p.blending);
        blend(a.trail.material, p.blending);
        a.trail.material.uniforms.tint.value.copy(p.arc[a.kind]);
      }
      for (const r of ripples) { r.m.material.uniforms.tint.value.copy(p.arc[r.kind]); blend(r.m.material, p.blending); }
    }
    // a theme change outside the switch: the new tokens become the look
    function retheme() {
      look = readPalette(); use(look);
      requestEarth();
    }

    // The switch's stencil: the page's clip polygon as a triangle fan whose triangles each invert the stencil's lowest bit, so a pixel ends at 1
    // inside the polygon and 0 outside (even-odd, any polygon); then the scene is drawn twice, its materials testing for 0 and then for 1. With
    // antialias the stencil is per sample, so the two sides meet on a smooth edge, as the page's clip-path does.
    const MAX_PTS = 512, fan = new Float32Array((MAX_PTS - 2) * 9), fanAt = new BufferAttribute(fan, 3), maskGeo = new BufferGeometry();
    maskGeo.setAttribute("position", fanAt);
    const maskMat = new ShaderMaterial({ vertexShader: "void main(){ gl_Position = vec4(position.xy, 0.0, 1.0); }", fragmentShader: "void main(){ gl_FragColor = vec4(0.0); }",
      side: DoubleSide, colorWrite: false, depthWrite: false, depthTest: false,
      stencilWrite: true, stencilFunc: AlwaysStencilFunc, stencilWriteMask: 1, stencilZPass: InvertStencilOp });
    const maskMesh = new Mesh(maskGeo, maskMat), maskScene = new Scene();
    maskMesh.frustumCulled = false; maskScene.add(maskMesh);
    let vw = innerWidth, vh = innerHeight;   // the canvas in CSS px (resize())
    function cut(pts: Pt[]) {
      const n = Math.min(pts.length, MAX_PTS), X = (i: number) => pts[i][0] / vw * 2 - 1, Y = (i: number) => 1 - pts[i][1] / vh * 2;
      let k = 0;
      for (let i = 1; i < n - 1; i++, k += 9) { fan[k] = X(0); fan[k + 1] = Y(0); fan[k + 3] = X(i); fan[k + 4] = Y(i); fan[k + 6] = X(i + 1); fan[k + 7] = Y(i + 1); }
      maskGeo.setDrawRange(0, k / 3); fanAt.needsUpdate = true;
    }
    let masked = false;
    function stencil(ref: 0 | 1 | null) {   // every material tests the stencil for `ref` and writes nothing to it; null: no stencil test
      if (ref === null && !masked) return;
      masked = ref !== null;
      const set = (m: Material) => {
        m.stencilWrite = masked; m.stencilWriteMask = masked ? 0 : 0xff; m.stencilFunc = masked ? EqualStencilFunc : AlwaysStencilFunc;
        m.stencilRef = ref ?? 0; m.stencilFuncMask = masked ? 1 : 0xff;
      };
      scene.traverse((o) => { const m = (o as Partial<Mesh>).material; if (m) (Array.isArray(m) ? m : [m]).forEach(set); });
      set(rimMat); set(glowMat);   // the rim wears one of the two: the other is not in the scene now
    }

    // One frame on the canvas: the current look; during a switch, the old look until the switch's first frame, then the two looks either side
    // of its clip polygon (comet: the new one inside; black hole: the old one inside).
    const layout = createLayoutCache();
    const lens = createCheckerLens(renderer, layout);
    let entry: HTMLElement | null = null;
    function drawCheckerLens(dispersion: number) {
      if (stage?.classList.contains("dim")) return;
      if (!entry?.isConnected) entry = document.querySelector(".col.home [role=tabpanel]:not([hidden]) .box.entry");
      if (entry?.querySelector(".inbox-glass")) lens.draw(entry, dispersion);
    }
    function draw() {
      const s = sw;
      if (!s || !s.pts || !s.to) {
        stencil(null);
        use(s ? s.from : look);
        renderer.render(scene, pal.shaded ? daylightCamera : camera);
        drawCheckerLens(pal.lensDispersion);
        return;
      }
      const inner = s.newInside ? s.to : s.from, outer = s.newInside ? s.from : s.to;
      if (s.side !== "across") {
        stencil(null);
        use(s.side === "in" ? inner : outer);
        renderer.render(scene, pal.shaded ? daylightCamera : camera);
        drawCheckerLens(pal.lensDispersion);
        return;
      }
      cut(s.pts);
      renderer.autoClear = false;
      renderer.clear();
      renderer.render(maskScene, camera);
      use(outer); stencil(0); renderer.render(scene, pal.shaded ? daylightCamera : camera);
      use(inner); stencil(1); renderer.render(scene, pal.shaded ? daylightCamera : camera);
      renderer.autoClear = true;
      // Sample the combined light and dark globe after both stencil passes.
      drawCheckerLens(look.lensDispersion);
    }

    // moves everything on to `now`: the spin, the arcs (1.5 x during a switch), the ripples and the outline's pulse; nothing if no time has
    // passed (the switch's first frame can come in the same moment as the globe's last one)
    const nextPoint = new Vector3(), projected = new Vector3();
    function sampleRoute(points: Float32Array, sample: number, target: Vector3) {
      const lo = Math.floor(sample), hi = Math.min(lo + 1, N - 1);
      return target.fromArray(points, 3*lo).lerp(nextPoint.fromArray(points, 3*hi), sample-lo);
    }

    function positionLabels() {
      if (!ripples.length) return;
      const active = look.shaded ? daylightCamera : camera;
      active.updateMatrixWorld();
      globe.updateMatrixWorld();
      const occupied: { left: number; right: number; top: number; bottom: number }[] = [];
      const apkResult = document.querySelector(".apk-result");
      const content = apkResult ? Array.from(apkResult.children) : document.querySelectorAll(".col");
      layout.sync();
      for (const section of content) {
        const rect = layout.read(section, () => section.getBoundingClientRect());
        if (rect.bottom > 0 && rect.top < vh) occupied.push(rect);
      }
      for (const r of ripples) {
        const label = r.label;
        label.style.visibility = "hidden";
        projected.copy(r.location).multiplyScalar(R).applyMatrix4(globe.matrixWorld);
        if (sw || projected.dot(active.position) <= R*R) continue;
        projected.project(active);
        const x = (projected.x + 1)*vw/2, y = (1 - projected.y)*vh/2;
        if (x < 0 || x > vw || y < 18 || y > vh-18) continue;
        // Try either side of the landing so nearby arrivals and the checker stay legible.
        for (const right of [true, false]) {
          const left = right ? x : x-r.width;
          const box = {left, right: left+r.width, top: y-13, bottom: y+13};
          if (left < 5 || box.right > vw-5 || occupied.some(b =>
            box.left < b.right+3 && box.right > b.left-3 && box.top < b.bottom+2 && box.bottom > b.top-2)) continue;
          label.dataset.side = right ? "right" : "left";
          label.style.transform = `translate(${left}px,${box.top}px)`;
          label.style.opacity = String(Math.min(1,r.t*12,(2.8-r.t)*3));
          label.style.visibility = "visible";
          occupied.push(box);
          break;
        }
      }
    }
    function advance(now: number) {
      if (now <= last) return;
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      if (!dragging) { globe.rotation.y += dt * 0.035 + vel; vel *= 0.94; }
      const pace = sw ? 1.5 : 1;
      dotUniforms.uTime.value += dt;
      if (earthTier > 0) earthUniforms.photo.value = Math.min(1, earthUniforms.photo.value + dt * 4);
      orbits.rotation.y = dotUniforms.uTime.value * .05;
      for (let i = arcs.length - 1; i >= 0; i--) {
        const a = arcs[i]; a.t += dt * pace / a.dur;
        const sample = Math.min(a.t, 1) * (N - 1);
        const i1 = Math.min(Math.floor(sample) + 1, N - 1);
        sampleRoute(a.pts, sample, a.tip);
        const back = Math.max(0, sample - (N-1)*.16);
        sampleRoute(a.pts, back, a.trail.material.uniforms.back.value);
        sampleRoute(a.pts, (sample+back)/2, a.trail.material.uniforms.middle.value);
        // The fine origin line ends at the comet tip between samples.
        const linePoints = a.line.geometry.getAttribute("position");
        const prev = 3 * a.tipIndex;
        linePoints.setXYZ(a.tipIndex, a.pts[prev], a.pts[prev + 1], a.pts[prev + 2]);
        linePoints.setXYZ(i1, a.tip.x, a.tip.y, a.tip.z);
        linePoints.needsUpdate = true;
        a.line.geometry.setDrawRange(0, i1 + 1);
        a.tipIndex = i1;
        a.trail.visible = a.t < 1;
        if (a.t >= 1 && !a.hit) {
          a.hit = true; ripple(a.b, a.kind, a.ev[0], a.ev[1]);
          events?.push(["land", a.id, now], ["ripple", a.id, now], ["hit", a.id, now]);
        }
        if (a.t >= 1.7) { globe.remove(a.line, a.trail); dispose(a.line); dispose(a.trail); arcs.splice(i, 1); }
      }
      for (let i = ripples.length - 1; i >= 0; i--) {
        const r = ripples[i];
        r.t += dt;
        r.m.visible = r.t < 1.4;
        r.m.material.uniforms.age.value = r.t;
        if (r.t >= 2.8) { r.label.remove(); globe.remove(r.m); dispose(r.m); ripples.splice(i, 1); }
      }
      positionLabels();
    }
    function frame(now: number) {
      raf = 0;
      if (!running || driven) return;
      advance(now); draw();
      raf = requestAnimationFrame(frame);
    }
    // start the loop unless it is running, the tab is hidden or the switch draws the frames; keep: count the time since the last frame
    function animate(keep = false) {
      if (!raf && running && !driven) { if (!keep) last = performance.now(); raf = requestAnimationFrame(frame); }
    }
    function redraw() {    // reduced motion: one frame, on demand
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; draw(); });
    }
    const wake = reduced ? redraw : animate;
    repaint.current = () => { if (!sw) { retheme(); resize(); redraw(); } };   // during a switch the switch reads the new look (retheme below)
    link = {
      circle: () => {   // the centre projected through the camera; the radius from the angle the sphere fills (the glow's uRadius, in CSS px)
        const active = look.shaded ? daylightCamera : camera;
        active.updateMatrixWorld();
        const c = new Vector3().project(active), d = active.position.length(), f = (innerHeight / 2) / Math.tan(camera.fov * Math.PI / 360);
        return { cx: (c.x + 1) / 2 * innerWidth, cy: (1 - c.y) / 2 * innerHeight, r: active.zoom * f * R / Math.sqrt(d * d - R * R) };
      },
      begin: (newInside) => { sw = { from: look, to: null, pts: null, side: "out", newInside }; },
      retheme: () => {
        if (sw && !sw.to) {
          sw.to = look = readPalette();
          requestEarth();
        }
      },
      clip: (now, pts, side) => {
        if (!sw) return;
        if (!driven) { driven = true; cancelAnimationFrame(raf); raf = 0; ratio = SWITCH_RATIO; resize(); }
        sw.pts = pts; sw.side = side; advance(now); draw();
      },
      end: () => {
        if (!sw) return;
        sw = null;
        look = readPalette(); stencil(null); use(look);   // the tokens of the theme the page ended in
        requestEarth();
        if (ratio !== 1.75) { ratio = 1.75; resize(); }   // full resolution again (drawn at once while still driven: setSize clears the canvas)
        if (driven) { driven = false; animate(true); }   // the canvas keeps the switch's last frame (all in the new theme) until then
      },
    };
    if (probe) probe.globe = {
      circle: () => link?.circle(),
      spin: () => [last, globe.rotation.y],
      paint: () => { if (!sw) { retheme(); draw(); } },   // the theme's tokens again, and one frame now, without moving on
      state: () => {   // the spin, and each arc's progress and head on screen (CSS px)
        const at = (a: Arc) => { const v = a.tip.clone().applyMatrix4(globe.matrixWorld).project(pal.shaded ? daylightCamera : camera); return [(v.x + 1) / 2 * vw, (1 - v.y) / 2 * vh]; };
        return { time: last, rotX: globe.rotation.x, rotY: globe.rotation.y, switching: !!sw, driven, ripples: ripples.length, events,
          arcs: arcs.map((a) => ({ id: a.id, t: a.t, dur: a.dur, head: at(a) })) };
      },
    };

    // During a switch the globe is drawn at SWITCH_RATIO (2026-10-21): at deviceScaleFactor 2 the compositor's cost of every full-screen
    // layer decides the frame time, and in 2.4 s of motion the coarser globe does not show. Full resolution again at the end.
    let ratio = 1.75;
    function resize() {
      const w = innerWidth, h = innerHeight;
      vw = w; vh = h;
      renderer.setPixelRatio(Math.min(devicePixelRatio || 1, ratio));
      renderer.setSize(w, h, false);
      positionCameras();
      requestEarth();
    }
    function positionCameras() {
      const w = vw, h = vh;
      const { x, y, size } = placementRef.current;
      const dx = x*w/100, dy = y*h/100, zoom = size/100;
      camera.aspect = w / h;
      const resultLayout = w >= 960 && stage?.classList.contains("dim");
      const offsetX = resultLayout ? w / 2 - Math.min(310, w * .23) : 0;
      if (resultLayout) camera.setViewOffset(w, h, -offsetX, 0, w, h);
      else camera.clearViewOffset();
      const z = w < 640 ? 440 : 300, lift = resultLayout ? 0 : w < 640 ? 95 : 62;   // look above the globe: it rises from the bottom of the screen
      camera.zoom = zoom;
      const fpx = h / (2 * Math.tan(21 * Math.PI / 180));
      if (dx || dy || zoom !== 1) camera.setViewOffset(w,h,-offsetX-dx,(zoom-1)*fpx*lift/z-dy,w,h);
      camera.position.set(0, lift, z);
      camera.lookAt(0, lift, 0);
      camera.updateProjectionMatrix();
      // the shaded style: the globe's silhouette on screen (centre and radius, in buffer pixels: gl_FragCoord counts from the bottom left), and
      // three's point scale (half the buffer height)
      const buf = renderer.getDrawingBufferSize(new Vector2()), f = (h / 2) / Math.tan(21 * Math.PI / 180), d2 = z * z + lift * lift;
      dotUniforms.uPR.value = renderer.getPixelRatio();
      dotUniforms.uSize.value = 1.9 * f * z * zoom / (3 * Math.sqrt(d2 - R * R));
      dots.geometry.setDrawRange(0, w < 640 ? PHONE_POINTS : DESKTOP_POINTS);
      glowMat.uniforms.uCenter.value.set((.5 + offsetX / w) * buf.x, (h / 2 - f * lift / z) * buf.y / h);
      glowMat.uniforms.uRadius.value = f * R / Math.sqrt(d2 - R * R) * buf.y / h;
      if (w >= 1050 || stage?.classList.contains("dim")) {
        daylightCamera.copy(camera);
      } else {
        const baseRadius = Math.min(.89*w, .60*h);
        const radius = baseRadius * zoom;
        const cx = .56*w + dx, cy = .64*h + dy;
        daylightCamera.zoom = 1;
        daylightCamera.aspect = w/h;
        daylightCamera.position.set(0,0,R*Math.sqrt(1+(f/radius)**2));
        daylightCamera.setViewOffset(w,h,w/2-cx,h/2-cy,w,h);
        daylightCamera.updateProjectionMatrix();
      }
      if (reduced) redraw();
      else if (driven) draw();   // setSize cleared the canvas and the switch (which a resize ends) may not draw again
    }
    function onVisibility() {   // pause while the tab is hidden
      running = !document.hidden;
      requestEarth();
      if (running) wake();
      else { cancelAnimationFrame(raf); raf = 0; }
    }

    let px = 0, py = 0;
    function onDown(e: PointerEvent) { dragging = true; px = e.clientX; py = e.clientY; if (e.target === canvas) canvas.setPointerCapture(e.pointerId); }
    // during a theme switch the view transition lies over the page and every pointer event goes to <html>: a press there turns the globe
    function onRootDown(e: PointerEvent) { if (sw && e.target === html) onDown(e); }
    function onMove(e: PointerEvent) {
      if (!dragging) return;
      const dx = e.clientX - px, dy = e.clientY - py; px = e.clientX; py = e.clientY;
      globe.rotation.y += dx * 0.005; vel = dx * 0.0004;
      globe.rotation.x = Math.max(-0.9, Math.min(0.9, globe.rotation.x + dy * 0.004));
      if (reduced) redraw();
    }
    function onUp() { dragging = false; }

    // Every shader up front, both styles' and the stencil's: the theme switch draws the other theme's style from its first frames, and three
    // compiles a shader on its first draw (compile() only sees what is visible, so everything is shown for it, the rim in both materials)
    function warm() {
      const all = [core, shadedCore, darkShell, rim], was = all.map((o) => o.visible), wore = rim.material;
      all.forEach((o) => (o.visible = true));
      for (const m of [rimMat, glowMat]) { rim.material = m; renderer.compile(scene, camera); }
      renderer.compile(maskScene, camera);
      all.forEach((o, i) => (o.visible = was[i])); rim.material = wore;
    }

    updateCameras.current = positionCameras;
    use(look);
    resize();
    warm();
    addEventListener("resize", resize);
    if (reduced) {
      addEventListener("scroll", redraw, { passive: true });
      addEventListener("inboxglasschange", redraw);
    }
    document.addEventListener("visibilitychange", onVisibility);
    canvas.addEventListener("pointerdown", onDown);
    html.addEventListener("pointerdown", onRootDown);
    addEventListener("pointermove", onMove);   // on the window: a drag that began on <html> (see onRootDown) moves over <html> too
    addEventListener("pointerup", onUp);
    addEventListener("pointercancel", onUp);
    let spawner = 0;
    if (!reduced) {   // reduced motion: no rotation, no arcs, no pulse
      spawn();
      spawner = window.setInterval(() => { if (running && !sw && arcs.length < 30) spawn(); }, 300);   // none during a theme switch
    }
    wake();

    return () => {
      disposed = true;
      clearTimeout(detailTimer);
      earthUniforms.surfaceMap.value?.dispose();
      earthUniforms.layersMap.value?.dispose();
      updateCameras.current = null;
      repaint.current = null;
      link = null;
      if (probe) delete probe.globe;
      clearInterval(spawner);
      cancelAnimationFrame(raf);
      removeEventListener("resize", resize);
      removeEventListener("scroll", redraw);
      removeEventListener("inboxglasschange", redraw);
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("pointerdown", onDown);
      html.removeEventListener("pointerdown", onRootDown);
      removeEventListener("pointermove", onMove);
      removeEventListener("pointerup", onUp);
      removeEventListener("pointercancel", onUp);
      scene.traverse((o) => { if (o instanceof Mesh || o instanceof Points || o instanceof Line) dispose(o); });   // arcs and ripples in flight too
      rimMat.dispose(); glowMat.dispose();   // the rim sphere wears one of the two; the other is not in the scene
      lens.dispose();
      layout.dispose();
      maskGeo.dispose(); maskMat.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      for (const r of ripples) r.label.remove();
      canvas.remove();
    };
  }, [reduced]);

  // the attribute on <html> has already changed (lib/theme.ts sets it before the state), so the tokens read here are the new theme's
  useEffect(() => { repaint.current?.(); }, [theme, dim]);

  return (
    <>
      <div ref={stageRef} className={dim ? "stage dim" : "stage"} aria-hidden="true" />
      <div className="vignette" aria-hidden="true" />
    </>
  );
}
