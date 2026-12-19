import { Canvas, useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'

/** Two particle streams — cyan from the left, violet from the right —
 * flow inward, pair off mid-field, and ignite green. The reconciliation
 * engine rendered as a living system. */

const COUNT = 1400

const VERT = /* glsl */ `
uniform float uTime;
attribute float aSeed;
attribute float aSide;   // -1 = internal (cyan, from left), +1 = provider (violet, from right)
attribute float aPhase;
varying vec3 vColor;
varying float vAlpha;

vec3 lerp3(vec3 a, vec3 b, float t) { return a + (b - a) * t; }

void main() {
  // stream travel: particles drift toward center along x
  float t = fract(aSeed + uTime * 0.22 * (0.6 + 0.4 * fract(aSeed * 7.0)));

  vec3 cyan = vec3(0.30, 0.79, 0.94);
  vec3 violet = vec3(0.62, 0.55, 0.95);
  vec3 green = vec3(0.24, 0.86, 0.59);

  // start x at outer edge of the particle's side; converge to 0
  float x = aSide * mix(1.4, 0.0, t);
  // pairing wobble: two close bands meet
  float y = sin(aSeed * 6.28 + uTime * 0.4) * 0.38
          + sin(aPhase + uTime) * 0.05;
  // squeeze pairs together near center
  y *= mix(1.0, 0.22, smoothstep(0.55, 0.95, t));

  vec3 pos = vec3(x * 2.4, y * 1.1, 0.0);

  // color: side color until convergence, then ignite green
  vec3 side = aSide < 0.0 ? cyan : violet;
  float conv = smoothstep(0.72, 0.95, t);
  vColor = lerp3(side, green, conv);

  // fade in at spawn, soft fade after passing center — kept subtle so the
  // headline always wins contrast
  vAlpha = smoothstep(0.0, 0.08, t) * (1.0 - smoothstep(0.97, 1.0, t) * 0.4);
  vAlpha *= 0.45;

  vec4 mv = modelViewMatrix * vec4(pos, 1.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = 2.0 + conv * 1.5 + fract(aSeed * 13.0) * 1.3;
}
`

const FRAG = /* glsl */ `
varying vec3 vColor;
varying float vAlpha;
void main() {
  vec2 uv = gl_PointCoord - 0.5;
  float d = length(uv);
  float a = smoothstep(0.5, 0.05, d) * vAlpha;
  if (a < 0.01) discard;
  gl_FragColor = vec4(vColor, a);
}
`

function Particles() {
  const ref = useRef<THREE.Points>(null)
  const mat = useRef<THREE.ShaderMaterial>(null)

  const { positions, seeds, sides, phases } = useMemo(() => {
    const positions = new Float32Array(COUNT * 3)
    const seeds = new Float32Array(COUNT)
    const sides = new Float32Array(COUNT)
    const phases = new Float32Array(COUNT)
    for (let i = 0; i < COUNT; i++) {
      seeds[i] = Math.random()
      sides[i] = i % 2 === 0 ? -1 : 1
      phases[i] = Math.random() * Math.PI * 2
    }
    return { positions, seeds, sides, phases }
  }, [])

  useFrame(({ clock, pointer }) => {
    if (mat.current) {
      mat.current.uniforms.uTime.value = clock.elapsedTime
    }
    if (ref.current) {
      ref.current.rotation.y = pointer.x * 0.04
      ref.current.rotation.x = -pointer.y * 0.03
    }
  })

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
        <bufferAttribute attach="attributes-aSeed" args={[seeds, 1]} />
        <bufferAttribute attach="attributes-aSide" args={[sides, 1]} />
        <bufferAttribute attach="attributes-aPhase" args={[phases, 1]} />
      </bufferGeometry>
      <shaderMaterial
        ref={mat}
        vertexShader={VERT}
        fragmentShader={FRAG}
        uniforms={{ uTime: { value: 0 } }}
        transparent
        depthWrite={false}
        blending={THREE.AdditiveBlending}
      />
    </points>
  )
}

export function ConvergenceField() {
  const reduced =
    typeof matchMedia !== 'undefined' &&
    matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced) return null
  return (
    <div className="absolute inset-0" aria-hidden>
      <Canvas
        camera={{ position: [0, 0, 3.2], fov: 50 }}
        dpr={[1, 1.75]}
        gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
      >
        <Particles />
      </Canvas>
    </div>
  )
}
