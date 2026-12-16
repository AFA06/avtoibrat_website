// Side-view sprites of the school Gentra for the real-exam result road: the body without wheels, and one wheel
// (so the page can spin it). Orthographic, so the profile is flat and the axle positions are exact.
// Build: npx esbuild render-road-car.js --bundle --format=esm --outfile=<dir>/render.js ; run with render-road-car.cjs
import * as THREE from 'three';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';

async function stage() {
  const renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, preserveDrawingBuffer: true});
  renderer.setPixelRatio(1);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.25;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  document.body.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 1.9;
  const car = (await new GLTFLoader().loadAsync('/gentra.glb')).scene;
  scene.add(car);
  car.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(car);
  const center = box.getCenter(new THREE.Vector3());
  car.position.sub(new THREE.Vector3(center.x, box.min.y, center.z));
  car.updateMatrixWorld(true);
  // Place the student-panel logo on the Gentra doors.
  const shell = car.getObjectByName('Coachwork') || car, v = new THREE.Vector3(), pts = [];
  shell.traverse(m => { if (!m.isMesh) return; const p = m.geometry.attributes.position;
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld); pts.push(v.x, v.y, v.z); } });
  let y0 = 1/0, y1 = -1/0, z0 = 1/0, z1 = -1/0;
  for (let i = 0; i < pts.length; i += 3) { y0 = Math.min(y0, pts[i+1]); y1 = Math.max(y1, pts[i+1]); z0 = Math.min(z0, pts[i+2]); z1 = Math.max(z1, pts[i+2]); }
  const H = y1 - y0, cz = (z0 + z1) / 2; let mx = 0;
  for (let i = 0; i < pts.length; i += 3) { const y = pts[i+1]; if (y > y0 + H*.3 && y < y0 + H*.55 && Math.abs(pts[i+2] - cz) < .6) mx = Math.max(mx, Math.abs(pts[i])); }
  const logo = await new THREE.ImageLoader().loadAsync('/student-logo.jpg');
  const decal = document.createElement('canvas');
  decal.width = 652;
  decal.height = 212;
  const ctx = decal.getContext('2d');
  ctx.drawImage(logo, 186, 395, decal.width, decal.height, 0, 0, decal.width, decal.height);
  // Use the same masks as the dark student logo. White pixels become transparent,
  // and the neutral lettering becomes light enough to read against the black paint.
  const pixels = ctx.getImageData(0, 0, decal.width, decal.height);
  const clamp = (value) => Math.min(1, Math.max(0, value));
  for (let i = 0; i < pixels.data.length; i += 4) {
    const red = pixels.data[i] / 255;
    const green = pixels.data[i + 1] / 255;
    const teal = clamp(2.45 * (green - red) - .05);
    const ink = clamp(1.16 - 1.19 * red) * (1 - teal);
    const opacity = ink + teal;
    const accent = opacity ? teal / opacity : 0;
    pixels.data[i] = 236 * (1 - accent);
    pixels.data[i + 1] = 245 * (1 - accent) + 166 * accent;
    pixels.data[i + 2] = 247 * (1 - accent) + 151 * accent;
    pixels.data[i + 3] = 255 * opacity;
  }
  ctx.putImageData(pixels, 0, 0);
  const tex = new THREE.CanvasTexture(decal);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  const doorWidth = 1.6;
  for (const sd of [-1, 1]) {
    const d = new THREE.Mesh(new THREE.PlaneGeometry(doorWidth, doorWidth * decal.height / decal.width), new THREE.MeshBasicMaterial({map: tex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, toneMapped: false}));
    d.position.set(sd * (mx + .012), y0 + H*.42, cz - .1); d.rotation.y = sd * Math.PI / 2; d.renderOrder = 3; car.add(d);
  }
  const sun = new THREE.DirectionalLight(0xffffff, 2.4); sun.position.set(6, 9, 2); scene.add(sun);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8899aa, .7));
  const wheels = [];
  car.traverse(o => { if (o.name.startsWith('Wheel_')) wheels.push(o); });
  return {renderer, scene, car, wheels, box: new THREE.Box3().setFromObject(car)};
}

window.renderRoadCar = async ({side, pxPerMetre}) => {
  const {renderer, scene, wheels, box} = await stage();
  const size = box.getSize(new THREE.Vector3());
  // Camera on the ±X side looking at the car's flank; the car runs along Z.
  const pad = .08, w = size.z + pad * 2, h = size.y + pad * 2;
  const cam = new THREE.OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, .1, 50);
  cam.position.set(side * 20, size.y / 2, (box.min.z + box.max.z) / 2); cam.lookAt(0, size.y / 2, (box.min.z + box.max.z) / 2);
  cam.updateMatrixWorld(); cam.updateProjectionMatrix();
  const W = Math.round(w * pxPerMetre), Hp = Math.round(h * pxPerMetre);
  renderer.setSize(W, Hp);
  const project = (p) => { const q = p.clone().project(cam); return [(q.x + 1) / 2 * W, (1 - q.y) / 2 * Hp]; };
  // Only the wheels on the camera's side are visible.
  const near = wheels.filter(o => Math.sign(o.getWorldPosition(new THREE.Vector3()).x) === side);
  const axles = near.map(o => { const b = new THREE.Box3().setFromObject(o); const c = b.getCenter(new THREE.Vector3());
    return {name: o.name, at: project(c), radius: b.getSize(new THREE.Vector3()).y / 2 * pxPerMetre}; });
  // Hide the wheels and their knuckles / springs: the page draws spinning wheels in their place.
  wheels.forEach(o => { o.visible = false; if (o.parent && o.parent !== scene) o.parent.visible = false; });
  renderer.render(scene, cam);
  const body = renderer.domElement.toDataURL('image/png');
  // One wheel alone, centred on its axle.
  const one = near[0];
  scene.traverse(o => { if (o.isMesh) o.visible = false; });
  for (let p = one; p; p = p.parent) p.visible = true;
  one.traverse(o => { o.visible = true; });
  const wb = new THREE.Box3().setFromObject(one), wc = wb.getCenter(new THREE.Vector3()), r = wb.getSize(new THREE.Vector3()).y / 2 + .01;
  const wcam = new THREE.OrthographicCamera(-r, r, r, -r, .1, 50);
  wcam.position.set(side * 20, wc.y, wc.z); wcam.lookAt(0, wc.y, wc.z); wcam.updateMatrixWorld();
  const S = Math.round(r * 2 * pxPerMetre);
  renderer.setSize(S, S);
  renderer.render(scene, wcam);
  const wheel = renderer.domElement.toDataURL('image/png');
  return {W, H: Hp, axles, wheelSize: S, body, wheel};
};
