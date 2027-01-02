# ⚡ 실시간 설정 `live-config.json` — 앱 심사 없이 광고·공지·밸런스 바꾸기 (v4.2.0)

`계단오르레이`는 켜질 때 **`https://ray-ad-stairs.github.io/live-config.json`** 하나를 읽어
광고 계단·공지·밸런스·업데이트 안내를 적용합니다. **값(JSON 데이터)만 원격으로 바뀌고, 코드는 절대 원격에서 받지 않습니다.**
(Google Play 정책: 실행 코드 다운로드 금지 — 그래서 JSON만, 그리고 받은 값은 전부 검증·범위 제한 후 사용)

| | |
| --- | --- |
| 파일 | `projects/ray-ad-stairs-web/live-config.json` (= 라이브 `https://ray-ad-stairs.github.io/live-config.json`) |
| 읽는 곳 | **웹 v4.2.0+**, **안드로이드 앱 v4.2.0+** (2027-01-01 현재 Play에 올라간 `4.1.3`은 이 파일을 읽지 않음 → v4.2.0 `.aab`부터) |
| 캐시 | GitHub Pages CDN `max-age=600` → 클라이언트가 `?t=지금시각`으로 매번 새로 요청 (캐시 우회) |
| 타임아웃 | 2.5초 — 늦으면 무시하고 **내장 기본값 / 마지막 성공 캐시**로 그대로 플레이 |
| 캐시 저장 | `localStorage.ray_live_config_v1` (마지막 성공본), `ray_live_notice_seen`(닫은 공지 id), `ray_live_update_seen`(나중에 누른 버전) |

---

## 1. 1분 반영 절차 (광고·공지 바꿀 때)

1. `projects/ray-ad-stairs-web/live-config.json` 을 연다.
2. 바꿀 값만 고친다 (아래 표·예시 참고). `updatedAt`도 같이 바꾸면 언제 바꿨는지 보인다.
3. 커밋 → `main`에 푸시 (GitHub Pages 빌드 30~60초).
   ```bash
   cd projects/ray-ad-stairs-web
   git add live-config.json && git commit -m "live-config: 30F 광고주 교체" && git push origin main
   ```
4. **다음 실행(새로고침·앱 다시 열기)부터** 반영. 이미 켜 둔 화면은 앱을 백그라운드에서 다시 열 때(포그라운드 복귀) 30초 간격으로 한 번 더 확인.
5. 확인: `curl -s "https://ray-ad-stairs.github.io/live-config.json?t=$(date +%s)" | head -5`

> 잘못 쓴 JSON·범위 밖 숫자·이상한 URL은 **그 항목만 무시**되고 게임은 기본값으로 계속 돈다. `schema`가 1이 아니면 파일 전체를 무시한다.

## 2. 심사 없이(JSON만으로) 1분 안에 바뀌는 것

| 항목 | JSON 경로 | 내용 | 노출 위치 |
| --- | --- | --- | --- |
| **광고 계단** | `adStairs.overrides[]` | 층별 브랜드명·티어·가격(ko/en), 색(`color`/`fg`), 아이콘, 빈 칸(`empty`), **숨김**(`visible:false`), **노출 기간**(`startAt`/`endAt`), **이동 URL**(`url`), 새 층 추가 | 계단 광고판·전광판·게임오버 배지·광고판 모달 목록 |
| **회전 광고** | `adStairs.rotating` | 7의 배수 층에 번갈아 뜨는 샘플 광고(ko/en 각 최대 6개) | 계단 |
| **스폰서 카피** | `sponsor` | 게임오버 배너 문구, 상단 전광판(`ticker`)·배지, 10/20/30/50/100층 돌파 슬라이드(head/bonus/tag), 기록카드 워터마크*, `id`(GA4) | 배너·전광판·돌파 슬라이드 |
| **상단 공지/이벤트 띠** | `notice` | `enabled:true` + `ko`/`en` 문구, 배경/글자색(`bg`/`fg`), 기간(`startAt`~`endAt`), 닫기 허용(`dismissible`), `id`(바뀌면 다시 보임), `url`(웹만 열림) | 화면 맨 위 띠 (플레이 중엔 숨김, 시작/게임오버 화면에 표시) |
| **점검 안내** | `maintenance` | `enabled:true` + 문구 → 전체 화면 점검 게이트(닫기 불가). 기간 지정 가능 | 전체 화면 |
| **업데이트 안내/강제** | `update` | `latestVersion`보다 낮으면 "새 버전" 팝업, `minVersion`보다 낮거나 `forceUpdate:true`면 닫을 수 없는 강제 팝업. `ko`/`en` 문구, `url`(기본: 플레이스토어) | 전체 화면 팝업 |
| **밸런스 숫자** | `balance` | 방어막 등장 간격 `shieldGapMin`(4~24)·`shieldGapMax`(4~30), 아이템 최소 층 `itemMinFloor`(1~10), 광고 체험 시간 `adDemoDuration`(5~30초) — **범위 밖은 자동 절단** | 게임 규칙 |
| **방어막·부활 문구** | `texts` | 부활 버튼 라벨/태그(`reviveLabel`,`reviveTag`,`iapReviveLabel`,`iapReviveTag`), 토스트(`iapReviveSoon`,`toastShieldGet`,`toastShieldSave`,`toastShieldStack`) — **평문만** | 버튼·토스트 |
| **광고 입점 결제 링크** | `checkout` | `ko`/`en` https 주소 → 페이지 안 입점 버튼들의 링크 교체 **(웹만 — 안드로이드 앱에서는 무시)** | 광고판 모달·게임오버 |

