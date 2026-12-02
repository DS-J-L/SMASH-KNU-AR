import {test,expect} from '@playwright/test';
import {readFileSync} from 'node:fs';
import * as g from '../../web/test/mono3d/geometry.js';

// 1-camera test (2026-11-28): the same full screen, session and recording as the 2-camera stage, and the phone's video
// reaching the PC over WebRTC. Both pages run in one browser here: this checks the wiring, not a real Wi-Fi.
test.use({launchOptions:{args:['--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader',
  '--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']}});

const KEY='fragment-test';
const JPEG='data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=';

async function openMono(page){
  await page.goto(`/test/building/?mode=mono&key=${KEY}`);
  await expect.poll(()=>page.evaluate(()=>window.buildingFragmentTest.snapshot().ready),{timeout:60000}).toBe(true);
}

test('1-camera PC: full screen with the session, the server keeps what the phone sent, saved and downloaded',async({page})=>{
  test.setTimeout(120000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await openMono(page);
  expect((await page.evaluate(()=>window.buildingFragmentTest.snapshot())).session).toMatchObject({state:'idle',limitMs:60000});
  // A synthetic phone (calibration, joints and a still); the PC page is the viewer.
  await page.evaluate(async({key,jpeg})=>{
    const u=new URL('/ws/test/mono3d',location.href);u.protocol='ws:';u.search=`?role=phone&key=${key}`;
    const ws=new WebSocket(u);await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});window.monoPhone=ws;
    ws.send(JSON.stringify({type:'mono3d_calib',image:{width:640,height:480},K:{fx:500,fy:500,cx:320,cy:240},
      camera:{R:[1,0,0,0,0,-1,0,1,0],t:[0,1,2],C:[0,-2,1]},marker_side_m:.2}));
    window.monoPhoneSend=()=>{ws.send(JSON.stringify({type:'mono3d_frame',valid:true,anchor_m:[0,.3,0],
      joints:{left_hip:[-.1,.3,.9],right_hip:[.1,.3,.9],right_wrist:[.1,.1,1]}}));
      ws.send(JSON.stringify({type:'mono3d_jpeg',t_ms:Math.round(performance.now()),data:jpeg}));};
  },{key:KEY,jpeg:JPEG});

  await expect(page.locator('#viewHud')).toBeHidden();
  await page.locator('#viewFullscreen').click();
  await expect(page.locator('#viewFullscreen')).toHaveText('전체화면 끝내기');
  await expect(page.locator('header')).toBeHidden();await expect(page.locator('#viewHud')).toBeVisible();
  await expect(page.locator('#sessionToggle')).toHaveText('자유 동작 시작');await expect(page.locator('#sessionSave')).toBeHidden();
  const sessionState=()=>page.evaluate(()=>window.buildingFragmentTest.snapshot().session);
  await page.locator('#sessionToggle').click();
  await expect(page.locator('#sessionToggle')).toHaveText('세션 중지');
  await expect.poll(async()=>(await sessionState()).server?.state).toBe('recording');
  for(let i=0;i<4;i++){await page.evaluate(()=>window.monoPhoneSend());await page.waitForTimeout(120);}
  await expect.poll(async()=>(await sessionState()).elapsedMs).toBeGreaterThan(500);
  await page.screenshot({path:'test-results/building-fragments/mono-session-running.png'});
  await page.locator('#sessionToggle').click();                                      // manual stop
  await expect.poll(async()=>(await sessionState()).server?.state).toBe('stopped');
  const stopped=(await sessionState()).server;
  expect(stopped).toMatchObject({stop_reason:'manual',dropped:0,errors:0});
  expect(stopped.counts.joints).toBe(4);expect(stopped.counts.frames).toBe(4);

  await expect(page.locator('#sessionToggle')).toHaveText('자유 동작 다시 시작');await expect(page.locator('#sessionSave')).toBeVisible();
  const name=`mono P01 ${Date.now()}`;
  await page.locator('#sessionSave').click();await page.locator('#sessionName').fill(name);
  await page.locator('#sessionSaveOk').click();
  await expect.poll(async()=>(await sessionState()).savedName).toBe(name);
  await expect(page.locator('#hudSessionLabel')).toHaveText('자유 동작 세션 · 중지함 · 저장함');
  const [zip]=await Promise.all([page.waitForEvent('download'),page.locator('#sessionDownload').click()]);
  expect(zip.suggestedFilename()).toBe(`${name}.zip`);
  const bytes=readFileSync(await zip.path());expect(bytes.subarray(0,2).toString()).toBe('PK');
  for(const file of ['meta.json','joints.jsonl','calib.jsonl','frames.jsonl'])expect(bytes.includes(Buffer.from(`${name}/${file}`))).toBe(true);
  expect(bytes.includes(Buffer.from(`${name}/frames/C0/`))).toBe(true);
  await page.locator('#sessionList').click();
  await expect(page.locator('#sessionListRows li').filter({hasText:name})).toHaveCount(1);
  const freeMarks=readFileSync(`test-results/pck-sessions/${name}/markers.jsonl`,'utf8').trim().split('\n').map(l=>JSON.parse(l).label);
  expect(freeMarks).toEqual(['session_start','free_start','session_stop']);       // a free session says so itself
  expect(JSON.parse(readFileSync(`test-results/pck-sessions/${name}/meta.json`,'utf8')).stage.session_kind).toBe('free');
  expect(errors).toEqual([]);
});

