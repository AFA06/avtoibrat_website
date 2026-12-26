import * as T from 'three';
// A single scene-space weather system. All buffers and tire emitters are pooled.
export function makeWeather(scene,car){
 const mobile=innerWidth<=720,snowCount=mobile?130:380,sprayCount=mobile?70:180,total=snowCount+sprayCount;
 const positions=new Float32Array(total*3),sizes=new Float32Array(total),alphas=new Float32Array(total),life=new Float32Array(sprayCount),velocity=new Float32Array(sprayCount*3);
 const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.BufferAttribute(positions,3));geometry.setAttribute('size',new T.BufferAttribute(sizes,1));geometry.setAttribute('opacity',new T.BufferAttribute(alphas,1));
 const material=new T.ShaderMaterial({transparent:true,depthWrite:false,uniforms:{scale:{value:700}},
 vertexShader:'attribute float size;attribute float opacity;uniform float scale;varying float a;void main(){vec4 p=modelViewMatrix*vec4(position,1.);a=opacity;gl_Position=projectionMatrix*p;gl_PointSize=clamp(size*scale/max(1.,-p.z),1.,5.);}',
 fragmentShader:'varying float a;void main(){float r=length(gl_PointCoord-.5)*2.;float alpha=a*smoothstep(1.,.18,r);if(alpha<.008)discard;gl_FragColor=vec4(.88,.95,1.,alpha);}'
 });
 const points=new T.Points(geometry,material);points.name='Winter snowfall and pooled tire slush';points.frustumCulled=false;points.visible=false;scene.add(points);
 const previous=new T.Vector3(),direction=new T.Vector3(),contact=new T.Vector3();
 const tires=[];car.traverse(o=>{if(o.name.startsWith('Knuckle_'))tires.push({local:o.position.clone(),side:Math.sign(o.position.x)});});
 let initialized=false,lastSample=0,speed=0,acceleration=0,lastMove=0,cursor=0,budget=0,emitted=0,coverage=.13;
 function resetSnow(){for(let i=0;i<snowCount;i++){const k=i*3;positions[k]=car.position.x+(Math.random()-.5)*48;positions[k+1]=Math.random()*15;positions[k+2]=car.position.z+(Math.random()-.5)*48;sizes[i]=.022+Math.random()*.045;alphas[i]=.16+Math.random()*.38;}}
 function observe(now,roadOffset=2.5){
  if(!initialized){previous.copy(car.position);lastSample=now;initialized=true;return {speed:0,decelerating:false};}
  const dt=Math.max(.008,(now-lastSample)/1000),distance=previous.distanceTo(car.position),old=speed;
  if(distance>.001){direction.subVectors(car.position,previous).normalize();speed=distance/dt;if(speed>45||distance>5){speed=0;budget=0;resetSnow();}else lastMove=now;acceleration=(speed-old)/dt;}
  else if(now-lastMove>100){speed=0;acceleration=0;}
  coverage=.13+Math.max(0,Math.min(1,(Math.abs(roadOffset)-3.9)/1.5))*.87;
  previous.copy(car.position);lastSample=now;
  return {speed,decelerating:old>1&&acceleration<-.8};
 }
 function tick(dt,now,on,camera,height){
  if(points.visible!==on){points.visible=on;resetSnow();life.fill(0);alphas.fill(0,snowCount);budget=0;}
  if(!on)return;
  material.uniforms.scale.value=height/(2*Math.tan(T.MathUtils.degToRad(camera.fov/2)));
  for(let i=0;i<snowCount;i++){
   const k=i*3;positions[k]+=(.12+Math.sin(now*.0002+i)*.10)*dt;positions[k+1]-=(.45+(i%11)*.07)*dt;
   if(positions[k+1]<.02)positions[k+1]=15;
   if(positions[k]<car.position.x-24)positions[k]+=48;else if(positions[k]>car.position.x+24)positions[k]-=48;
   if(positions[k+2]<car.position.z-24)positions[k+2]+=48;else if(positions[k+2]>car.position.z+24)positions[k+2]-=48;
  }
  const moving=now-lastMove<110&&speed>.15;
  if(moving){budget+=Math.min(mobile?60:120,speed*9*coverage*(1+Math.max(0,Math.min(2,acceleration*.08))))*dt;car.updateMatrixWorld(true);}
  while(moving&&budget>=1){
   budget--;const i=cursor++%sprayCount,k=(snowCount+i)*3,v=i*3,tire=tires[cursor%tires.length];contact.copy(tire.local).applyMatrix4(car.matrixWorld);
   const lateral=tire.side*.12,cos=Math.cos(car.rotation.y),sin=Math.sin(car.rotation.y);
   positions[k]=contact.x+cos*lateral;positions[k+1]=.045;positions[k+2]=contact.z-sin*lateral;
   const kick=.25+Math.random()*.65;
   velocity[v]=-direction.x*Math.min(speed*.2,2.2)+cos*tire.side*kick;velocity[v+1]=.35+Math.random()*.5;velocity[v+2]=-direction.z*Math.min(speed*.2,2.2)-sin*tire.side*kick;
   life[i]=.35+Math.random()*.3;sizes[snowCount+i]=.025+Math.random()*.035;emitted++;
  }
  if(!moving)budget=0;
  for(let i=0;i<sprayCount;i++){
   const k=(snowCount+i)*3,v=i*3;life[i]-=dt;
   if(life[i]>0&&positions[k+1]>0){positions[k]+=velocity[v]*dt;positions[k+1]+=velocity[v+1]*dt;positions[k+2]+=velocity[v+2]*dt;velocity[v+1]-=2.8*dt;alphas[snowCount+i]=Math.min(.65,life[i]*1.8);}else alphas[snowCount+i]=0;
  }
  geometry.attributes.position.needsUpdate=true;geometry.attributes.size.needsUpdate=true;geometry.attributes.opacity.needsUpdate=true;
 }
 return {observe,tick,state(){let active=0;for(let i=0;i<sprayCount;i++)if(alphas[snowCount+i]>0)active++;return {snowParticles:points.visible?snowCount:0,tireParticles:points.visible?active:0,tireEmitted:emitted,vehicleSpeed:performance.now()-lastMove<110?speed:0};}};
}
