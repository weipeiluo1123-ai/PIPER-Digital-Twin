import * as THREE from 'three';
import { ColladaLoader } from 'three/addons/loaders/ColladaLoader.js';

export const JOINT_NAMES = ['joint1', 'joint2', 'joint3', 'joint4', 'joint5', 'joint6'];
export const C = new THREE.Matrix4().makeRotationX(-Math.PI / 2);
const Cinv = C.clone().invert();

function xyz(text, fallback = [0, 0, 0]) {
  const values = String(text || '').trim().split(/\s+/).filter(Boolean).map(Number);
  return values.length === 3 && values.every(Number.isFinite) ? values : fallback;
}

function convertOrigin(element) {
  const xyzValues = xyz(element?.getAttribute('xyz'));
  const rpy = xyz(element?.getAttribute('rpy'));
  const position = new THREE.Vector3(...xyzValues).applyMatrix4(C);
  const qUrdf = new THREE.Quaternion().setFromEuler(new THREE.Euler(rpy[0], rpy[1], rpy[2], 'ZYX'));
  const rUrdf = new THREE.Matrix4().makeRotationFromQuaternion(qUrdf);
  const rotation = C.clone().multiply(rUrdf).multiply(Cinv);
  return { position, quaternion: new THREE.Quaternion().setFromRotationMatrix(rotation) };
}

async function parseRobot(xml, modelRootUrl) {
  const robot = xml.querySelector('robot');
  if (!robot) throw new Error('URDF 中没有 robot 根节点');
  const links = new Map();
  const linkGroups = new Map();
  for (const element of robot.querySelectorAll(':scope > link')) {
    const name = element.getAttribute('name');
    const group = new THREE.Group();
    group.name = name;
    links.set(name, element);
    linkGroups.set(name, group);
  }
  const meshLoader = new ColladaLoader();
  const tasks = [];
  for (const [name, element] of links) {
    const mesh = element.querySelector('visual geometry mesh');
    if (!mesh) continue;
    const uri = mesh.getAttribute('filename') || '';
    const marker = '/agx_arm_description/agx_arm_urdf/';
    const relative = uri.includes(marker) ? uri.split(marker).pop() : uri;
    if (!relative) throw new Error(`无法解析 ${name} 的网格路径`);
    const url = `${modelRootUrl}${relative}`;
    tasks.push(meshLoader.loadAsync(url).then(collada => {
      const visual = new THREE.Group();
      visual.name = `${name}_visual`;
      visual.add(collada.scene);
      linkGroups.get(name).add(visual);
    }));
  }
  await Promise.all(tasks);
  return { robot, links, linkGroups };
}

function constructKinematicTree(parsed) {
  const { robot, linkGroups } = parsed;
  const childLinks = new Set();
  const joints = [];
  for (const element of robot.querySelectorAll(':scope > joint')) {
    const parentName = element.querySelector(':scope > parent')?.getAttribute('link');
    const childName = element.querySelector(':scope > child')?.getAttribute('link');
    if (!parentName || !childName || !linkGroups.has(parentName) || !linkGroups.has(childName)) continue;
    const frame = new THREE.Group();
    frame.name = `${element.getAttribute('name')}_origin`;
    const origin = convertOrigin(element.querySelector(':scope > origin'));
    frame.position.copy(origin.position);
    frame.quaternion.copy(origin.quaternion);
    linkGroups.get(parentName).add(frame);
    childLinks.add(childName);
    const type = element.getAttribute('type');
    if (type === 'revolute' || type === 'continuous') {
      const name = element.getAttribute('name');
      const axisText = element.querySelector(':scope > axis')?.getAttribute('xyz') || '1 0 0';
      const axis = new THREE.Vector3(...xyz(axisText)).transformDirection(C);
      const limit = element.querySelector(':scope > limit');
      const lower = type === 'continuous' ? -Math.PI : Number(limit?.getAttribute('lower') ?? -Math.PI);
      const upper = type === 'continuous' ? Math.PI : Number(limit?.getAttribute('upper') ?? Math.PI);
      const rotator = new THREE.Group();
      rotator.name = `${name}_motion`;
      frame.add(rotator);
      rotator.add(linkGroups.get(childName));
      joints.push({ name, axis, rotator, lower, upper, childName });
    } else {
      frame.add(linkGroups.get(childName));
    }
  }
  const roots = [...linkGroups.keys()].filter(name => !childLinks.has(name));
  const root = new THREE.Group();
  root.name = 'piper_urdf_root';
  roots.forEach(name => root.add(linkGroups.get(name)));
  const named = JOINT_NAMES.map(name => joints.find(j => j.name === name));
  if (named.some(j => !j)) throw new Error(`URDF 缺少关节：${named.map((j, i) => j ? '' : JOINT_NAMES[i]).filter(Boolean).join(', ')}`);
  return { root, joints: named };
}

export async function loadPiper(scene, urdfUrl, modelRootUrl) {
  const response = await fetch(urdfUrl);
  if (!response.ok) throw new Error(`URDF 读取失败：HTTP ${response.status}`);
  const xml = new DOMParser().parseFromString(await response.text(), 'application/xml');
  if (xml.querySelector('parsererror')) throw new Error('URDF XML 解析失败');
  const parsed = await parseRobot(xml, modelRootUrl);
  const built = constructKinematicTree(parsed);
  scene.add(built.root);
  // Bright joint markers make the URDF motion easier to read on a dark scene.
  const markerMat = new THREE.MeshBasicMaterial({ color: 0x22d3ee, depthTest: false });
  built.joints.forEach((joint, i) => {
    const marker = new THREE.Mesh(new THREE.SphereGeometry(0.010, 12, 12), markerMat);
    marker.name = `joint_marker_${i + 1}`;
    marker.renderOrder = 20;
    joint.rotator.add(marker);
  });
  // Base link origin is not a revolute joint, so add it explicitly; otherwise
  // J1/J2 (coincident in this URDF) leaves only five visible cyan markers.
  const baseLink = parsed.linkGroups.get('base_link');
  if (baseLink) {
    const baseMarker = new THREE.Mesh(new THREE.SphereGeometry(0.010, 12, 12), markerMat);
    baseMarker.name = 'base_marker';
    baseMarker.renderOrder = 20;
    baseLink.add(baseMarker);
  }
  // A tool-tip probe attached to the gripper base, used for the motion trail.
  // The gripper_base +Z axis points back toward the wrist on this URDF.
  // Anchor the probe on the finger link instead of floating behind the gripper.
  const finger = parsed.linkGroups.get('gripper_link1') || parsed.linkGroups.get('gripper_base');
  const toolTip = new THREE.Object3D();
  toolTip.name = 'tool_tip_probe';
  toolTip.position.set(0, 0, 0.035);
  if (finger) {
    finger.add(toolTip);
    const tipMarker = new THREE.Mesh(
      new THREE.SphereGeometry(0.014, 14, 14),
      new THREE.MeshBasicMaterial({ color: 0xfbbf24, depthTest: false })
    );
    tipMarker.name = 'tool_tip_marker';
    tipMarker.renderOrder = 21;
    toolTip.add(tipMarker);
  }
  return {
    root: built.root,
    joints: built.joints,
    limits: built.joints.map(j => [j.lower, j.upper]),
    linkGroups: parsed.linkGroups,
    toolTip,
  };
}

export function setJointValues(model, values) {
  values.forEach((value, i) => {
    const joint = model.joints[i];
    const [lo, hi] = model.limits[i];
    const q = THREE.MathUtils.clamp(value, lo, hi);
    joint.rotator.quaternion.setFromAxisAngle(joint.axis, q);
  });
}