test('1-camera: the phone video reaches the PC over WebRTC, the PC cuts the outline out of it, a session gets stills alone',async({browser})=>{
  test.setTimeout(180000);
  const W=720,H=1280,SIDE=.6,C=[.1,-2.2,1.1];
  const f=g.normalize(g.sub([0,0,.8],C)),r=g.normalize(g.cross(f,[0,0,1])),d=g.cross(f,r),R=[...r,...d,...f];
  const pose={R,t:g.scale(g.matVec(R,C),-1),C},K=g.intrinsicsFromFov(W,H,80);
  const corners=[[-1,1],[1,1],[1,-1],[-1,-1]].map(([x,y])=>g.project(K,pose,[x*SIDE/2,y*SIDE/2,0]));
  const h=g.homography([[0,0],[6,0],[6,6],[0,6]],corners);
  const joints={0:[0,0,1.6],11:[-.18,0,1.45],12:[.18,0,1.45],13:[-.28,0,1.2],14:[.28,0,1.2],15:[-.3,0,1.1],16:[.3,0,1.1],
    23:[-.1,0,.95],24:[.1,0,.95],25:[-.1,0,.5],26:[.1,0,.5],27:[-.1,0,.09],28:[.1,0,.09]};
  const landmarks=[],world=[];
  for(let i=0;i<33;i++){
    if(!joints[i]){landmarks.push({x:0,y:0,visibility:0});world.push({x:0,y:0,z:0});continue;}
    const [u,v]=g.project(K,pose,joints[i]),w=g.scale(g.matVec(R,g.sub(joints[i],[0,0,.95])),.9);
    landmarks.push({x:u/W,y:v/H,visibility:.95});world.push({x:w[0],y:w[1],z:w[2]});
  }
  const context=await browser.newContext({permissions:['camera'],viewport:{width:1400,height:900}});
  const errors=[];
  await context.addInitScript(h=>{
    navigator.mediaDevices.getUserMedia=async()=>{
      const canvas=document.createElement('canvas');canvas.width=720;canvas.height=1280;const ctx=canvas.getContext('2d');
      const bits=[[1,0,1,1],[0,1,0,1],[0,0,1,1],[0,0,1,0]];
      const p=(x,y)=>{const w=h[6]*x+h[7]*y+1;return [(h[0]*x+h[1]*y+h[2])/w,(h[3]*x+h[4]*y+h[5])/w];};
      const fill=(x,y,size,color)=>{ctx.fillStyle=color;ctx.beginPath();[[x,y],[x+size,y],[x+size,y+size],[x,y+size]].forEach(([u,v],i)=>i?ctx.lineTo(...p(u,v)):ctx.moveTo(...p(u,v)));ctx.closePath();ctx.fill();};
      const draw=()=>{ctx.fillStyle='#eee';ctx.fillRect(0,0,720,1280);fill(0,0,6,'#000');for(let r=0;r<4;r++)for(let c=0;c<4;c++)if(bits[r][c])fill(c+1,r+1,1,'#fff');};
      draw();setInterval(draw,50);return canvas.captureStream(20);
    };
  },h);

  const pc=await context.newPage();pc.on('pageerror',e=>errors.push(`pc: ${e.message}`));
  await openMono(pc);
  await expect(pc.locator('#viewTransport')).toBeVisible();await expect(pc.locator('#viewTransport')).toContainText('JPEG 서버 중계');

  const phone=await context.newPage();phone.on('pageerror',e=>errors.push(`phone: ${e.message}`));
  const stub=`export async function createPoseLandmarker(){const d=${JSON.stringify({landmarks,world})};
    const mask={width:720,height:1280,close(){},getAsFloat32Array(){return new Float32Array(720*1280);}};
    return {delegate:'CPU',landmarker:{detectForVideo(){return {landmarks:[d.landmarks],worldLandmarks:[d.world],segmentationMasks:[mask],close(){}};},close(){}}};}`;
  await phone.route('**/camera/pose.js*',route=>route.fulfill({contentType:'application/javascript',body:stub}));
  await phone.goto(`/test/mono3d/?key=${KEY}`);
  await expect(phone.locator('#transport')).toHaveValue('rtc');                      // WebRTC is the default on the 1-camera page
  await phone.locator('#start').click();
  await phone.locator('#markerCm').fill(String(SIDE*100));await phone.locator('#markerCm').dispatchEvent('change');
  await phone.locator('#cameraHeight').fill(String(C[2]));await phone.locator('#cameraHeight').dispatchEvent('change');
  await phone.locator('#autoMarker').click();await expect(phone.locator('#cornerDone')).toBeVisible({timeout:20000});
  await phone.locator('#toBody').click();await phone.locator('#calibBody').click();
  await expect(phone.locator('#toMeasure')).toBeVisible({timeout:30000});await phone.locator('#toMeasure').click();

  const rtc=()=>pc.evaluate(()=>window.buildingFragmentTest.snapshot().rtcMain);
  await expect.poll(async()=>(await rtc()).status,{timeout:30000}).toBe('connected');
  await expect.poll(async()=>(await rtc()).frames,{timeout:20000}).toBeGreaterThan(20);
  await expect.poll(async()=>(await rtc()).live,{timeout:15000}).toBe(true);   // a frame in the last second (the PC also cuts an outline out of every one)
  expect((await rtc()).frameVisible).toBe(true);
  await expect.poll(()=>phone.evaluate(()=>window.__mono3dTransport.snapshot()),{timeout:10000}).toMatchObject({all:true,transport:'rtc'});
  await expect(pc.locator('#viewTransport')).toContainText('C0 영상: WebRTC 직접');
  await expect(phone.locator('#transportStatus')).toContainText('WebRTC 직접');

  // A session: the server tells the phone, which sends stills to the server alone while the video stays on WebRTC.
  await pc.locator('#viewFullscreen').click();await pc.locator('#sessionToggle').click();
  await expect.poll(()=>phone.evaluate(()=>window.__mono3dTransport.snapshot().serverRecording),{timeout:10000}).toBe(true);
  await expect.poll(()=>phone.evaluate(()=>window.__mono3dTransport.snapshot().recSent),{timeout:20000}).toBeGreaterThan(2);
  expect((await phone.evaluate(()=>window.__mono3dTransport.snapshot())).all).toBe(true);     // still WebRTC, not JPEG
  const before=(await rtc()).frames;
  await expect.poll(async()=>(await rtc()).frames,{timeout:10000}).toBeGreaterThan(before);     // the video is not interrupted
  await pc.screenshot({path:'test-results/building-fragments/mono-rtc-fullscreen.png'});
  await pc.locator('#sessionToggle').click();
  const server=()=>pc.evaluate(()=>window.buildingFragmentTest.snapshot().session.server);
  await expect.poll(async()=>(await server())?.state,{timeout:10000}).toBe('stopped');
  expect((await server()).counts.frames).toBeGreaterThan(2);expect((await server()).dropped).toBe(0);
  await expect.poll(()=>phone.evaluate(()=>window.__mono3dTransport.snapshot().serverRecording),{timeout:10000}).toBe(false);

  // The phone picks JPEG: the WebRTC video stops and the PC shows the relay again.
  await phone.locator('#transport').selectOption('jpeg');
  await expect.poll(async()=>(await rtc()).live,{timeout:10000}).toBe(false);
  await expect(pc.locator('#viewTransport')).toContainText('JPEG 서버 중계');
  expect(errors).toEqual([]);
  await context.close();
});


