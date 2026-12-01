import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {disposeRoots} from '../game/dispose-roots.js';

export async function fetchScene(id){
  const response=await fetch('/api/test/building-scenes/'+encodeURIComponent(id));
  if(!response.ok)throw new Error(`구역 데이터 HTTP ${response.status}`);
  return response.json();
}

export async function loadModels(spec){
  const results=new Array(spec.render.length);let next=0;
  const loader=new GLTFLoader();
  // Limit concurrent GLB decodes instead of loading twenty packages at once.
  const jobs=await Promise.allSettled(Array.from({length:Math.min(3,spec.render.length)},async()=>{
    while(next<spec.render.length){const index=next++;results[index]=await loader.loadAsync(spec.render[index].url);}
  }));
  const error=jobs.find(r=>r.status==='rejected');
  if(error){disposeRoots(results.filter(Boolean).map(g=>g.scene));throw error.reason;}
  return results;
}

export function assembleScene(spec,models){
  const root=new THREE.Group();root.rotation.x=Math.PI/2;
  const nodes=new Map();
  spec.render.forEach((entry,index)=>{
    const source=models[index].scene;source.updateMatrixWorld(true);
    const [sx,sy,sz]=Array.isArray(entry.scale)?entry.scale:[entry.scale,entry.scale,entry.scale];   // stages may squeeze the footprint per axis
    // An oriented building (2-camera stage): the package is turned by yaw about its vertical axis around `center`, then
    // scaled per axis, so that its long side runs along X. The server bakes the same thing into its colliders
    // (backend/building_scenes.py _bake): rest rotation Ry q and a hull stretched by L = R^T D R.
    const oriented=Number.isFinite(entry.yaw_rad);
    const transform=new THREE.Matrix4().makeScale(sx,sy,sz);
    if(oriented){
      const c=entry.center??[0,0,0];
      transform.multiply(new THREE.Matrix4().makeRotationY(entry.yaw_rad)).multiply(new THREE.Matrix4().makeTranslation(-c[0],-c[1],-c[2]));
      transform.premultiply(new THREE.Matrix4().makeTranslation(...entry.offset));
    }else transform.setPosition(...entry.offset);
    for(const f of entry.fragments){
      const original=source.getObjectByName(f.source_node);if(!original)throw new Error('모델 파편 없음: '+f.source_node);
      const node=original.clone(true);node.name=f.node;
      const placed=new THREE.Matrix4().multiplyMatrices(transform,original.matrixWorld);
      if(!oriented)placed.decompose(node.position,node.quaternion,node.scale);
      else orientNode(node,original,placed,entry.yaw_rad);
      node.traverse(child=>{child.userData.fragmentId=f.id;});
      node.userData.restPosition=node.position.clone();node.userData.restQuaternion=node.quaternion.clone();
      node.userData.restScale=node.scale.clone();
      root.add(node);nodes.set(f.id,node);
    }
  });
  return {root,nodes};
}

// Rest pose = rigid turn (Ry q); whatever stretch is left (per-axis scale seen from the turned fragment) is baked into a
// private copy of the geometry, so physics may move the node rigidly afterwards. Uniform leftovers just use node.scale.
const AXIS_Y=new THREE.Vector3(0,1,0);
function orientNode(node,original,placed,yaw){
  const p=new THREE.Vector3(),q0=new THREE.Quaternion(),s0=new THREE.Vector3();
  original.matrixWorld.decompose(p,q0,s0);
  node.position.setFromMatrixPosition(placed);
  node.quaternion.setFromAxisAngle(AXIS_Y,yaw).multiply(q0);
  const linear=placed.clone().setPosition(0,0,0);
  const stretch=new THREE.Matrix4().makeRotationFromQuaternion(node.quaternion.clone().invert()).multiply(linear);
  const e=stretch.elements,u=e[0];
  const uniform=Math.abs(e[5]-u)<1e-6&&Math.abs(e[10]-u)<1e-6&&[1,2,4,6,8,9].every(i=>Math.abs(e[i])<1e-6);
  if(uniform){node.scale.setScalar(u);return;}
  node.scale.set(1,1,1);
  node.traverse(o=>{if(o.isMesh){o.geometry=o.geometry.clone();o.geometry.applyMatrix4(o===node?stretch:stretch.clone().multiply(o.matrix));if(o!==node)o.matrix.identity();}});
}
