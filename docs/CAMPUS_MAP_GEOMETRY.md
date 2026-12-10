# 대구캠퍼스 건물 형상과 외벽 재질

2026-12-10, 기존 캠퍼스의 8개 구역에 등록된 123개 건물을 다시 대조했다. 건물 식별은 공식 캠퍼스 지도, 평면은 OpenStreetMap과 기존 VWorld 계열 윤곽, 높이는 식별 가능한 건축물대장 표제부, 외벽 색과 마감은 지상 사진을 기준으로 삼았다. [공식 지도](https://en.knu.ac.kr/intro/map04.htm) · [건축HUB 표제부](https://www.hub.go.kr/portal/opn/tyb/idx-bdrg-ttlldr.do) · [자료 이용 조건](../web/public/assets/campus/README.md)

[건물 파괴 실험실](http://127.0.0.1:8765/monitor/fracture/)의 **캠퍼스 지형** 탭에서 새 합본을 보고 구역을 선택할 수 있다. **건물 파괴 → IT5호관**을 고르면 중정과 동별 단차를 적용한 단독 모델로 파괴와 복원을 시험할 수 있다.

[첫 36개 중 대표 사례](asset-validation/campus-map-geometry/before-after.jpg) · [게임의 전체 캠퍼스 화면](asset-validation/campus-map-geometry/overview.jpg)

## 부분 판독 13곳과 추정 15곳의 재조사

다른 방향과 촬영 연도의 로드뷰, 대학의 건물 사진과 생활관 연혁을 일반지도와 대조했다. 등록 ID 123개 중 현행 캠퍼스 화면에 표시하는 건물은 120개다. [28곳의 촬영 방향·사진·판독 내용](../assets/reference/campus-street-facades.json) · [게임 모델 수정 전후 8곳](asset-validation/campus-map-geometry/followup-before-after.jpg)

| 처리 결과 | 곳 | 근거와 적용 범위 |
| --- | ---: | --- |
| 외장과 부속 형상 수정 | 17 | 사과센터·면학관·PP구조실습실·테니스장 부속시설·차고 등의 벽과 창, 온실의 골조와 피복. 일부만 보이는 소규모 동은 식별한 면 또는 건물군의 공통 마감만 반영 |
| 건물 형상 교체 | 2 | 옛 기숙사 A동 자리에 직교하는 두 날개와 유리 계단대를 가진 9층 나래관을 배치. 청룡관은 대장의 7.2m 높이와 경기장을 향하는 계단식 스탠드를 적용 |
| 높이만 수정 | 1 | 사과포장개발실은 대장의 단층 7.15m를 반영. 외장과 개구부는 여전히 추정 |
| 현행 화면에서 제외 | 3 | 긍지관·협동관은 대학 연혁에 2021년 철거로 기록. 교양과정동은 2010·2013년에 있던 다층 건물이 2025년 세 방향의 지상사진에서 사라져 제외. 철거일 미확인 |
| 기존 모델 유지 | 5 | 옥수수저장창고, 온실관리사, 제1체육관 서쪽 이름 미등록 별동, 동위원소저장고, 학군단창고는 개별 외벽을 바꿀 만한 추가 근거 미확보 |

<details>
<summary>28곳의 건물별 변경 내역</summary>

| 등록 건물 | 이전 근거 | 이번에 반영한 범위 |
| --- | --- | --- |
| 사과연구센터 화성홀 | 부분 판독 | 붉은 벽돌, 밝은 창틀과 어두운 쌍창, 3층 |
| 농대사과센터 소규모 부속 윤곽 | 추정 | 본동과 이어지는 방향의 붉은 벽돌. 반대쪽과 출입구는 미확인 |
| 사과포장개발실 | 추정 | 대장 높이 7.15m만 적용. 외벽색 미확인 |
| 면학관 | 추정 | 크림색 벽, 분홍색 층간 띠, 2층 |
| 옛 성실관 자리의 나래관 | 부분 판독 | 9층 두 날개, 크림색 판과 유리 계단대 |
| 옛 긍지관 | 부분 판독 | 2021년 철거 기록. 현행 화면에서 제외 |
| 옛 협동관 | 부분 판독 | 2021년 철거 기록. 현행 화면에서 제외 |
| 교양과정동 | 추정 | 옛 다층 건물이 2025년 사진에서 사라져 현행 화면에서 제외 |
| PP구조실습실 | 부분 판독 | 적갈색 벽돌, 흰 기둥과 보, 쌍창 위 박공형 장식 |
| 청룡관 | 추정 | 경기장 쪽으로 내려가는 7.2m 관람석 |
| 제3합동강의동(현 조형관) | 부분 판독 | 붉은 벽돌과 밝은 격자 기둥·넓은 분할창 |
| 테크노빌딩 | 부분 판독 | 보이는 흰 벽과 작은 창. 긴 측면은 근사 |
| 법과대학 | 추정 | 누르스름한 벽·푸른 창과 측면 적갈색 판 분리 |
| 생활관 동쪽 이름 미등록 산업동 | 부분 판독 | 흰 상단, 붉은 벽, 밝은 기둥 사이 가로창 |
| 암석창고 | 부분 판독 | 회백색 세로 패널, 길게 묶인 창 |
| 환경과학연구소창고 | 추정 | 인접동과 연결된 쪽의 적갈색 벽돌·붉은 상부 띠 |
| 차고 | 부분 판독 | 마당 쪽 차량 칸과 도로 쪽 작은 창 분리 |
| 코트 사이 화장실 | 추정 | 단층 황갈색 조적과 네 방향 경사지붕 |
| 테니스장대기실 | 추정 | 황갈색 벽돌과 밝은 테두리의 긴 창 |
| 온실 5-3 | 부분 판독 | 연속 아치 피복의 유백색과 밝은 골조. 인접 동 경계는 근사 |
| 온실 5-4 | 부분 판독 | 유백색 아치 피복과 4.16m 용마루 |
| 온실1 | 추정 | 유리 박공, 은회색 창대. 연동 수 미확인 |
| 온실2 | 추정 | 유리 박공 가장자리와 분할창의 밝은 반사 |
| 옥수수저장창고 | 추정 | 수목·어린이집에 가려 기존 외장 유지 |
| 온실관리사 | 추정 | 낮은 윤곽만 보이고 외장 판독이 어려워 유지 |
| 제1체육관 서쪽 이름 미등록 별동 | 추정 | 수목·담·상가가 겹쳐 기존 외장 유지 |
| 동위원소저장고 | 추정 | 시설 기록으로 외장 도료를 특정하기 어려워 유지 |
| 학군단창고 | 부분 판독 | 별동 외장을 확인할 추가 근거가 없어 유지 |

</details>

사과연구센터 화성홀은 안뜰 정면에서 이름과 붉은 벽돌, 밝은 창틀이 함께 보인다. 옆 흰 건물에는 농업생명과학대학 1호관 표지가 있다. 작은 남서쪽 부속 윤곽은 연결된 벽돌 면만 반영했으며 독립 출입구와 뒤쪽 마감은 미확인이다. [사과연구센터 정면](https://www.google.com/maps/@?api=1&map_action=pano&pano=CIHM0ogKEICAgIDqxfKR6gE&heading=290&pitch=3&fov=83) · [옆 건물 표지](https://www.google.com/maps/@?api=1&map_action=pano&pano=CIHM0ogKEICAgIDqxaq4vwE&heading=65&pitch=3&fov=83)

면학관은 주차장에서 보이는 크림색 벽과 분홍색 층간 띠, PP구조실습실은 밝은 기둥과 보 사이의 적갈색 벽과 창 위 박공형 장식을 반영했다. 나래관은 생활관 전경·연혁, 제3합동강의동은 현재 조형관의 대학 사진을 대조했다. 보이지 않는 창 간격과 관람석 단수는 사진 비례에 따른 근사다. [나래관 전경](https://dorm.knu.ac.kr/dorm/dorm_12.php) · [생활관 연혁](https://dorm.knu.ac.kr/about/history.php) · [조형관 사진](https://photo.knu.ac.kr/www/selectPhotoInfoWebView.do?key=839&ctgryNo=3&photoInfoNo=6665)

직전 GLB와 재생성한 GLB를 대조해 본체 20개 변경, 3개 제외, 검토 대상 밖 95개 본체 일치를 확인했다. Blender 재가져오기에서 120개 본체의 경계 오차는 0m였다. 새 메시 3개의 폐합, 코트 화장실 지붕과 벽의 접촉, 나래관과 관람석의 지형 접촉을 확인했다. [건물별 GLB 비교](asset-validation/campus-map-geometry/followup-comparison.json) · [Blender 검증](asset-validation/campus-map-geometry/followup-qa.json)

## 1·2차 작업 당시의 건물 확인과 변경 범위

- OSM 건물 94개의 way와 좌표를 다시 조회해 기존 스냅샷과 일치함을 확인했다. GLB로 내보낸 모델의 편집 원본과 대조한 뒤 건물 본체를 평면에 투영해 OSM 면적 교집합을 구했다. 평균 IoU는 0.9990, 최솟값은 0.9536이다. 투영값은 기초 윤곽 근사이며 부속 마감과 중정 깊이는 지표에 포함되지 않는다. VWorld 기반 29개는 기존 윤곽을 따랐다. [윤곽 대조](asset-validation/campus-map-geometry/footprint-comparison.json)
- 건축물대장과 대조해 16개 모델의 건물군 높이를 조정했다. 과거 공대 10·11호관과 현재 IT1·IT3의 대응은 대학 사진 설명으로 확인했다. 누리관 동·서동에는 같은 등록 높이를 적용했다. 3곳에서는 대장의 지상층수에 맞춰 기존 근사 창 배열도 다시 만들었다. [높이 근거](../assets/reference/campus-map-height-review.json)
- 항공사진의 지붕 구조를 판독해 16개 건물의 옥상 돌출부나 곡면 지붕 등을 보완했다. 북쪽 온실의 아치형 지붕, 인문대학 옥상의 중앙 구조와 작은 양측 설비 등이 포함된다. 지상 재질과 색상은 아래의 지상 사진을 기준으로 해석했다.
- IT5호관은 대학의 개관 자료와 기존 외관 기록을 함께 대조했다. 정적 모델에는 중정을 열고, 단독 연습 모델에는 낮은 북쪽 동과 높은 남쪽 동을 함께 넣었다. 파편 64개는 중정 경계에서 먼저 분할해 볼록 충돌체가 빈 공간을 덮는 문제를 줄였다. [IT융복합관 개관 자료](https://www.knu.ac.kr/wbbs/wbbs/bbs/btin/viewBtin.action?bbs_cde=28&btin.appl_no=000000&btin.bbs_cde=28&btin.doc_no=1317256&btin.note_div=row&btin.page=15&btin.search_text=&btin.search_type=&menu_idx=202&popupDeco=false)
- 첫 작업에서 36곳, 후속 작업에서 나머지 87곳을 수정해 8개 구역의 등록 건물 123곳에 모두 반영했다. [123개 건물별 기록](asset-validation/campus-map-geometry/coverage.json)

## 2차 작업에서 수정한 87개 건물

직전 GLB와 새 GLB의 건물 ID를 맞춰 본체의 재질 이름, 정점 속성, UV와 인덱스를 비교했다. 남은 87개 모두에 외벽 렌더링 데이터가 바뀌었고, 먼저 작업한 36개의 본체는 비교 항목이 일치한다. [전후 비교](asset-validation/campus-map-geometry/street-before-after.jpg) · [87개 전체 보기](asset-validation/campus-map-geometry/street-catalog.jpg) · [건물별 GLB 비교](asset-validation/campus-map-geometry/street-core-comparison.json)

| 외벽 판단 근거 | 건물 수 | 반영 범위 |
| --- | ---: | --- |
| 개별 건물의 로드뷰 | 32 | 촬영 방향에서 확인된 벽·창·출입구의 색과 재질 |
| 지상 사진 | 16 | 학교 사진 DB와 개관 사진 등으로 확인한 촬영 당시의 외관 |
| 기존 지상 관찰 기록 | 11 | 기존 사이버투어 등에서 판독한 면의 외장 |
| 일부만 보이는 지상 시점 | 13 | 노출된 부분에서 확인한 특성을 가린 면에 연장 |
| 개별 외벽 확인이 어려운 곳 | 15 | 건물 용도와 주변 동을 참고해 추정한 재질 |

정문 안내시설과 화장실은 단층 외벽 위에 둥근 금속 덮개를 함께 얹고 차도 쪽 끝에 적색 원형 테두리를 붙였다. 영선관은 주차장 쪽에서 확인한 단층 적벽돌과 얇은 처마 비례에 맞춰 이전 기본 높이 12m를 약 3.85m로 조정했다. 온실 4동에는 아치형·박공형 지붕과 밝은 골조를 적용했다. 정확한 온실별 단면과 연동 수는 추정이다. [정문 로드뷰](https://map.kakao.com/link/roadview/35.88522,128.61469) · [건물별 촬영 방향·날짜·재질 설정](../assets/reference/campus-street-facades.json)

창고와 실습동에는 골판·소창·상부 채광창을, 강의동에는 밝은 석판과 타일 줄눈 또는 벽돌 쌓기를 적용했다. 새 색·거칠기 텍스처는 직접 제작했다. 2차 작업 당시 교양과정동의 외관은 추정으로 표시했다. 위의 재조사 결과에 따라 현행 화면에서 제외하고 역사 ID를 보관했다.

## 첫 작업에서 지상 사진으로 확인한 외벽

원본 사진의 픽셀 대신 사진에서 보이는 외장 재질, 줄눈, 색 대비를 재현한 타일과 유리 재질을 제작했다. 사진 조명과 촬영 시기에 따라 색이 달라지므로 색상값과 치수는 근사다. 사진에서 가려진 면의 패턴도 근사 표현을 사용했다. 14개 모델별 외벽 출처와 적용 재질을 확인할 수 있다. [사진과 재질 설정](../assets/reference/campus-ground-facades.json)

| 건물 | 반영한 외관 |
| --- | --- |
| IT5호관 | 웜그레이 출입부 패널과 줄눈, 황갈색 패널·차콜 루버의 대비. 단독 모델의 외벽에도 이 재질 구분을 적용했다. [출입부 사진](https://gemgems.tistory.com/283) · [대학 사이버투어](https://home.knu.ac.kr/HOME/knuprmap2/index.html?s=pano11456) |
| 우당교육관 | 적갈색 벽돌 줄눈과 밝은 수평 띠. [경북대 사진 DB 우당교육관](https://photo.knu.ac.kr/www/selectPhotoInfoWebView.do?ctgryNo=3&key=839&pageUnit=12&photoInfoNo=6537&photoNo=30532) |
| 누리관 | 크림·갈색 패널과 기존 청록색 코너. [경북대 생활관 누리관 사진](https://dorm.knu.ac.kr/img/sub/dorm/dorm9_1.jpg) |
| 간호대학·농생대 4호관 | 간호대 신축동의 베이지 외장, 청회색 유리와 갈색 띠. 농생대 4호관의 회색 패널과 어두운 출입부. [간호대 신축동 사진](https://www.imaeil.com/page/view/2025090110541051698) · [농생대 4호관 입구 사진](https://ak-d.tripcdn.com/images/1n909224x8u60uzspB9AB_R5.png_.webp) |
| 본관·글로벌플라자 | 본관의 석재 열주와 줄눈, 글로벌플라자의 푸른 유리와 층간 패널. [본관 사진](https://photo.knu.ac.kr/www/selectPhotoInfoWebView.do?ctgryNo=3&key=839&pageUnit=12&photoInfoNo=14206) · [글로벌플라자 사진](https://photo.knu.ac.kr/www/selectPhotoInfoWebView.do?ctgryNo=1&key=162&pageUnit=24&photoInfoNo=14199&photoNo=54437) |

## 편집 원본과 재생성

- 캠퍼스 [Blender 원본](../assets/source/knu-campus-map-geometry.blend)과 [지도 GLB](../web/public/assets/campus/knu-campus-map-geometry.glb)
- IT5호관 [Blender 원본](../assets/source/campus-v71-123/knu-it5-practice-v1.blend)과 [파편 및 충돌 매니페스트](../web/public/assets/buildings/knu-it5-practice-v1/manifest.json)

편집 원본 재생성에는 Blender 5.2.3과 프로젝트 빌드 도구가 불러오는 `blender-asset-qa`의 `qa_check.py`, `review_shots.py`가 필요하다. 빌드 도구는 사용자 홈의 `.codex/skills/blender-asset-qa/scripts`에서 두 모듈을 읽는다. 단독 모델 재질을 만드는 Python 환경에는 NumPy와 Pillow가 필요하다.

```powershell
blender -b assets/source/knu-campus-v71-123-group2-r1.blend --python-exit-code 1 -P tools/build_campus_map_geometry.py
blender -b assets/source/knu-campus-map-geometry.blend --python-exit-code 1 -P tools/build_practice_packages.py -- --building it5
python tools/detail_practice_materials.py --building knu-it5-practice-v1 --export-dir data/local/practice-packages/it5
npm run validate:enhancements
npx playwright test campus-map-review.spec.js building-practice.spec.js fracture.spec.js fracture-regressions.spec.js
```

실제 휴대폰과 AR 무대에서 변경된 외벽의 조명·시인성과 장시간 성능은 미검증이다. IT5호관 외의 파괴 패키지는 각 패키지에 기록된 개별 형상을 사용한다.

## 1·2차 작업 당시 검증 결과

- Blender 5.2.3에서 새 형상이 있는 20개 건물군의 폐합·공면 겹침·부착을 확인했다. GLB를 다시 가져와 123개 건물 ID와 경계를 원본과 대조했다. 도시 좌표로 보관하는 모델의 바닥은 지형 상대 표고를 사용한다. [Blender 검증](asset-validation/campus-map-geometry/blender-qa.json)
- GLB 199개 형식 검사에서 오류가 없었다. 이번 합본에서 정보화본부의 기존 탄젠트 자동 생성 경고 1건이 남았다. IT5호관 정상·파편 모델은 오류와 경고가 없었다. 분할한 64개 파편 부피의 상대 오차는 약 \(1.3\times10^{-8}\)이다. 중정 내부 표본 75점은 충돌체 밖에 있었고 벽체 표본 3점은 충돌체 안에 있었다. [GLB 검사](asset-validation/campus-map-geometry/gltf-validation.json)
- 후속 작업의 새 메시 8개에서 폐합 검수 오류 0건, 지지면 접촉을 확인했다. 지형·벽·지붕 높이에 놓인 부품 8개의 원점 평면 경고를 검토했다. GLB 재가져오기에서 123개 본체 경계 오차는 0m였고 외장 이미지 116개를 편집 파일에 내장했다. [후속 Blender 검증](asset-validation/campus-map-geometry/street-qa.json)
- 브라우저 9건에서 8개 구역의 건물 표시, 전체 지도 복귀, 모바일 화면과 키보드 파괴·복원을 확인했다. Python 검사 11건과 Node 검사 17건을 통과했다. 기존 무대 축척 0.0629757266484059에서 IT5호관의 새 높이를 적용했다.
