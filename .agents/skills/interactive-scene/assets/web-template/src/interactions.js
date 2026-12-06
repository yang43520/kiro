// 指针交互：悬停提示、点击触发。每种交互都有一个 interact(entry) 的"标准动作"，
// 鼠标点击和自动验收（window.__scene.interact）走同一套代码。
import * as THREE from 'three';
import { restValue } from './registry.js';

const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);

export class Interactions {
  constructor({ camera, dom, registry, physics, config }) {
    this.camera = camera;
    this.dom = dom;
    this.registry = registry;
    this.physics = physics;
    this.config = config;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2(2, 2);
    this.tweens = [];
    this.held = null;
    this.tip = document.getElementById('tip');
    this.info = document.getElementById('info');

    this.pickTargets = [];
    registry.root.traverse((n) => {
      if (n.isMesh && !registry.isColliderNode(n)) this.pickTargets.push(n);
    });

    dom.addEventListener('pointermove', (e) => this.onMove(e));
    dom.addEventListener('pointerdown', (e) => (this.downAt = [e.clientX, e.clientY]));
    dom.addEventListener('pointerup', (e) => this.onUp(e));
  }

  hit(e) {
    const r = this.dom.getBoundingClientRect();
    this.pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects(this.pickTargets, false).filter((h) => h.object.visible);
    for (const h of hits) {
      const entry = this.registry.ownerOf(h.object);
      if (entry && entry !== this.held) return { entry, point: h.point };
    }
    return null;
  }

  onMove(e) {
    const h = this.hit(e);
    this.dom.style.cursor = h ? 'pointer' : 'default';
    if (h) {
      this.tip.textContent = h.entry.label;
      this.tip.style.left = `${e.clientX + 14}px`;
      this.tip.style.top = `${e.clientY + 14}px`;
      this.tip.style.display = 'block';
    } else {
      this.tip.style.display = 'none';
    }
    if (this.held) this.moveHeldToPointer();
  }

  onUp(e) {
    if (!this.downAt) return;
    const moved = Math.hypot(e.clientX - this.downAt[0], e.clientY - this.downAt[1]);
    this.downAt = null;
    if (moved > 5) return; // 是在转镜头，不是点击
    if (this.held) {
      this.release(this.held);
      return;
    }
    const h = this.hit(e);
    if (h) this.interact(h.entry);
  }

  showInfo(entry) {
    this.info.querySelector('h3').textContent = entry.label;
    this.info.querySelector('p').textContent = entry.description;
    this.info.style.display = 'block';
  }

  // 标准动作，返回动作结束后的 Promise
  interact(entry) {
    this.showInfo(entry);
    const { ix } = entry;
    switch (entry.type) {
      case 'inspect':
        return Promise.resolve();
      case 'hinge':
      case 'slide': {
        const [lo, hi] = ix.type === 'hinge' ? ix.range_deg : ix.range_m;
        const rest = restValue(ix);
        const far = Math.abs(hi - rest) >= Math.abs(lo - rest) ? hi : lo;
        const atRest = Math.abs(entry.value - rest) < Math.abs(far - rest) / 2;
        return this.tweenValue(entry, atRest ? far : rest, this.config.animSeconds);
      }
      case 'rotate': {
        const span = ix.range_deg ? ix.range_deg[1] - ix.range_deg[0] : 360;
        const step = span / (ix.steps || 8);
        let next = entry.value + step;
        if (ix.range_deg && next > ix.range_deg[1] + 1e-6) next = ix.range_deg[0];
        return this.tweenValue(entry, next, this.config.animSeconds / 2);
      }
      case 'toggle':
        entry.stateIndex = (entry.stateIndex + 1) % ix.states.length;
        this.registry.applyToggle(entry);
        return Promise.resolve();
      case 'button':
        return this.tweenValue(entry, ix.travel_m, 0.1)
          .then(() => this.tweenValue(entry, 0, 0.12))
          .then(() => {
            const target = this.registry.entries.get(ix.triggers);
            if (target) return this.interact(target);
          });
      case 'pickup':
        return this.pickup(entry);
      case 'push': {
        const dir = new THREE.Vector3();
        this.camera.getWorldDirection(dir);
        dir.y = 0;
        dir.normalize().multiplyScalar(ix.mass_kg * this.config.pushImpulse);
        this.physics?.impulse(entry.id, dir);
        return wait(1000);
      }
      default:
        return Promise.resolve();
    }
  }

  // 拿起：抬高一点，跟着指针在水平面上走，再点一下放下
  pickup(entry) {
    if (!this.physics) return Promise.resolve();
    this.held = entry;
    entry.held = true;
    this.physics.setHeld(entry.id, true);
    const p = new THREE.Vector3();
    entry.object.getWorldPosition(p);
    this.holdPlaneY = p.y + this.config.holdLift;
    this.physics.moveHeld(entry.id, new THREE.Vector3(p.x, this.holdPlaneY, p.z));
    return Promise.resolve();
  }

  moveHeldToPointer() {
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -this.holdPlaneY);
    const target = new THREE.Vector3();
    if (this.raycaster.ray.intersectPlane(plane, target)) this.physics.moveHeld(this.held.id, target);
  }

  release(entry) {
    entry.held = false;
    this.held = null;
    this.physics?.setHeld(entry.id, false);
    return wait(1500); // 等它落稳
  }

  tweenValue(entry, to, seconds) {
    return new Promise((resolve) => {
      this.tweens = this.tweens.filter((t) => t.entry !== entry);
      this.tweens.push({ entry, from: entry.value, to, t: 0, seconds: Math.max(seconds, 1e-3), resolve });
    });
  }

  update(dt) {
    this.registry.update(dt);
    for (const tw of this.tweens) {
      tw.t = Math.min(1, tw.t + dt / tw.seconds);
      this.registry.applyValue(tw.entry, tw.from + (tw.to - tw.from) * ease(tw.t));
      if (tw.t >= 1) tw.resolve();
    }
    this.tweens = this.tweens.filter((t) => t.t < 1);
  }
}

export const wait = (ms) => new Promise((r) => setTimeout(r, ms));
