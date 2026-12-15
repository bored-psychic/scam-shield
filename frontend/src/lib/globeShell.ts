import { BufferAttribute, BufferGeometry, Vector3 } from "three";
import GLOBE from "../data/globe.json";
import NETWORK from "../data/net.json";

function globePoint(lat: number, lon: number, radius = 1) {
  const phi = (90 - lat) * Math.PI / 180, theta = (lon + 180) * Math.PI / 180;
  return new Vector3(-radius * Math.sin(phi) * Math.cos(theta), radius * Math.cos(phi), radius * Math.sin(phi) * Math.sin(theta));
}

const INDIA_COUNT = GLOBE.india.length / 2;
const HALF_SHELL = Math.ceil(GLOBE.n / 2);
export const PHONE_POINTS = INDIA_COUNT + HALF_SHELL;
export const DESKTOP_POINTS = INDIA_COUNT + GLOBE.n;

// Use the approved Fibonacci map and its India overlay. Putting India and the even spiral indices first
// lets the phone draw a uniformly distributed half-shell without rebuilding the geometry at 640 px.
function shellAttributes() {
  const positions = new Float32Array(DESKTOP_POINTS * 3);
  const kinds = new Float32Array(DESKTOP_POINTS), seeds = new Float32Array(DESKTOP_POINTS);
  const goldenAngle = Math.PI * (3 - Math.sqrt(5)), degrees = 180 / Math.PI;
  let seed = 1729;
  function random() {
    // Stable particle placement and twinkle across remounts, independent of the G2 arc sequence.
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  for (let i = 0; i < DESKTOP_POINTS; i++) {
    const offset = i - INDIA_COUNT;
    let point: Vector3, kind: number;
    if (offset < 0) {
      point = globePoint(GLOBE.india[2 * i], GLOBE.india[2 * i + 1], 1.006);
      kind = 2;
    } else {
      const k = offset < HALF_SHELL ? offset * 2 : (offset - HALF_SHELL) * 2 + 1;
      const lat = Math.asin(1 - 2 * (k + .5) / GLOBE.n) * degrees;
      const lon = (k * goldenAngle % (2 * Math.PI) - Math.PI) * degrees;
      point = globePoint(lat, lon, 1.003);
      kind = Math.min(1, Number(GLOBE.kinds[k]));
    }
    point.toArray(positions, i * 3);
    kinds[i] = kind;
    seeds[i] = random();
  }
  return { positions, kinds, seeds };
}

let shell: ReturnType<typeof shellAttributes> | undefined;
export function sparkleGeometry() {
  const { positions, kinds, seeds } = shell ??= shellAttributes();
  return new BufferGeometry()
    .setAttribute("position", new BufferAttribute(positions, 3))
    .setAttribute("aKind", new BufferAttribute(kinds, 1))
    .setAttribute("aRand", new BufferAttribute(seeds, 1));
}

export function networkGeometry() {
  const positions = new Float32Array(NETWORK.edges.length * 6);
  let i = 0;
  for (const [a, b] of NETWORK.edges) {
    for (const index of [a, b]) {
      const [x, y, z] = NETWORK.verts[index];
      positions[i++] = x * 1.012;
      positions[i++] = y * 1.012;
      positions[i++] = z * 1.012;
    }
  }
  return new BufferGeometry().setAttribute("position", new BufferAttribute(positions, 3));
}

export const SPARKLE_VS = `
attribute float aKind, aRand;
uniform float uSize, uPR, uTime, uOceanOpacity, uLandOpacity;
uniform vec4 uImp[8];
varying float vAlpha, vKind, vWarm, vImpact;

float impact(vec3 point, vec4 hit) {
  float age = uTime - hit.w;
  if (age <= 0. || age >= 1.8) return 0.;
  float alignment = dot(point, hit.xyz);
  if (alignment < .8) return 0.; // Outside the wave; its Gaussian has already faded.
  float angle = acos(clamp(alignment, -1., 1.));
  float fade = 1. - age / 1.8, radius = .02 + age * .15;
  float outer = (angle - radius) * 30., inner = (angle - radius * .55) * 42.;
  float core = exp(-angle * angle * 1400.) * max(0., 1. - age * 1.6);
  return (exp(-outer * outer) * 1.4 + exp(-inner * inner) * .8) * fade + core * 2.;
}

void main() {
  vec3 direction = position / (aKind > 1.5 ? 1.006 : 1.003);
  vec4 mv = modelViewMatrix * vec4(position, 1.);
  gl_Position = projectionMatrix * mv;
  vec3 n = normalMatrix * direction;
  float face = mix(.15, 1., smoothstep(-.1, .45, n.z));
  float twinkle = .55 + .45 * sin(uTime * (1.2 + aRand * 2.6) + aRand * 40.);
  float size = aKind > 1.5 ? 2.3 : aKind > .5 ? 2. : 1.25;
  float wave = 0.;
  for (int i = 0; i < 8; i++) wave = max(wave, impact(direction, uImp[i]));
  gl_PointSize = uSize * uPR * size * (1. + wave * 2.2) / max(-mv.z, .15);
  vWarm = (1. - smoothstep(-.75, .15, n.x + n.y * .45)) * (aKind < .5 ? 1. : .55);
  float density = aKind > 1.5 ? 1. : aKind > .5 ? uLandOpacity : uOceanOpacity;
  vAlpha = face * density * (aKind > 1.5 ? 1. : twinkle) * (1. + wave * 3.5);
  vImpact = min(1., wave);
  vKind = aKind;
}`;

export const SPARKLE_FS = `
uniform vec3 uOcean, uLand, uIndia, uWarm, uImpactColor;
uniform float uImpactBoost, uContinentBrightness;
varying float vAlpha, vKind, vWarm, vImpact;
void main() {
  float d = length(gl_PointCoord - .5);
  if (d > .5 || vAlpha <= 0.) discard;
  float a = (1. - smoothstep(.1, .5, d)) * vAlpha;
  vec3 base = vKind > 1.5 ? uIndia : vKind > .5 ? uLand : uOcean;
  vec3 warmed = mix(base, uWarm, vWarm * .85 * step(vKind, 1.5));
  float impactColor = min(1., vImpact * 1.5);
  float brightness = vKind > .5 ? mix(uContinentBrightness, 1., impactColor) : 1.;
  vec3 tinted = mix(warmed, uImpactColor, impactColor);
  gl_FragColor = vec4(tinted * (1. + vImpact * uImpactBoost), min(1., a * brightness));
}`;

export const SURFACE_VS = `
varying vec3 vNormal, vView;
void main() {
  vNormal = normalMatrix * normal;
  vec4 mv = modelViewMatrix * vec4(position, 1.);
  vView = mv.xyz;
  gl_Position = projectionMatrix * mv;
}`;

export const HALO_FS = `
uniform vec3 uCool, uWarm;
uniform float uGain, uOpacity, uAdditive;
varying vec3 vNormal;
void main() {
  vec3 n = normalize(vNormal);
  float glow = pow(clamp(.62 - n.z, 0., 1.), 2.6) * uGain * uOpacity;
  vec3 color = mix(uCool, uWarm, 1. - smoothstep(-.7, .1, n.x + n.y * .4));
  gl_FragColor = vec4(color * mix(1., glow, uAdditive), glow);
}`;
