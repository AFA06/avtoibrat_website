import * as T from 'three';
export function winterFacade(variant){
 const size=512,canvas=()=>{const c=document.createElement('canvas');c.width=c.height=size;return c;};
 const diffuse=canvas(),emission=canvas(),rough=canvas(),normal=canvas();
 const c=diffuse.getContext('2d'),e=emission.getContext('2d'),r=rough.getContext('2d'),n=normal.getContext('2d');
 c.fillStyle=['#374c59','#41525d','#293e4d'][variant];c.fillRect(0,0,size,size);e.fillStyle='#000';e.fillRect(0,0,size,size);r.fillStyle='#a0a0a0';r.fillRect(0,0,size,size);n.fillStyle='#8080ff';n.fillRect(0,0,size,size);
 const cols=variant===1?5:8,rows=variant===2?8:5,cw=size/cols,ch=size/rows;
 for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
  const px=x*cw+cw*.1,py=y*ch+ch*.10,w=cw*.78,h=ch*.75,lit=(x*17+y*7+variant)%7<3;
  const g=c.createLinearGradient(px,py,px+w,py+h);g.addColorStop(0,lit?'#d8ae73':'#7994a7');g.addColorStop(.18,lit?'#e9c58b':'#415f76');g.addColorStop(.4,lit?'#ab7848':'#233e53');g.addColorStop(.48,lit?'#d0a66b':'#68859a');g.addColorStop(1,lit?'#866047':'#1b3043');
  c.fillStyle='#182a36';c.fillRect(px-2,py-2,w+4,h+5);c.fillStyle=g;c.fillRect(px,py,w,h);
  c.fillStyle='#9aa8a755';c.fillRect(px+2,py+2,w*.05,h-4);c.fillStyle='#20323e';c.fillRect(px+w*.49,py,2,h);c.fillRect(px,py+h*.38,w,2);
  c.fillStyle='#93a5ad';c.fillRect(px-3,py+h+2,w+6,2);
  if(lit){e.fillStyle='#e6a85c';e.fillRect(px+2,py+2,w-4,h-4);e.fillStyle='#1a1008';e.fillRect(px+w*.49,py,2,h);e.fillRect(px,py+h*.38,w,2);}
  r.fillStyle=lit?'#565656':'#363636';r.fillRect(px,py,w,h);
  n.fillStyle='#7480fa';n.fillRect(px-2,py-2,w+4,2);n.fillStyle='#8b80fa';n.fillRect(px-2,py+h,w+4,2);
 }
 // Fine stone/weathering detail without adding geometry or texture requests.
 for(let i=0;i<3200;i++){const x=(i*73)%512,y=(i*193)%512;c.fillStyle=i%2?'#e2eaf008':'#0000000a';c.fillRect(x,y,1,1);}
 const texture=(image,color=false)=>{const t=new T.CanvasTexture(image);if(color)t.colorSpace=T.SRGBColorSpace;return t;};
 return {map:texture(diffuse,true),emissiveMap:texture(emission,true),roughnessMap:texture(rough),normalMap:texture(normal)};
}
export function winterAsphalt(){
 const w=256,data=new Uint8Array(w*w*4),rough=new Uint8Array(w*w*4),normal=new Uint8Array(w*w*4);let seed=19;
 for(let y=0;y<w;y++)for(let x=0;x<w;x++){
  seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;seed>>>=0;const k=(y*w+x)*4,grain=(seed>>>16)%23,edge=Math.pow(Math.abs(x-w/2)/(w/2),9),streak=Math.sin(y*.031+x*.1)*3;
  const value=48+grain+edge*45+streak;data.set([value*.85,value*.96,value,255],k);
  const wet=84+grain*2+edge*72;rough.set([wet,wet,wet,255],k);normal.set([126+(seed>>>8)%5,126+(seed>>>20)%5,254,255],k);
 }
 const tex=buf=>{const t=new T.DataTexture(buf,w,w);t.wrapS=t.wrapT=T.RepeatWrapping;t.generateMipmaps=true;t.minFilter=T.LinearMipmapLinearFilter;t.needsUpdate=true;return t;};
 return {map:tex(data),roughnessMap:tex(rough),normalMap:tex(normal)};
}

export function winterSnow(){
 const w=128,data=new Uint8Array(w*w*4),normal=new Uint8Array(w*w*4);let seed=193;
 for(let i=0;i<w*w;i++){seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;seed>>>=0;const v=208+(seed>>>16)%36;data.set([v-6,v-2,v,255],i*4);normal.set([126+(seed>>>9)%5,126+(seed>>>20)%5,254,255],i*4);}
 const make=buf=>{const t=new T.DataTexture(buf,w,w);t.wrapS=t.wrapT=T.RepeatWrapping;t.generateMipmaps=true;t.minFilter=T.LinearMipmapLinearFilter;t.repeat.set(180,180);t.needsUpdate=true;return t;};return {map:make(data),normalMap:make(normal)};
}