\* `sponsor.watermark`(기록카드 워터마크)는 안드로이드 앱에서만 번들에 들어간 정책 안전 문구를 유지한다(원격 값 무시).

### 지금은 JSON으로 못 바꾸는 것 = **새 `.aab`(앱 업데이트) 필요**
- 새 화면·새 기능·새 버튼, 게임 로직(계단 생성 규칙·점프·에너지 감소량 등), 새 GA4 이벤트 이름, 이미지·사운드 교체
- AdMob 보상형 광고·Play Billing 실제 연동(현재 `ADMOB_HOOK_POINT` / `IAP_HOOK_POINT` 주석 자리), 결제 상품 가격/ID
- 안드로이드 앱에서의 결제 링크 노출(Play 결제 정책상 앱 번들에서는 의도적으로 링크를 제거 — 웹에서만 동작)
- v4.1.3 이하 앱은 이 파일 자체를 읽지 못함 → **v4.2.0 `.aab`가 첫 적용 버전**

## 3. 안전장치 (게임이 스스로 지키는 것)

- **코드 실행 금지**: 원격에서 받는 건 JSON뿐. `eval`/`new Function`/스크립트 주입 없음.
- **문자열은 전부 `textContent`로만 표시** — JSON에 `<script>`, `<img onerror>`를 넣어도 글자 그대로 보이고 실행되지 않음. 부활 버튼만 예외적으로 `<span class="mini-tag">` 구조를 만드는데, 이것도 `createElement`/`textContent`로 조립 (원격 문자열은 `innerHTML`에 들어가지 않음).
- **URL**: `https://`만 통과(최대 300자, 사용자명·비밀번호 포함 금지). `javascript:`, `http:` 등은 무시.
- **색상**: `#rgb/#rrggbb/#rrggbbaa`만.
- **숫자**: 항목별 범위로 클램핑(위 표). `shieldGapMax < shieldGapMin`이면 max를 min으로 맞춤.
- **길이 제한**: 문구 90~240자, 광고 문구 14자(계단 표기 한도), 오버라이드 최대 60개, 회전 광고 각 6개, JSON 64KB 상한.
- **기간**: `startAt`/`endAt`은 ISO-8601 (`2027-01-15T00:00:00+09:00`), 빈 값이면 기간 제한 없음. 기간이 지나면 그 항목은 기본값으로 돌아감.
- **실패 시 폴백**: 404·오프라인·2.5초 타임아웃·깨진 JSON·`schema` 불일치 → 내장 기본값(이전과 동일한 게임) + `localStorage` 캐시(있으면)로 동작. 게임 시작을 막지 않음.
- **안드로이드 앱 가드**(`window.RayAndroid` 존재 시): `checkout` 링크 교체·공지 `url`·광고 `url` 버튼·워터마크 원격값 **전부 무시**. 업데이트 팝업의 버튼만 예외(플레이스토어로 이동).

## 4. 자주 쓰는 예시

### (1) 30층 광고주가 바뀌었을 때 — 30초면 끝
`adStairs.overrides`에서 `"floor": 30` 항목만 고친다 (없는 항목은 기본값 유지).
```json
{ "floor": 30, "color": "#0f766e", "icon": "🐟",
  "ko": ["평택 수산시장", "30층 랜드마크", "7만 원/월"],
  "en": ["Pyeongtaek Fish Market", "30F Landmark", "$59/mo"],
  "url": "https://example.com", "startAt": "2027-02-01T00:00:00+09:00", "endAt": "2027-03-01T00:00:00+09:00" }
```
- 기간이 끝나면 자동으로 원래 문구로 돌아간다. `"visible": false`면 그 층 광고가 사라진다.
- `url`을 넣으면 광고판 목록에 "↗ 보기" 버튼이 생긴다(웹만).

