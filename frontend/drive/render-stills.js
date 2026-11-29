// Renders transparent studio stills of the school Gentra for the public site (no WebGL needed by visitors).
// Build: npx esbuild render-stills.js --bundle --format=esm --outfile=<dir>/render.js ; run with render-stills.cjs
import * as THREE from 'three';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';

window.renderStill = async ({width, height, azimuth, elevation, distance, fov, targetY, decal}) => {
  const renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, preserveDrawingBuffer: true});
  renderer.setPixelRatio(1); renderer.setSize(width, height);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.12;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.body.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 1.7;
  const car = (await new GLTFLoader().loadAsync('/gentra.glb')).scene;
  car.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  scene.add(car);
  car.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(car);
  const center = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
  car.position.sub(new THREE.Vector3(center.x, box.min.y, center.z));
  car.updateMatrixWorld(true);
  if (decal) {
    // Same placement as the drive scene: the AvtoIbrat livery on both front doors.
    const shell = car.getObjectByName('Coachwork') || car, v = new THREE.Vector3(), pts = [];
    shell.traverse(m => { if (!m.isMesh) return; const p = m.geometry.attributes.position;
      for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld); pts.push(v.x, v.y, v.z); } });
    let y0 = 1/0, y1 = -1/0, z0 = 1/0, z1 = -1/0;
    for (let i = 0; i < pts.length; i += 3) { y0 = Math.min(y0, pts[i+1]); y1 = Math.max(y1, pts[i+1]); z0 = Math.min(z0, pts[i+2]); z1 = Math.max(z1, pts[i+2]); }
    const H = y1 - y0, cz = (z0 + z1) / 2; let mx = 0;
    for (let i = 0; i < pts.length; i += 3) { const y = pts[i+1]; if (y > y0 + H*.3 && y < y0 + H*.55 && Math.abs(pts[i+2] - cz) < .6) mx = Math.max(mx, Math.abs(pts[i])); }
    const tex = await new THREE.TextureLoader().loadAsync('/decal.png'); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
    for (const sd of [-1, 1]) {
      const d = new THREE.Mesh(new THREE.PlaneGeometry(1.6, .4), new THREE.MeshBasicMaterial({map: tex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, toneMapped: false}));
      d.position.set(sd * (mx + .012), y0 + H*.42, cz - .1); d.rotation.y = sd * Math.PI / 2; d.renderOrder = 3; car.add(d);
    }
  }
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.ShadowMaterial({opacity: .26}));
  ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
  const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(3, 9, 4); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 8; Object.assign(sun.shadow.camera, {left: -5, right: 5, top: 5, bottom: -5});
  scene.add(sun); scene.add(new THREE.HemisphereLight(0xffffff, 0x8899aa, .6));
  const cam = new THREE.PerspectiveCamera(fov, width / height, .1, 100);
  const a = THREE.MathUtils.degToRad(azimuth), e = THREE.MathUtils.degToRad(elevation);
  cam.position.set(Math.sin(a) * Math.cos(e) * distance, Math.sin(e) * distance + targetY, Math.cos(a) * Math.cos(e) * distance);
  cam.lookAt(0, targetY, 0);
  renderer.render(scene, cam);
  return {size: size.toArray().map(n => +n.toFixed(2)), data: renderer.domElement.toDataURL('image/png')};
};
