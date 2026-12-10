# 경북대학교 대구캠퍼스 모델 v10~v13

2026-11-02 지도 대조: [v13 GLB](knu-campus-v13.glb)·[v13 편집 원본](../../../../assets/source/knu-campus-v13.blend)은 주요 6개 건물의 단차·후퇴부·입구·지붕을 공식 지도·건물 사진·공개 지도와 비교해 보완했다. [변경·출처·추정 범위](../../../../docs/CAMPUS_MAP_REVIEW.md)를 따른다. 신규 측량 결과가 아니며 이전 버전은 보존한다.

2026-11-02 고도화: [v12 GLB](knu-campus-v12.glb)와 [v12 편집 원본](../../../../assets/source/knu-campus-v12.blend)은 건물 123개 옥상 모서리·벽/지붕/유리 재질을 보완했다. 원래 지형·윤곽·높이와 v11의 접지를 유지한다. [추가 제작·검증](../../../../docs/BUILDING_ENHANCEMENTS.md)을 참고한다.

2026-11-02 추가: [v11 GLB](knu-campus-v11.glb)와 [v11 편집 원본](../../../../assets/source/knu-campus-v11.blend)은 기존 표고·건물 치수를 유지하면서 접합을 보완한 버전이다. 건물 하단 123개, 도로·녹지 1,999개 표면과 수목 170그루의 접지를 갱신했다. 지형은 외곽이 열린 정적 표면이다. [제작·검증·한계](../../../../docs/ASSET_PIPELINE.md)를 따른다. 원래 v10과 아래 출처 설명은 보존한다.

- 실행·공유용: [knu-campus-v10.glb](./knu-campus-v10.glb) (약 19.6MB).
- Blender 5.2.3 편집 원본: [knu-campus-v10.blend](../../../../assets/source/knu-campus-v10.blend) (약 5.6MB). 원본 파일은 이번 요청으로 `assets/source`에 명시적으로 포함했다.
- 작성: 이동수 담당 에셋 작업 / Codex. 2026-10-30.

## 범위와 사용

캠퍼스 윤곽, 건물 123개 윤곽, 도로, 일부 수목과 운동시설을 표현한 실험용 시안이다. Blender 원본은 X 동쪽·Y 북쪽·Z 위쪽, GLB는 X 동쪽·Y 위쪽·Z 남쪽이며 1 단위는 1m다. 원점의 위경도는 경도 128.61035, 위도 35.8903이다. 지형 높이는 이 원점의 표고를 기준으로 한 상대 높이다.

건축물대장 높이와 비교 가능한 건물 40개는 모델 최상단을 대장 높이에 근사하도록 수직 비율을 조정했다. 나머지 높이, 평면 치수, 외관·창, 수목의 위치와 크기, 도로의 세부 경사, 건물 기초, 시설의 평탄면은 실측·전수 검증하지 않았다. 본관 윤곽 면적은 대장 건축면적과 차이가 커 추가 확인이 필요하다. 약 30m 간격의 표고자료를 보간한 것으로 도로 턱·계단·기초 높이까지 정확히 나타내지 못한다.

이 에셋은 실제 게임의 단일 건물·충돌체·파편·AR 정합을 확인한 결과물이 아니다. 게임 로드, 실기기 성능 및 물리 충돌은 미검증이다. GLB는 Blender 파일 → 가져오기 → glTF 2.0으로 열 수 있다.

## 자료 출처와 이용 조건

- 표고: Neal, J., Hawker, L. 외, [FABDEM V1-2](https://doi.org/10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn), University of Bristol, 2023. 원본을 캠퍼스 범위에 맞춰 보간하고 체육시설을 임시 평탄화했다. **[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): 비상업적 이용, 출처 표시, 동일조건 공유. 상업적 이용은 별도 허락이 필요하다.**
- 건물·도로 등의 지도 데이터: © [OpenStreetMap 기여자](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). [원본 범위](https://api.openstreetmap.org/api/0.6/map?bbox=128.6034,35.8845,128.6173,35.8963).
- 일부 추가 윤곽과 지붕 대표색: 국토교통부 디지털트윈국토(브이월드) 건물통합정보·항공영상, 공공누리 제1유형(출처표시). [SMASH KNU 데이터와 출처 설명](https://github.com/Hong-Iron/SMASH-KNU#데이터와-출처)을 참고했으며 게임 코드·화면이나 항공영상 자체는 포함하지 않았다.
- 건물 높이: [국토교통부 건축HUB 건축물대장 표제부](https://www.hub.go.kr/portal/opn/tyb/idx-bdrg-ttlldr.do), 산격동 1370-1, 화면상 2026년 9월 기준. 모델 최상단에 대응한다고 가정해 적용했다.
- 네이버 지도 위성화면과 사용자 제공 사진은 육안 참고에만 사용했다. 원본 영상·사진은 모델에 포함하지 않았다.

## 확인 결과

Blender 5.2.3에서 장면 및 표본 메시를 확인했다. 40개 높이 보정 그룹과 123개 건물 윤곽을 검사하고 GLB를 다시 가져왔으며, Khronos glTF Validator에서 오류·경고 0건이었다. 지형·건물의 최저 높이 및 일부 기존 미적용 배율 경고는 상대 지형과 기존 배율에 따른 것으로 별도 확인했다.

## 게임의 v71 누적 합본

현재 기본 게임 지도는 [대구캠퍼스 지도 대조판](knu-campus-map-geometry.glb)이다. [편집 원본](../../../../assets/source/knu-campus-map-geometry.blend)과 [대조·제작·검증 기록](../../../../docs/CAMPUS_MAP_GEOMETRY.md)을 함께 관리한다. 123개 모델 ID와 파편 패키지의 기반은 [v71 누적 합본](knu-campus-v71-123-group2-r1.glb)과 [누적 모델 문서](../../../../docs/CAMPUS_V71_123.md)에서 확인할 수 있다.