### (2) 새해 이벤트 공지 띄우기
```json
"notice": { "enabled": true, "id": "newyear-2027",
  "ko": "🎉 새해 이벤트: 100층 돌파하면 왕관 배지!",
  "en": "🎉 New Year: clear 100F for a crown badge!",
  "bg": "#ffe066", "fg": "#4a3200", "url": "", "startAt": "", "endAt": "2027-01-31T23:59:59+09:00", "dismissible": true }
```
- `id`를 바꾸면 이미 닫은 사람에게도 다시 보인다. 끄려면 `"enabled": false`.

### (3) 점검 공지 / 긴급 공지
```json
"maintenance": { "enabled": true, "ko": "점검 중이에요.\n곧 다시 열어요!", "en": "Quick maintenance.", "startAt": "2027-01-10T03:00:00+09:00", "endAt": "2027-01-10T04:00:00+09:00" }
```
### (4) 새 버전 강제 업데이트
```json
"update": { "latestVersion": "4.3.0", "minVersion": "4.2.0", "forceUpdate": false, "ko": "새 버전이 나왔어요!", "en": "A new version is out!", "url": "https://play.google.com/store/apps/details?id=com.rayadstairs.game" }
```
- `minVersion` 미만이면 `forceUpdate`와 무관하게 강제. `forceUpdate:true` + `latestVersion`보다 낮으면 강제.
- 한 번 "나중에"를 누른 버전은 다시 묻지 않는다 (`ray_live_update_seen`).

## 5. 검증 (바꾼 뒤 한 번)

```bash
# 1) JSON 문법
python3 -c "import json;json.load(open('projects/ray-ad-stairs-web/live-config.json'));print('json ok')"
# 2) 실제 브라우저 검증 (139개 체크: 기본값·오버라이드·XSS·클램핑·타임아웃·캐시·업데이트/점검 게이트·안드로이드 번들·미니앱)
PLAYWRIGHT_BROWSERS_PATH=<브라우저경로> python3 projects/ray-ad-stairs-web/tools/verify-live-config.py
```

## 6. 스키마 요약 (schema 1)

```jsonc
{
  "schema": 1,
  "updatedAt": "ISO 시간",
  "notice":      { "enabled": false, "id": "", "ko": "", "en": "", "bg": "#ffe066", "fg": "#4a3200", "url": "", "startAt": "", "endAt": "", "dismissible": true },
  "maintenance": { "enabled": false, "ko": "", "en": "", "startAt": "", "endAt": "" },
  "update":      { "latestVersion": "4.2.0", "minVersion": "4.2.0", "forceUpdate": false, "ko": "", "en": "", "url": "" },
  "sponsor":     { "id": "", "badge": "", "ko": { "label": "", "sub": "", "ticker": "", "watermark": "", "milestones": { "10": { "icon": "", "head": "", "bonus": "", "tag": "" }, "...": {} } }, "en": { } },
  "adStairs":    { "overrides": [ { "floor": 1, "color": "#rrggbb", "fg": "#rrggbb", "icon": "🐾", "empty": false, "visible": true, "ko": ["문구", "티어", "가격"], "en": ["text", "tier", "price"], "url": "", "startAt": "", "endAt": "" } ],
                   "rotating": { "ko": [ { "text": "", "icon": "", "color": "", "fg": "" } ], "en": [] } },
  "checkout":    { "ko": "https://...", "en": "https://..." },
  "balance":     { "shieldGapMin": 8, "shieldGapMax": 12, "itemMinFloor": 3, "adDemoDuration": 10 },
  "texts":       { "ko": { "reviveLabel": "", "reviveTag": "", "iapReviveLabel": "", "iapReviveTag": "", "iapReviveSoon": "", "toastShieldGet": "", "toastShieldSave": "", "toastShieldStack": "" }, "en": { } }
}
```
- `_guide`처럼 모르는 키는 무시된다.
- `adStairs.overrides`의 `ko`/`en` 배열은 `[문구, 티어, 가격]` 3칸이며, **빈 문자열/생략한 칸은 기본값 유지**.
- 기본 광고 계단 12칸(1·2·5·8·10·15·20·25·30·40·50·100층)은 `index.html`의 `DEFAULT_AD_DEFS`에 내장되어 있고, `live-config.json`의 같은 층 항목이 덮어쓴다.
