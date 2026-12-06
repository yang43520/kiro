// Rapier 物理：pickup/push 是动态刚体，其余带碰撞体的物体是跟着模型走的运动学刚体。
import * as THREE from 'three';
import RAPIER from '@dimforge/rapier3d-compat';

const DYNAMIC = new Set(['pickup', 'push']);
const _m = new THREE.Matrix4();
const _p = new THREE.Vector3();
const _q = new THREE.Quaternion();
const _s = new THREE.Vector3();

export class Physics {
  // gravity 是 three.js 坐标（Y 朝上），米每二次方秒：地球 [0, -9.81, 0]，月球 [0, -1.62, 0]，失重 [0, 0, 0]
  static async create(registry, gravity = [0, -9.81, 0]) {
    await RAPIER.init();
    return new Physics(registry, gravity);
  }

  constructor(registry, gravity = [0, -9.81, 0]) {
    this.registry = registry;
    this.world = new RAPIER.World({ x: gravity[0], y: gravity[1], z: gravity[2] });
    this.bodies = new Map(); // id -> { body, entry, dynamic }
    this.accumulator = 0;
    this.registry.root.updateMatrixWorld(true);

    for (const entry of registry.entries.values()) {
      const ctype = entry.data.collider?.type;
      if (!ctype || ctype === 'none') continue;
      const dynamic = DYNAMIC.has(entry.type);
      const desc = this.colliderDescs(entry, ctype);
      if (!desc.length) continue;

      entry.object.matrixWorld.decompose(_p, _q, _s);
      const bodyDesc = (dynamic ? RAPIER.RigidBodyDesc.dynamic() : RAPIER.RigidBodyDesc.kinematicPositionBased())
        .setTranslation(_p.x, _p.y, _p.z)
        .setRotation({ x: _q.x, y: _q.y, z: _q.z, w: _q.w });
      // 只开 CCD 拦不住薄板：实测 1/60 秒步长下，椅面从 42 厘米落到 2 厘米厚的地板会直接穿过去。
      // 软 CCD 预测加 1/120 秒步长两样一起用。
      if (dynamic) bodyDesc.setCcdEnabled(true).setSoftCcdPrediction(0.1);
      const body = this.world.createRigidBody(bodyDesc);
      const massEach = dynamic ? entry.ix.mass_kg / desc.length : 0;
      for (const d of desc) {
        if (dynamic) d.setMass(massEach);
        d.setFriction(0.6).setRestitution(0.05);
        this.world.createCollider(d, body);
      }
      this.bodies.set(entry.id, { body, entry, dynamic });
    }
  }

