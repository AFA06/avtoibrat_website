// The official navbar lockup, projected onto the existing door paint geometry.
import * as T from 'three';
import {DecalGeometry} from 'three/addons/geometries/DecalGeometry.js';
export async function brandVehicle(car, url = new URL('../../brand/logo-white.png', import.meta.url).href) {
  const paint = car.getObjectByName('primary');
  if (!paint?.isMesh) return;
  const texture = await new T.TextureLoader().loadAsync(url);
  texture.colorSpace = T.SRGBColorSpace;
  texture.anisotropy = 4;
  const material = new T.MeshStandardMaterial({map:texture, transparent:true, depthWrite:false,
    roughness:.42, metalness:.05, polygonOffset:true, polygonOffsetFactor:-4});
  car.updateMatrixWorld(true);
  for (const side of [-1,1]) {
    const decal = new T.Mesh(new DecalGeometry(paint, new T.Vector3(side*.87,.65,.38),
      new T.Euler(0,side*Math.PI/2,0), new T.Vector3(1.02,1.02*texture.image.height/texture.image.width,.24)), material);
    decal.name = side < 0 ? 'Official brand right door' : 'Official brand left door';
    decal.renderOrder = 3;
    car.add(decal);
  }
}
