/* Seasonal scenery only. The director, spline, car, wheels and camera are untouched. */
import * as T from 'three';
import {at,frame} from './road.js';
import {winterFacade,winterAsphalt,winterSnow} from './winter-materials.js';
export function winterEnvironment(scene,car,ground,dome,sky,sun,lamps,renderer) {
  const group = new T.Group(); group.name = 'Seasonal roadside scenery'; scene.add(group);
  const originalEnvironment=scene.environment,originalEnvironmentIntensity=scene.environmentIntensity;
  let nightEnvironment=null;
  const extraTextures=[];
  function environment(){
    if(nightEnvironment)return nightEnvironment.texture;
    const room=new T.Scene();room.background=new T.Color(0x101f35);
    const panel=(color,x,y,z,w,h,ry)=>{const mesh=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(2.1),side:T.DoubleSide}));mesh.position.set(x,y,z);mesh.rotation.y=ry;room.add(mesh);};
    panel(0x8caec7,-8,5,0,13,5,Math.PI/2);panel(0xd0a46a,9,2,-4,7,3,-Math.PI/2);panel(0x426b89,0,8,-8,20,7,0);
    const pm=new T.PMREMGenerator(renderer);nightEnvironment=pm.fromScene(room,.08);pm.dispose();room.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});return nightEnvironment.texture;
  }
  const snow = new T.MeshStandardMaterial({color:0xe4f1f4,roughness:.85});
  const bark = new T.MeshStandardMaterial({color:0x38414a});
  // Alpha-tested photographic foliage uses one instanced draw call, not 54 meshes.
  const foliage = new T.MeshStandardMaterial({color:0xc7dfeb,alphaTest:.35,side:T.DoubleSide,roughness:.9,normalScale:new T.Vector2(.2,.2)});
  const count=54, trees=new T.InstancedMesh(new T.PlaneGeometry(1,1),foliage,count);
  const transform=new T.Object3D(), placements=[];
  for(let i=0;i<count;i++) {
    const u=.015+(i>>1)/27*.96,side=i%2?1:-1;
    const p=at(u,side*(9.1+(i*7)%5)),height=4.2+(i*13)%9*.28;
    if(Math.hypot(p.x-8.8,p.z-16)<4.5){p.x+=side*3.5;}
    placements.push({x:p.x,z:p.z,height});
    trees.setColorAt(i,new T.Color().setScalar(.84+(i%5)*.04));
  }
  trees.visible=false;
  let foliageTexture=null,mountainTexture=null,disposed=false;
  function loadPines(){
    if(foliageTexture)return;
    mountainTexture=new T.TextureLoader().load(new URL('../winter/mountains.webp',import.meta.url).href,texture=>{
      if(disposed){texture.dispose();return;}texture.colorSpace=T.SRGBColorSpace;
      const mountains=new T.Mesh(new T.PlaneGeometry(480,101),new T.MeshBasicMaterial({map:texture,color:0x7292ae,transparent:true,opacity:.72,fog:false,depthWrite:false}));mountains.position.set(60,40,-215);group.add(mountains);window.dispatchEvent(new Event('avto:public-winter'));
    });
    foliageTexture=new T.TextureLoader().load(new URL('../winter/pine-tree.webp',import.meta.url).href,texture=>{
      if(disposed){texture.dispose();return;}
      texture.colorSpace=T.SRGBColorSpace;foliage.map=texture;foliage.needsUpdate=true;trees.visible=true;
      window.dispatchEvent(new Event('avto:public-winter'));
    });
  }
  const bank=new T.InstancedMesh(new T.SphereGeometry(1,16,10),snow,240);
  for(let i=0;i<240;i++) {
    const u=(i>>1)/119,side=i%2?1:-1,p=at(u,side*6.2),f=frame(u);
    transform.position.set(p.x,.16+Math.sin(i*2.3)*.018,p.z);transform.rotation.set(0,Math.atan2(f.t.x,f.t.z),0);transform.scale.set(.62+Math.sin(i*1.7)*.08,.12+(i%3)*.02,1.85+Math.sin(i)*.22);transform.updateMatrix();bank.setMatrixAt(i,transform.matrix);
  }
  bank.receiveShadow=true;group.add(trees,bank);group.visible=false;
  // Two nearby street luminaires, using the existing renderer and its lights.
  for(const z of [20,-16]){
    const light=new T.PointLight(0xffd29a,22,19,2);light.position.set(5.45,5.25,z);group.add(light);
  }
  const fill=new T.DirectionalLight(0xa0c4df,1.1);group.add(fill,fill.target);
  const fillOffset=new T.Vector3(-9,7,10);
  const beamMaterial=new T.ShaderMaterial({transparent:true,depthWrite:false,side:T.DoubleSide,blending:T.AdditiveBlending,vertexShader:'varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',fragmentShader:'varying vec2 v;void main(){gl_FragColor=vec4(1.,.89,.68,.018*pow(v.y,2.));}'});
  const beamGeometry=new T.ConeGeometry(1.9,7,18,1,true);beamGeometry.translate(0,-3.5,0);beamGeometry.rotateX(-Math.PI/2);
  const beams=[];
  const headlights=new T.Group();headlights.name='Winter headlight illumination';car.add(headlights);headlights.visible=true;
  for(const x of [-.58,.58]){
    const light=new T.SpotLight(0xffe0ad,210,23,.31,.7,2);light.position.set(x,.51,2.28);
    light.target.position.set(x,.10,11);headlights.add(light,light.target);
    const beam=new T.Mesh(beamGeometry,beamMaterial);beam.position.copy(light.position);beam.rotation.x=.045;headlights.add(beam);beams.push(beam);
  }

  const signGroup=new T.Group();signGroup.name='Wooden seasonal greeting';signGroup.position.set(8.8,0,16);signGroup.rotation.y=-2.60;group.add(signGroup);
  const signCanvas=document.createElement('canvas');signCanvas.width=1024;signCanvas.height=320;
  const emission=document.createElement('canvas');emission.width=1024;emission.height=320;
  const signTexture=new T.CanvasTexture(signCanvas),signGlow=new T.CanvasTexture(emission);signTexture.colorSpace=signGlow.colorSpace=T.SRGBColorSpace;
  const timber=new T.MeshStandardMaterial({color:0x60442e,roughness:.9});
  const board=new T.Mesh(new T.BoxGeometry(5.6,1.75,.20),timber);board.position.y=2.45;board.castShadow=true;signGroup.add(board);
  const sign=new T.Mesh(new T.PlaneGeometry(5.53,1.68),new T.MeshStandardMaterial({map:signTexture,emissiveMap:signGlow,emissive:0xffce85,emissiveIntensity:.9,roughness:.8}));sign.position.set(0,2.45,.111);signGroup.add(sign);
  for(const x of [-2.1,2.1]){const post=new T.Mesh(new T.BoxGeometry(.18,2.5,.22),timber);post.position.set(x,1.25,0);post.castShadow=true;signGroup.add(post);}
  for(let i=0;i<8;i++){const cap=new T.Mesh(new T.SphereGeometry(1,12,6),snow);cap.scale.set(.48,.12+(i%3)*.025,.19);cap.position.set(-2.45+i*.7,3.35,.015);signGroup.add(cap);}
  const warm=new T.MeshBasicMaterial({color:0xffd597});
  const festive=new T.Group();group.add(festive);
  const bulbs=new T.InstancedMesh(new T.SphereGeometry(.045,6,4),warm,156);
  for(let i=0;i<156;i++){const tree=placements[[0,3,8,13,30,39][Math.floor(i/26)]],t=(i%26)/26,angle=t*Math.PI*7;transform.position.set(tree.x+Math.cos(angle)*(1-t)*1.2,.7+t*(tree.height-.6),tree.z+Math.sin(angle)*(1-t)*1.2);transform.rotation.set(0,0,0);transform.scale.set(1,1,1);transform.updateMatrix();bulbs.setMatrixAt(i,transform.matrix);}festive.add(bulbs);
  const signBulbs=new T.InstancedMesh(new T.SphereGeometry(.045,7,5),warm,13);for(let i=0;i<13;i++){transform.position.set(-2.55+i*.425,3.38,.18);transform.updateMatrix();signBulbs.setMatrixAt(i,transform.matrix);}signGroup.add(signBulbs);
  const signLight=new T.PointLight(0xffc47b,9,7,2);signLight.position.set(0,3.8,1.2);signGroup.add(signLight);
  let signPhase='';
  function labelSign(){
    const phase=document.documentElement.dataset.publicWinter,lang=document.documentElement.lang;
    if(signPhase===phase+lang)return;signPhase=phase+lang;
    const c=signCanvas.getContext('2d'),e=emission.getContext('2d');
    c.fillStyle='#4b3326';c.fillRect(0,0,1024,320);e.fillStyle='#000';e.fillRect(0,0,1024,320);
    for(let i=0;i<220;i++){c.strokeStyle=i%2?'#b28e5c18':'#100a0730';c.lineWidth=1+i%3;c.beginPath();c.moveTo(0,i*1.6);c.bezierCurveTo(220,i*1.6-12,750,i*1.6+13,1024,i*1.6-4);c.stroke();}
    c.fillStyle='#170d0999';c.fillRect(0,156,1024,3);
    const festivePhase=phase==='new-year';
    const lines=lang==='ru'?[festivePhase?'Новый год —':'Зимние дороги —','безопасного пути!']:lang==='uz-kr'?[festivePhase?'Янги йил —':'Қиш фасли —','хавфсиз йўллар сари!']:[festivePhase?'Yangi yil —':'Qish fasli —','xavfsiz yo‘llar sari!'];
    for(const context of [c,e]){context.textAlign='center';context.textBaseline='middle';context.fillStyle='#f5cd86';context.font='600 70px Georgia,serif';context.fillText(lines[0],512,99,950);context.font='600 57px Georgia,serif';context.fillText(lines[1],512,223,950);}
    signTexture.needsUpdate=signGlow.needsUpdate=true;festive.visible=signBulbs.visible=festivePhase;
  }
  const lampColors=new Map(lamps.map(o=>[o.material,o.material.emissive.clone()]));
  const palette=new Map([[0x454951,0x304550],[0x42464c,0x304550],[0x686862,0x304550],[0xc5a988,0x526a77],[0xdec9ac,0x7d929e],[0x4b6955,0x96adb5],[0x78917a,0xc1d9de],[0x69534a,0x69534a],[0xa8b2a3,0xc7dce2],[0x849b89,0x99b7c5],[0x657e6d,0x6e97ac]]);
  const originals=new Map();
  scene.traverse(o=>{
    if(!o.isMesh || o===dome)return;
    for(let p=o;p;p=p.parent)if(p===car || p===group)return;
    for(const m of [].concat(o.material))if(m.color && (palette.has(m.color.getHex()) || o===ground || m.map?.isCanvasTexture&&!m.isMeshBasicMaterial))originals.set(m,{color:m.color.clone(),roughness:m.roughness,metalness:m.metalness,visible:m.visible,map:m.map,roughnessMap:m.roughnessMap,normalMap:m.normalMap,emissiveMap:m.emissiveMap,emissive:m.emissive?.clone(),emissiveIntensity:m.emissiveIntensity,normalScale:m.normalScale?.clone()});
  });
  let facadeIndex=0;
  const surfaces=new Map();
  for(const [m,v] of originals){
    if(m===ground.material){const maps=winterSnow();extraTextures.push(...Object.values(maps));surfaces.set(m,maps);}
    else if([0x454951,0x42464c,0x686862].includes(v.color.getHex())){const maps=winterAsphalt();for(const t of Object.values(maps)){t.repeat.x=4/11.6;t.offset.x=.5;extraTextures.push(t);}surfaces.set(m,maps);}
    else if(v.map?.isCanvasTexture&&!m.isMeshBasicMaterial){const maps=winterFacade(facadeIndex++%3);extraTextures.push(...Object.values(maps));surfaces.set(m,maps);}
  }
  function restore(m,v){m.color.copy(v.color);m.roughness=v.roughness;m.metalness=v.metalness;m.visible=v.visible;m.map=v.map;m.normalMap=v.normalMap;m.roughnessMap=v.roughnessMap;m.emissiveMap=v.emissiveMap;if(v.emissive)m.emissive.copy(v.emissive);m.emissiveIntensity=v.emissiveIntensity;if(v.normalScale)m.normalScale.copy(v.normalScale);m.needsUpdate=true;}
  let active=false;beams.forEach(beam=>beam.visible=false);
  return {update(opening,camera){
    const on=Boolean(document.documentElement.dataset.publicWinter);
    if(on!==active){
      group.visible=on;beams.forEach(beam=>beam.visible=on);active=on;
      for(const [m,v] of originals){restore(m,v);if(on){const hex=v.color.getHex();if(m===ground.material)m.color.setHex(0xb9cbd4);else if(palette.has(hex))m.color.setHex(palette.get(hex));if(hex===0x4b6955||hex===0x78917a||hex===0x69534a||hex===0xa8b2a3||hex===0x849b89||hex===0x657e6d)m.visible=false;
        if(surfaces.has(m)){Object.assign(m,surfaces.get(m));m.normalScale.set(.045,.045);if(m===ground.material){m.roughness=.95;}else if([0x454951,0x42464c,0x686862].includes(hex)){m.color.setHex(0x7895a3);m.roughness=.82;m.metalness=.09;}else{m.color.setHex(0xadbfc9);m.emissive.setHex(0xffc37e);m.emissiveIntensity=.65;m.roughness=.65;m.metalness=.12;}m.needsUpdate=true;}
      }}
      scene.environment=on?environment():originalEnvironment;scene.environmentIntensity=on?1.65:originalEnvironmentIntensity;
      for(const [m,color] of lampColors)m.emissive.copy(on?new T.Color(0xffd19b):color);
      if(!on){sun.shadow.radius=1;sky.color.setHex(0xffe8cc);sky.groundColor.setHex(0x94a0aa);}
    }
    dome.material.uniforms.winter.value=on?1:0;
    if(!on)return;
    loadPines();labelSign();fill.position.copy(car.position).add(fillOffset);fill.target.position.copy(car.position);
    placements.forEach((p,i)=>{
      transform.position.set(p.x,p.height/2,p.z);transform.rotation.set(0,Math.atan2(camera.position.x-p.x,camera.position.z-p.z),0);
      transform.scale.set(p.height*2/3,p.height,1);transform.updateMatrix();trees.setMatrixAt(i,transform.matrix);
    });
    trees.instanceMatrix.needsUpdate=true;
    scene.fog.color.setHex(0x294959);scene.fog.density=.012;
    sun.color.setHex(0xc4dfe9);sun.intensity=.90+.30*opening;sun.shadow.radius=3;
    sky.color.setHex(0x9cc8e1);sky.groundColor.setHex(0x314958);sky.intensity=.7;
    lamps.forEach(o=>{o.material.emissiveIntensity=3.0+opening*.6});
  },state(){return {woodenSignVisible:group.visible&&signGroup.visible,festiveLights:group.visible&&festive.visible};},dispose(){
    disposed=true;if(foliageTexture && !foliage.map)foliageTexture.dispose();
    for(const [m,v] of originals)restore(m,v);
    scene.environment=originalEnvironment;scene.environmentIntensity=originalEnvironmentIntensity;nightEnvironment?.dispose();mountainTexture?.dispose();extraTextures.forEach(t=>t.dispose());
    for(const [m,color] of lampColors)m.emissive.copy(color);
  }};
}
