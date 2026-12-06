// 从 GLB 的 userData.ix 建交互登记表，负责把每个物体摆到某个状态。
import * as THREE from 'three';

// 清单里的轴是 Blender 局部轴。glTF 导出（+Y 朝上）把 Blender 的 (x, y, z) 变成 (x, z, -y)。
const BLENDER_AXIS = {
  x: [1, 0, 0],
  y: [0, 0, -1],
  z: [0, 1, 0],
  '-x': [-1, 0, 0],
  '-y': [0, 0, 1],
  '-z': [0, -1, 0],
};

export function axisVector(name) {
  const v = BLENDER_AXIS[name];
  if (!v) throw new Error(`未知的轴 ${name}`);
  return new THREE.Vector3(...v);
}

function parseIx(raw) {
  if (!raw) return null;
  return typeof raw === 'string' ? JSON.parse(raw) : raw;
}

export class Registry {
  constructor(root) {
    this.root = root;
    this.entries = new Map(); // id -> entry
    this.colliders = new Map(); // id -> <id>_col 节点
    this.unowned = []; // 不属于任何清单物体的可见网格
    this.errors = [];

    root.traverse((node) => {
      if (node.name.endsWith('_col')) {
        node.visible = false;
        this.colliders.set(node.name.slice(0, -4), node);
        return;
      }
      let data;
      try {
        data = parseIx(node.userData?.ix);
      } catch (e) {
        this.errors.push(`${node.name}: userData.ix 不是合法 JSON`);
      }
      if (!data) return;
      const ix = data.interaction;
      const entry = {
        id: data.id,
        label: data.label,
        description: data.description || '',
        data,
        ix,
        type: ix.type,
        object: node,
        restPosition: node.position.clone(),
        restQuaternion: node.quaternion.clone(),
        value: restValue(ix),
        stateIndex: ix.type === 'toggle' ? Math.max(0, ix.states.indexOf(ix.initial)) : 0,
        held: false,
      };
      this.entries.set(entry.id, entry);
    });

    root.traverse((node) => {
      if (node.isMesh && node.visible && !this.isColliderNode(node) && !this.ownerOf(node)) {
        this.unowned.push(node.name);
      }
      if (node.isMesh) {
        node.castShadow = true;
        node.receiveShadow = true;
      }
    });

    this.prepareToggleTargets();
    for (const entry of this.entries.values()) {
      if (entry.type === 'toggle') this.applyToggle(entry, true);
    }
  }

  isColliderNode(node) {
    for (let n = node; n; n = n.parent) if (n.name.endsWith('_col')) return true;
    return false;
  }

  ownerOf(node) {
    for (let n = node; n; n = n.parent) {
      if (this.entries.has(n.name)) return this.entries.get(n.name);
    }
    return null;
  }

  // 开关要改的灯和材质：记下导出时的亮度作为倍数 1，材质单独复制一份，免得连带别的物体
  prepareToggleTargets() {
    this.targets = new Map();
    for (const entry of this.entries.values()) {
      if (entry.type !== 'toggle') continue;
      for (const eff of entry.ix.effects) {
        if (this.targets.has(eff.target)) continue;
        const node = this.root.getObjectByName(eff.target);
        if (!node) {
          this.errors.push(`${entry.id}: 开关目标 ${eff.target} 不在 GLB 里`);
          continue;
        }
        const lights = [];
        const materials = [];
        node.traverse((n) => {
          if (n.isLight) lights.push({ light: n, base: n.intensity });
          if (n.isMesh) {
            n.material = Array.isArray(n.material) ? n.material.map((m) => m.clone()) : n.material.clone();
            for (const m of [].concat(n.material)) {
              if ('emissiveIntensity' in m) materials.push({ material: m, base: m.emissiveIntensity });
            }
          }
        });
        this.targets.set(eff.target, { node, lights, materials, restQuaternion: node.quaternion.clone() });
      }
    }
    // 连续运动：spin（一直转，转/秒）和 oscillate（来回摆，振幅度数），按 ramp_s 秒加速和减速
    this.motions = new Map(); // 目标名 -> { node, rest, spin, osc }
    for (const entry of this.entries.values()) {
      if (entry.type !== 'toggle') continue;
      for (const eff of entry.ix.effects) {
        if (eff.property !== 'spin' && eff.property !== 'oscillate') continue;
        const t = this.targets.get(eff.target);
        if (!t) continue;
        const m = this.motions.get(eff.target) || { node: t.node, rest: t.restQuaternion, spin: null, osc: null };
        const common = { axis: axisVector(eff.axis), ramp: eff.ramp_s ?? 1, full: Math.max(...eff.values, 1e-6), current: 0, goal: 0 };
        if (eff.property === 'spin') m.spin = { ...common, angle: 0 };
        else m.osc = { ...common, period: eff.period_s, phase: 0 };
        this.motions.set(eff.target, m);
      }
    }
  }

