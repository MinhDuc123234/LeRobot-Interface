import * as THREE from 'three';
import {GLTFLoader} from '/assets/so101/GLTFLoader.js';
import {MeshoptDecoder} from '/assets/so101/meshopt_decoder.module.js';
import {OrbitControls} from '/assets/so101/OrbitControls.js';
export async function createViewer(container,message){
 const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});renderer.setPixelRatio(Math.min(window.devicePixelRatio,2));renderer.setClearColor(0x060e20);container.prepend(renderer.domElement);
 try{
 const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(38,1,.01,20);camera.up.set(0,0,1);camera.position.set(.55,-.75,.55);
 const controls=new OrbitControls(camera,renderer.domElement);controls.target.set(-.07,0,.16);controls.enableDamping=true;controls.update();
 scene.add(new THREE.HemisphereLight(0xffffff,0x273248,2));const sun=new THREE.DirectionalLight(0xffffff,2);sun.position.set(2,-3,4);scene.add(sun);
 const grid=new THREE.GridHelper(1.4,14,0x47556b,0x1c293b);grid.rotation.x=Math.PI/2;grid.position.z=-.01;scene.add(grid);
 const response=await fetch('/assets/so101/robot.urdf');if(!response.ok)throw Error('Không đọc được URDF SO-101');
 const xml=new DOMParser().parseFromString(await response.text(),'application/xml');if(xml.querySelector('parsererror'))throw Error('URDF không hợp lệ');
 const robot=xml.querySelector('robot'),links=new Map(),children=new Set(),joints=new Map(),loader=new GLTFLoader().setMeshoptDecoder(MeshoptDecoder),meshCache=new Map(),loads=[];
 function values(text){return (text||'0 0 0').trim().split(/\s+/).map(Number)}
 function origin(group,node){if(!node)return;let p=values(node.getAttribute('xyz')),r=values(node.getAttribute('rpy'));group.position.set(...p);group.rotation.set(r[0],r[1],r[2],'ZYX')}
 for(const link of [...robot.children].filter(x=>x.tagName==='link'))links.set(link.getAttribute('name'),new THREE.Group());
 for(const link of [...robot.children].filter(x=>x.tagName==='link')){
  const group=links.get(link.getAttribute('name'));
  for(const visual of [...link.children].filter(x=>x.tagName==='visual')){
   const file=visual.querySelector('geometry mesh')?.getAttribute('filename');if(!file||!/^assets\/[A-Za-z0-9_.-]+\.glb$/.test(file))continue;
   const placement=new THREE.Group();origin(placement,visual.querySelector(':scope > origin'));group.add(placement);
   if(!meshCache.has(file))meshCache.set(file,loader.loadAsync('/assets/so101/'+file));
   loads.push(meshCache.get(file).then(gltf=>placement.add(gltf.scene.clone(true))));
  }
 }
 for(const joint of [...robot.children].filter(x=>x.tagName==='joint')){
  const parent=joint.querySelector(':scope > parent')?.getAttribute('link'),child=joint.querySelector(':scope > child')?.getAttribute('link');
  if(!links.has(parent)||!links.has(child))continue;const pivot=new THREE.Group(),rotation=new THREE.Group();origin(pivot,joint.querySelector(':scope > origin'));links.get(parent).add(pivot);pivot.add(rotation);rotation.add(links.get(child));children.add(child);
  if(joint.getAttribute('type')==='revolute'){const axis=new THREE.Vector3(...values(joint.querySelector(':scope > axis')?.getAttribute('xyz')||'1 0 0')).normalize(),limit=joint.querySelector(':scope > limit');joints.set(joint.getAttribute('name'),{rotation,axis,lower:Number(limit?.getAttribute('lower')),upper:Number(limit?.getAttribute('upper')),current:null,target:null})}
 }
 for(const [name,group] of links)if(!children.has(name))scene.add(group);
 await Promise.all(loads);message.textContent='SO-101 · mô hình tĩnh, chưa kết nối robot';
 let frame=null,lastFrame=null,width=0,height=0;
 function resize(){let w=container.clientWidth,h=container.clientHeight;if(w&&h&&(w!==width||h!==height)){width=w;height=h;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()}}
 function tick(now){frame=requestAnimationFrame(tick);const dt=lastFrame===null?0:Math.min((now-lastFrame)/1000,.1);lastFrame=now;resize();for(const joint of joints.values()){if(joint.target===null)continue;joint.current+=(joint.target-joint.current)*(1-Math.exp(-dt/.045));joint.rotation.quaternion.setFromAxisAngle(joint.axis,joint.current)}controls.update();renderer.render(scene,camera)}
 return {start(){if(frame===null){lastFrame=null;frame=requestAnimationFrame(tick)}},stop(){if(frame!==null){cancelAnimationFrame(frame);frame=null;lastFrame=null}},setPositions(pose){for(const [name,joint] of joints){let value=pose[name+'.pos'];if(!Number.isFinite(value))continue;let angle=name==='gripper'?joint.lower+(Math.max(0,Math.min(100,value))/100)*(joint.upper-joint.lower):value*Math.PI/180;angle=Math.max(joint.lower,Math.min(joint.upper,angle));joint.target=angle;if(joint.current===null){joint.current=angle;joint.rotation.quaternion.setFromAxisAngle(joint.axis,angle)}}}};
 }catch(e){renderer.dispose();renderer.domElement.remove();throw e}
}
