import test from 'node:test';
import assert from 'node:assert/strict';
import {shieldLook,shieldBadgeText,SHIELD_FADE_MS} from '../frontend/building-test/guard-shield.js';

test('no guard means no shield and no badge text',()=>{
  for(const ms of [0,-5,NaN,undefined,null]){
    assert.deepEqual(shieldLook(ms,123),{visible:false,fill:0,edge:0});
    assert.equal(shieldBadgeText(ms),'');
  }
});

test('while guarded the shield is visible and within bounds',()=>{
  for(const now of [0,100,500,1234]){
    const l=shieldLook(2000,now);
    assert.equal(l.visible,true);
    assert.ok(l.fill>=.12&&l.fill<=.24,`fill ${l.fill}`);
    assert.ok(l.edge>=.55&&l.edge<=.9,`edge ${l.edge}`);
  }
});

test('the shield fades out over the last part of the guard',()=>{
  const full=shieldLook(SHIELD_FADE_MS,0),half=shieldLook(SHIELD_FADE_MS/2,0),end=shieldLook(1,0);
  assert.ok(Math.abs(half.fill-full.fill/2)<1e-9);
  assert.ok(Math.abs(half.edge-full.edge/2)<1e-9);
  assert.ok(end.visible&&end.fill<full.fill/100);
});

test('the badge counts the guard down in tenths of a second, rounding up',()=>{
  assert.match(shieldBadgeText(2000),/2\.0초/);
  assert.match(shieldBadgeText(1951),/2\.0초/);
  assert.match(shieldBadgeText(1500),/1\.5초/);
  assert.match(shieldBadgeText(1),/0\.1초/);
  assert.match(shieldBadgeText(1500),/무적/);
});