  // immediate=true 时直接到位（加载时摆初始状态），否则按 ramp_s 慢慢加速或停下
  applyToggle(entry, immediate = false) {
    // 开关灯以后通知光照探针重烘（main.js 里设置）
    if (!immediate && entry.ix.effects.some((e) => e.property === 'light_intensity')) this.onLightToggle?.();
    for (const eff of entry.ix.effects) {
      const t = this.targets.get(eff.target);
      if (!t) continue;
      const v = eff.values[entry.stateIndex];
      if (eff.property === 'light_intensity') for (const l of t.lights) l.light.intensity = l.base * v;
      if (eff.property === 'emissive_intensity') for (const m of t.materials) m.material.emissiveIntensity = m.base * v;
      if (eff.property === 'visible') t.node.visible = Boolean(v);
      if (eff.property === 'spin' || eff.property === 'oscillate') {
        const motion = this.motions.get(eff.target);
        const part = motion && (eff.property === 'spin' ? motion.spin : motion.osc);
        if (!part) continue;
        part.goal = v;
        if (immediate) part.current = v;
      }
    }
  }

  // 每帧调用：推进转动和摆动
  update(dt) {
    const tmp = new THREE.Quaternion();
    for (const m of this.motions.values()) {
      const q = m.rest.clone();
      for (const part of [m.osc, m.spin]) {
        if (!part) continue;
        // 匀加速：ramp 秒从停到最高档，减速一样快
        const step = part.ramp > 0 ? (part.full / part.ramp) * dt : Infinity;
        const diff = part.goal - part.current;
        part.current += Math.sign(diff) * Math.min(Math.abs(diff), step);
      }
      if (m.osc) {
        // 振幅变小时相位照走，摆动会平滑地收回到中间
        m.osc.phase += (dt / m.osc.period) * Math.PI * 2;
        const deg = m.osc.current * Math.sin(m.osc.phase);
        q.multiply(tmp.setFromAxisAngle(m.osc.axis, THREE.MathUtils.degToRad(deg)));
      }
      if (m.spin) {
        m.spin.angle = (m.spin.angle + m.spin.current * 360 * dt) % 360;
        q.multiply(tmp.setFromAxisAngle(m.spin.axis, THREE.MathUtils.degToRad(m.spin.angle)));
      }
      m.node.quaternion.copy(q);
    }
  }

  motionState(target) {
    const m = this.motions.get(target);
    if (!m) return null;
    return {
      settled: [m.spin, m.osc].every((x) => !x || Math.abs(x.current - x.goal) < 1e-3),
      spinSpeed: m.spin ? Number(m.spin.current.toFixed(3)) : null,
      spinAngle: m.spin ? Number(m.spin.angle.toFixed(2)) : null,
      oscAmplitude: m.osc ? Number(m.osc.current.toFixed(2)) : null,
      oscAngle: m.osc ? Number((m.osc.current * Math.sin(m.osc.phase)).toFixed(2)) : null,
    };
  }

  // 把 hinge/slide/rotate/button 摆到某个值（度或米）
  applyValue(entry, value) {
    const { ix, object } = entry;
    entry.value = value;
    const rest = restValue(ix);
    const axis = axisVector(ix.axis);
    if (entry.type === 'hinge' || entry.type === 'rotate') {
      const q = new THREE.Quaternion().setFromAxisAngle(axis, THREE.MathUtils.degToRad(value - rest));
      object.quaternion.copy(entry.restQuaternion).multiply(q);
    } else if (entry.type === 'slide' || entry.type === 'button') {
      const offset = axis.applyQuaternion(entry.restQuaternion).multiplyScalar(value - rest);
      object.position.copy(entry.restPosition).add(offset);
    }
  }

  snapshot(entry) {
    const p = new THREE.Vector3();
    entry.object.getWorldPosition(p);
    return {
      id: entry.id,
      type: entry.type,
      value: entry.value,
      state: entry.type === 'toggle' ? entry.ix.states[entry.stateIndex] : undefined,
      held: entry.held,
      worldPosition: p.toArray().map((n) => Number(n.toFixed(4))),
      motions:
        entry.type === 'toggle'
          ? Object.fromEntries(
              entry.ix.effects
                .filter((e) => e.property === 'spin' || e.property === 'oscillate')
                .map((e) => [e.target, this.motionState(e.target)]),
            )
          : undefined,
    };
  }
}

export function restValue(ix) {
  if (ix.type === 'hinge') return ix.rest_deg ?? 0;
  if (ix.type === 'slide') return ix.rest_m ?? 0;
  if (ix.type === 'rotate') return ix.range_deg ? ix.range_deg[0] : 0;
  return 0;
}
