import * as THREE from 'three';

// Guard shield (2026-12-02, user): while the server ignores body hits (a new building's 2 s guard, a directed motion's
// preparation) the building wears a pulsing blue shield, so the player does not think the system missed a hit.
// Display only: the guard itself is owned by the server (`spawn_guard_ms` in the model state).

export const SHIELD_FADE_MS=400;      // the shield fades out over the last part of the guard
export const SHIELD_PAD=1.04;         // the box is a little larger than the building

// How strong the shield looks `remainingMs` before the guard ends. Pure, so it can be tested without a renderer.
export function shieldLook(remainingMs,now=0){
  if(!(remainingMs>0))return {visible:false,fill:0,edge:0};
  const fade=Math.min(1,remainingMs/SHIELD_FADE_MS),pulse=.5+.5*Math.sin(now/170);
  return {visible:true,fill:(.12+.12*pulse)*fade,edge:(.55+.35*pulse)*fade};
}

// Text on the HUD badge (remaining seconds, one decimal).
export function shieldBadgeText(remainingMs){
  return remainingMs>0?`무적 ${(Math.ceil(remainingMs/100)/10).toFixed(1)}초`:'';
}

// A translucent box with bright edges around one scene's building (`target` = the group that holds the fragments).
export function createGuardShield(scene){
  const fill=new THREE.Mesh(new THREE.BoxGeometry(1,1,1),new THREE.MeshBasicMaterial({color:0x38bdf8,transparent:true,opacity:0,depthWrite:false,side:THREE.DoubleSide}));
  const edge=new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1,1,1)),new THREE.LineBasicMaterial({color:0x7dd3fc,transparent:true,opacity:0,depthWrite:false}));
  const group=new THREE.Group();group.add(fill,edge);group.visible=false;group.renderOrder=10;fill.renderOrder=10;edge.renderOrder=11;
  scene.add(group);
  const box=new THREE.Box3(),size=new THREE.Vector3(),center=new THREE.Vector3();
  let measuredAt=-Infinity;
  return {
    group,
    // `active` false hides it. The box is measured again at most every 200 ms (the building may still be settling when
    // the guard starts), not every frame.
    update(target,active,remainingMs,now){
      const look=active?shieldLook(remainingMs,now):{visible:false,fill:0,edge:0};
      if(group.visible!==look.visible)group.visible=look.visible;
      if(!look.visible){measuredAt=-Infinity;return;}
      if(now-measuredAt>=200){
        measuredAt=now;target.updateWorldMatrix(true,true);box.setFromObject(target);
        if(box.isEmpty()){group.visible=false;return;}
        box.getSize(size);box.getCenter(center);
        group.position.copy(center);group.scale.copy(size).multiplyScalar(SHIELD_PAD);
      }
      fill.material.opacity=look.fill;edge.material.opacity=look.edge;
    },
    dispose(){
      scene.remove(group);
      for(const o of [fill,edge]){o.geometry.dispose();o.material.dispose();}
    },
  };
}
