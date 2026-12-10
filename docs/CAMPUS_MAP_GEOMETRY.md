# 대구캠퍼스 건물 형상과 외벽 재질

2026-12-10, 기존 캠퍼스의 8개 구역에 등록된 123개 건물을 다시 대조했다. 건물 식별은 공식 캠퍼스 지도, 평면은 OpenStreetMap과 기존 VWorld 계열 윤곽, 높이는 식별 가능한 건축물대장 표제부, 외벽 색과 마감은 지상 사진을 기준으로 삼았다. [공식 지도](https://en.knu.ac.kr/intro/map04.htm) · [건축HUB 표제부](https://www.hub.go.kr/portal/opn/tyb/idx-bdrg-ttlldr.do) · [자료 이용 조건](../web/public/assets/campus/README.md)

[건물 파괴 실험실](http://127.0.0.1:8765/monitor/fracture/)의 **캠퍼스 지형** 탭에서 새 합본을 보고 구역을 선택할 수 있다. **건물 파괴 → IT5호관**을 고르면 중정과 동별 단차를 적용한 단독 모델로 파괴와 복원을 시험할 수 있다.

[첫 36개 중 대표 사례](asset-validation/campus-map-geometry/before-after.jpg) · [게임의 전체 캠퍼스 화면](asset-validation/campus-map-geometry/overview.jpg)

## 건물 확인과 변경 범위

- OSM 건물 94개의 way와 좌표를 다시 조회해 기존 스냅샷과 일치함을 확인했다. GLB로 내보낸 모델의 편집 원본과 대조한 뒤 건물 본체를 평면에 투영해 OSM 면적 교집합을 구했다. 평균 IoU는 0.9990, 최솟값은 0.9536이다. 투영값은 기초 윤곽 근사이며 부속 마감과 중정 깊이는 지표에 포함되지 않는다. VWorld 기반 29개는 기존 윤곽을 따랐다. [윤곽 대조](asset-validation/campus-map-geometry/footprint-comparison.json)
- 건축물대장과 대조해 16개 모델의 건물군 높이를 조정했다. 과거 공대 10·11호관과 현재 IT1·IT3의 대응은 대학 사진 설명으로 확인했다. 누리관 동·서동에는 같은 등록 높이를 적용했다. 3곳에서는 대장의 지상층수에 맞춰 기존 근사 창 배열도 다시 만들었다. [높이 근거](../assets/reference/campus-map-height-review.json)
- 항공사진의 지붕 구조를 판독해 16개 건물의 옥상 돌출부나 곡면 지붕 등을 보완했다. 북쪽 온실의 아치형 지붕, 인문대학 옥상의 중앙 구조와 작은 양측 설비 등이 포함된다. 지상 재질과 색상은 아래의 지상 사진을 기준으로 해석했다.
- IT5호관은 대학의 개관 자료와 기존 외관 기록을 함께 대조했다. 정적 모델에는 중정을 열고, 단독 연습 모델에는 낮은 북쪽 동과 높은 남쪽 동을 함께 넣었다. 파편 64개는 중정 경계에서 먼저 분할해 볼록 충돌체가 빈 공간을 덮는 문제를 줄였다. [IT융복합관 개관 자료](https://www.knu.ac.kr/wbbs/wbbs/bbs/btin/viewBtin.action?bbs_cde=28&btin.appl_no=000000&btin.bbs_cde=28&btin.doc_no=1317256&btin.note_div=row&btin.page=15&btin.search_text=&btin.search_type=&menu_idx=202&popupDeco=false)
- 첫 작업에서 36곳, 후속 작업에서 나머지 87곳을 수정해 8개 구역의 등록 건물 123곳에 모두 반영했다. [123개 건물별 기록](asset-validation/campus-map-geometry/coverage.json)

## 추가로 수정한 87개 건물

직전 GLB와 새 GLB의 건물 ID를 맞춰 본체의 재질 이름, 정점 속성, UV와 인덱스를 비교했다. 남은 87개 모두에 외벽 렌더링 데이터가 바뀌었고, 먼저 작업한 36개의 본체는 비교 항목이 일치한다. [전후 비교](asset-validation/campus-map-geometry/street-before-after.jpg) · [87개 전체 보기](asset-validation/campus-map-geometry/street-catalog.jpg) · [건물별 GLB 비교](asset-validation/campus-map-geometry/street-core-comparison.json)

| 외벽 판단 근거 | 건물 수 | 반영 범위 |
| --- | ---: | --- |
| 개별 건물의 로드뷰 | 32 | 촬영 방향에서 확인된 벽·창·출입구의 색과 재질 |
| 지상 사진 | 16 | 학교 사진 DB와 개관 사진 등으로 확인한 촬영 당시의 외관 |
| 기존 지상 관찰 기록 | 11 | 기존 사이버투어 등에서 판독한 면의 외장 |
| 일부만 보이는 지상 시점 | 13 | 노출된 부분에서 확인한 특성을 가린 면에 연장 |
| 개별 외벽 확인이 어려운 곳 | 15 | 건물 용도와 주변 동을 참고해 추정한 재질 |

정문 안내시설과 화장실은 단층 외벽 위에 둥근 금속 덮개를 함께 얹고 차도 쪽 끝에 적색 원형 테두리를 붙였다. 영선관은 주차장 쪽에서 확인한 단층 적벽돌과 얇은 처마 비례에 맞춰 이전 기본 높이 12m를 약 3.85m로 조정했다. 온실 4동에는 아치형·박공형 지붕과 밝은 골조를 적용했다. 정확한 온실별 단면과 연동 수는 추정이다. [정문 로드뷰](https://map.kakao.com/link/roadview/35.88522,128.61469) · [건물별 촬영 방향·날짜·재질 설정](../assets/reference/campus-street-facades.json)

창고와 실습동에는 골판·소창·상부 채광창을, 강의동에는 밝은 석판과 타일 줄눈 또는 벽돌 쌓기를 적용했다. 새 색·거칠기 텍스처는 직접 제작했다. 교양과정동은 2025년 시점에 공터가 보여 현존 여부가 불분명하다. 해당 ID와 기존 지도 윤곽을 유지하고 외관은 추정으로 표시했다.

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

```powershell
blender -b assets/source/knu-campus-v71-123-group2-r1.blend --python-exit-code 1 -P tools/build_campus_map_geometry.py
blender -b assets/source/knu-campus-map-geometry.blend --python-exit-code 1 -P tools/build_practice_packages.py -- --building it5
python tools/detail_practice_materials.py --building knu-it5-practice-v1 --export-dir data/local/practice-packages/it5
npm run validate:enhancements
npx playwright test campus-map-review.spec.js building-practice.spec.js fracture.spec.js
```

실제 휴대폰과 AR 무대에서 변경된 외벽의 조명·시인성과 장시간 성능은 미검증이다. IT5호관 외의 파괴 패키지는 각 패키지에 기록된 개별 형상을 사용한다.

## 검증 결과

- Blender 5.2.3에서 새 형상이 있는 20개 건물군의 폐합·공면 겹침·부착을 확인했다. GLB를 다시 가져와 123개 건물 ID와 경계를 원본과 대조했다. 도시 좌표로 보관하는 모델의 바닥은 지형 상대 표고를 사용한다. [Blender 검증](asset-validation/campus-map-geometry/blender-qa.json)
- GLB 199개 형식 검사에서 오류가 없었다. 이번 합본에서 정보화본부의 기존 탄젠트 자동 생성 경고 1건이 남았다. IT5호관 정상·파편 모델은 오류와 경고가 없었다. 분할한 64개 파편 부피의 상대 오차는 약 \(1.3\times10^{-8}\)이다. 중정 내부 표본 75점은 충돌체 밖에 있었고 벽체 표본 3점은 충돌체 안에 있었다. [GLB 검사](asset-validation/campus-map-geometry/gltf-validation.json)
- 후속 작업의 새 메시 8개에서 폐합 검수 오류 0건, 지지면 접촉을 확인했다. 지형·벽·지붕 높이에 놓인 부품 8개의 원점 평면 경고를 검토했다. GLB 재가져오기에서 123개 본체 경계 오차는 0m였고 외장 이미지 116개를 편집 파일에 내장했다. [후속 Blender 검증](asset-validation/campus-map-geometry/street-qa.json)
- 브라우저 9건에서 8개 구역의 건물 표시, 전체 지도 복귀, 모바일 화면과 키보드 파괴·복원을 확인했다. Python 검사 11건과 Node 검사 17건을 통과했다. 기존 무대 축척 0.0629757266484059에서 IT5호관의 새 높이를 적용했다.