  // 碰撞体形状在物体自己的局部坐标里算
  colliderDescs(entry, ctype) {
    const obj = entry.object;
    const inv = new THREE.Matrix4().copy(obj.matrixWorld).invert();
    const points = (source) => {
      const out = [];
      source.traverse((n) => {
        if (!n.isMesh) return;
        const rel = new THREE.Matrix4().multiplyMatrices(inv, n.matrixWorld);
        const pos = n.geometry.attributes.position;
        for (let i = 0; i < pos.count; i++) {
          out.push(new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(rel));
        }
      });
      return out;
    };

    if (ctype === 'mesh') {
      if (DYNAMIC.has(entry.type)) return [];
      const descs = [];
      obj.traverse((n) => {
        if (!n.isMesh || this.registry.isColliderNode(n)) return;
        if (n !== obj && this.registry.entries.has(n.name)) return; // 子物体自己管
        const rel = new THREE.Matrix4().multiplyMatrices(inv, n.matrixWorld);
        const g = n.geometry.index ? n.geometry : n.geometry.clone();
        const pos = g.attributes.position;
        const verts = new Float32Array(pos.count * 3);
        const v = new THREE.Vector3();
        for (let i = 0; i < pos.count; i++) {
          v.fromBufferAttribute(pos, i).applyMatrix4(rel);
          verts.set([v.x, v.y, v.z], i * 3);
        }
        const index = g.index ? new Uint32Array(g.index.array) : Uint32Array.from({ length: pos.count }, (_, i) => i);
        descs.push(RAPIER.ColliderDesc.trimesh(verts, index));
      });
      return descs;
    }

    const col = this.registry.colliders.get(entry.id);
    if (!col) {
      this.registry.errors.push(`${entry.id}: 碰撞体类型是 ${ctype}，但 GLB 里没有 ${entry.id}_col`);
      return [];
    }
    const pts = points(col);
    if (!pts.length) return [];
    const box = new THREE.Box3().setFromPoints(pts);
    const center = box.getCenter(new THREE.Vector3());
    const half = box.getSize(new THREE.Vector3()).multiplyScalar(0.5);

    if (ctype === 'box') {
      return [RAPIER.ColliderDesc.cuboid(half.x, half.y, half.z).setTranslation(center.x, center.y, center.z)];
    }
    if (ctype === 'capsule' && half.y >= half.x && half.y >= half.z) {
      const radius = Math.max(half.x, half.z);
      return [RAPIER.ColliderDesc.capsule(Math.max(0.001, half.y - radius), radius).setTranslation(center.x, center.y, center.z)];
    }
    // convex，或者不沿 Y 的 capsule：用凸包
    const flat = new Float32Array(pts.length * 3);
    pts.forEach((p, i) => flat.set([p.x, p.y, p.z], i * 3));
    const hull = RAPIER.ColliderDesc.convexHull(flat);
    return hull ? [hull] : [RAPIER.ColliderDesc.cuboid(half.x, half.y, half.z).setTranslation(center.x, center.y, center.z)];
  }

  setHeld(id, held) {
    const b = this.bodies.get(id);
    if (!b || !b.dynamic) return;
    b.body.setBodyType(held ? RAPIER.RigidBodyType.KinematicPositionBased : RAPIER.RigidBodyType.Dynamic, true);
    if (!held) b.body.setLinvel({ x: 0, y: 0, z: 0 }, true);
  }

  moveHeld(id, position) {
    const b = this.bodies.get(id);
    if (b) b.body.setNextKinematicTranslation({ x: position.x, y: position.y, z: position.z });
  }

  impulse(id, vec) {
    const b = this.bodies.get(id);
    if (b && b.dynamic) b.body.applyImpulse({ x: vec.x, y: vec.y, z: vec.z }, true);
  }

  step(dt) {
    this.accumulator = Math.min(this.accumulator + dt, 0.1);
    const fixed = 1 / 120;
    this.world.timestep = fixed;
    while (this.accumulator >= fixed) {
      this.syncKinematic();
      this.world.step();
      this.accumulator -= fixed;
    }
    this.syncDynamic();
  }

  // 运动学刚体跟着模型（抽屉、门、旋钮动了，碰撞体也跟着动）
  syncKinematic() {
    this.registry.root.updateMatrixWorld(true);
    for (const { body, entry, dynamic } of this.bodies.values()) {
      if (dynamic) continue;
      entry.object.matrixWorld.decompose(_p, _q, _s);
      body.setNextKinematicTranslation({ x: _p.x, y: _p.y, z: _p.z });
      body.setNextKinematicRotation({ x: _q.x, y: _q.y, z: _q.z, w: _q.w });
    }
  }

  // 动态刚体把位置写回模型
  syncDynamic() {
    for (const { body, entry, dynamic } of this.bodies.values()) {
      if (!dynamic) continue;
      const t = body.translation();
      const r = body.rotation();
      _m.compose(_p.set(t.x, t.y, t.z), _q.set(r.x, r.y, r.z, r.w), _s.set(1, 1, 1));
      const parent = entry.object.parent;
      if (parent) _m.premultiply(new THREE.Matrix4().copy(parent.matrixWorld).invert());
      _m.decompose(entry.object.position, entry.object.quaternion, _s);
    }
  }
}
