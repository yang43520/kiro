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
      if (entry.type === 'toggle') this.applyToggle(entry);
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
        this.targets.set(eff.target, { node, lights, materials });
      }
    }
  }

  applyToggle(entry) {
    for (const eff of entry.ix.effects) {
      const t = this.targets.get(eff.target);
      if (!t) continue;
      const v = eff.values[entry.stateIndex];
      if (eff.property === 'light_intensity') for (const l of t.lights) l.light.intensity = l.base * v;
      if (eff.property === 'emissive_intensity') for (const m of t.materials) m.material.emissiveIntensity = m.base * v;
      if (eff.property === 'visible') t.node.visible = Boolean(v);
    }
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
    };
  }
}

export function restValue(ix) {
  if (ix.type === 'hinge') return ix.rest_deg ?? 0;
  if (ix.type === 'slide') return ix.rest_m ?? 0;
  if (ix.type === 'rotate') return ix.range_deg ? ix.range_deg[0] : 0;
  return 0;
}