test('directed session (2026-11-29): prep 5 s cannot be hit, a broken building ends its motion at once, the free part is its own session',async({page})=>{
  test.setTimeout(120000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await openMono(page);
  // The real run is lead 5 s + 5 x (prep 5 s + do up to 10 s); shortened here.
  await page.evaluate(()=>window.buildingFragmentTest.setGuideTimes({leadS:.4,prepS:.8,motionS:1.5}));
  await page.locator('#viewFullscreen').click();
  await expect(page.locator('#guidePanel')).toBeVisible();await expect(page.locator('#guideOpts')).toBeVisible();
  await expect(page.locator('#sessionToggle')).toHaveText('자유 동작 시작');await expect(page.locator('#sessionDirected')).toHaveText('지정 동작 시작');
  await expect(page.locator('#guidedShuffle')).toBeChecked();
  await page.locator('#guidedNo').fill('4');
  await expect(page.locator('#guidedOrder')).toContainText('순서:');await expect(page.locator('#guidedOrder')).toContainText('→');await expect(page.locator('#guidedOrder')).toContainText('무적');
  await page.screenshot({path:'test-results/building-fragments/guide-options.png'});
  const snap=()=>page.evaluate(()=>window.buildingFragmentTest.snapshot());
  const sess=async()=>(await snap()).session;
  await page.locator('#sessionDirected').click();
  await expect(page.locator('#guideRun')).toBeVisible();await expect(page.locator('#guideOpts')).toBeHidden();
  await expect(page.locator('#sessionDirected')).toBeHidden();await expect(page.locator('#hudSessionLabel')).toHaveText('지정 동작 세션 · 진행 중');
  await expect.poll(async()=>(await snap()).blastEnabled).toBe(true);                  // one hit blows the whole building away
  const plan=(await sess()).guide;
  expect(plan.participant).toBe(4);expect([...plan.order].sort()).toEqual(['both_hands','left_foot','left_hand','right_foot','right_hand']);
  expect(plan.total).toBe(400+5*(800+1500));
  const labels={left_hand:'왼손',right_hand:'오른손',left_foot:'왼발',right_foot:'오른발',both_hands:'양손'};
  for(let i=0;i<5;i++){
    await expect(page.locator('#guideRun[data-kind="prep"] #guideTitle')).toContainText(labels[plan.order[i]],{timeout:15000});
    // the preparation: a whole building that cannot be hit
    await expect.poll(async()=>(await snap()).modelState?.spawn_guard_ms).toBeGreaterThan(0);
    // ... and it says so: the HUD badge names the guard (2026-12-02; the 3D shield is checked in building-duo.spec.js,
    // this full screen has no visible 3D scene in this synthetic setup)
    await expect.poll(async()=>(await snap()).guard.badge).toContain('무적');
    await expect.poll(async()=>(await snap()).removed,{timeout:5000}).toEqual([]);   // the broken one is restored during the preparation
    if(i===0)await page.screenshot({path:'test-results/building-fragments/guide-prep.png'});
    await expect(page.locator('#guideRun[data-kind="do"] #guideTitle')).toContainText(labels[plan.order[i]],{timeout:15000});
    await expect.poll(async()=>(await snap()).guard.badge,{timeout:3000}).toBe('');   // the motion itself: no guard badge
    if(i===0)await page.screenshot({path:'test-results/building-fragments/guide-running.png'});
    if(i<3){                                                                           // the first three buildings break at once
      await page.waitForTimeout(250);
      await page.evaluate(()=>window.buildingFragmentTest.sendToServer({type:'multi3d_model_drop_all'}));
      await expect.poll(async()=>(await snap()).removed.length,{timeout:3000}).toBeGreaterThan(0);
      await expect(page.locator('#guideRun[data-kind="prep"]')).toBeVisible();      // the next motion is already in its preparation ...
      expect((await snap()).removed.length).toBeGreaterThan(0);                       // ... and the broken building is still in view
    }
  }
  await expect.poll(async()=>(await sess()).state,{timeout:15000}).toBe('stopped');
  const end=await sess();
  expect(end).toMatchObject({reason:'timeout'});expect(end.elapsedMs).toBeLessThan(plan.total-2000);   // three motions ended early
  await expect(page.locator('#hudSessionLabel')).toHaveText('지정 동작 세션 · 안내 끝');
  await expect(page.locator('#guideOpts')).toBeVisible();                              // ready for the next participant
  await expect.poll(async()=>(await sess()).server?.state).toBe('stopped');

  const name=`directed ${Date.now()}`;
  await page.locator('#sessionSave').click();await page.locator('#sessionName').fill(name);await page.locator('#sessionSaveOk').click();
  await expect.poll(async()=>(await sess()).savedName).toBe(name);
  await expect(page.locator('#guidedNo')).toHaveValue('5');                            // the next participant

  const folder=`test-results/pck-sessions/${name}`;
  const marks=readFileSync(`${folder}/markers.jsonl`,'utf8').trim().split('\n').map(l=>JSON.parse(l));
  expect(marks.map(m=>m.label)).toEqual(['session_start','directed_start',...plan.order.flatMap(id=>[`motion:${id}`,'directed_end']),'session_stop']);
  const at=label=>marks.filter(m=>m.label===label).map(m=>m.server_ms);
  const starts=plan.order.map(id=>at(`motion:${id}`)[0]),ends=at('directed_end');
  starts.forEach((t,i)=>{
    const lasted=ends[i]-t;
    if(i<3)expect(lasted).toBeLessThan(1200);else expect(Math.abs(lasted-1500)).toBeLessThan(350);   // broken early / ran out
    if(i)expect(Math.abs((t-ends[i-1])-800)).toBeLessThan(350);                        // the preparation in between
  });
  const meta=JSON.parse(readFileSync(`${folder}/meta.json`,'utf8'));
  expect(meta.stage.session_kind).toBe('directed');
  expect(meta.stage.guided).toMatchObject({participant:4,shuffle:true,order:plan.order,prep_s:.8,ends_on_break:true});
  expect(errors).toEqual([]);
});
