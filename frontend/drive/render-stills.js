// Renders transparent studio stills of the school Gentra for the public site (no WebGL needed by visitors).
// Build: npx esbuild render-stills.js --bundle --format=esm --outfile=<dir>/render.js ; run with render-stills.cjs
import * as THREE from 'three';
import {brandVehicle} from './branding.js';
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
  if (decal) await brandVehicle(car, '/official-logo.png');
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
