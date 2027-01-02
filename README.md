# Ray's Ad Stairs · 계단오르레이

> **Jump & Own a Billboard Stair!**
> 달려라레이 공식 미니게임 v2.1 (한국어 / English) — 정적 웹 프로덕션 패키지

레이(말티푸)와 14살 레용이와 함께 끝없이 이어지는 **광고판 계단**을 오르는 캐주얼 미니게임입니다.
계단 한 칸 한 칸이 실제 광고판이며, 고도가 올라갈수록 낮 하늘 → 노을 → 황혼 도시 → 별밤·오로라로 하늘이 바뀝니다.

A casual mini-game where you climb infinite billboard stairs with **Ray** (a 3-year-old Maltipoo) and **Reyong** (her 14-year-old big brother). Every stair is a real ad slot, and the sky shifts from daylight to sunset, twilight city, and starry aurora as you climb. Fully bilingual (KR/EN), zero external network requests — one HTML file + 5 local assets.

---

## 📦 패키지 구성 / Package contents

| 파일 | 설명 |
| --- | --- |
| `index.html` | 게임 전체 (HTML + CSS + JS 인라인, 외부 로드 0건) |
| `ray_idle.png` | 레이 기본 스프라이트 |
| `ray_jump.png` | 레이 점프 스프라이트 |
| `ray_happy.png` | 레이 클리어/기록 카드 스프라이트 |
| `reyong_cheer.png` | 레용이 응원 스프라이트 |
| `og-image.png` | 링크 공유 미리보기 썸네일 (1200×630) |
| `.nojekyll` | GitHub Pages에서 Jekyll 처리 없이 그대로 서빙 |
| `live-config.json` | **v4.2.0 실시간 설정** — 앱 심사 없이 광고 계단·공지·밸런스·업데이트 안내를 바꾸는 JSON 데이터 |
| `LIVE-CONFIG.md` | 실시간 설정 사용법 (1분 반영 절차 · 즉시 반영 범위 vs 새 `.aab` 필요 범위) |
| `tools/verify-live-config.py` | 브라우저 검증 스크립트 (136체크: 기본값·오버라이드·XSS·클랩핑·타임아웃·캐시·게이트·안드로이드 번들·미니앱) |
| `README.md` | 이 문서 |

- `localStorage` 키: `ray_stairs_best`, `ray_stairs_muted`, `ray_stairs_custom_ad_floor`, `ray_stairs_custom_ad_text`, `ray_stairs_custom_ad_color`, `ray_stairs_custom_ad_tag`, `ray_ad_stairs_*` (랭킹), `ray_live_config_v1` (실시간 설정 마지막 성공본) · `ray_live_notice_seen` · `ray_live_update_seen`
- v2.1 기준 외부 요청 0건이었으나, v4.x부터 GA4(`G-984J1639LF`) · Firebase Realtime Database 랭킹 · geojs.io 국가 코드 조회 · **`live-config.json`(v4.2.0)** 를 사용합니다 (모두 `privacy.html`에 기재).

---

## ⚡ v4.2.0 — 실시간 설정(Remote Config)으로 심사 없는 업데이트

- 게임은 시작할 때 `https://ray-ad-stairs.github.io/live-config.json` 을 읽어 (2.5초 타임아웃, `?t=` 캐시버스트) **광고 계단 · 스폰서 카피 · 공지 띠 · 점검/업데이트 팝업 · 밸런스 숫자 · 방어막/부활 문구 · 결제 링크(웹만)** 를 적용합니다.
- 원격에서 받는 것은 **JSON 데이터뿐** (코드 다운로드·실행 없음). 모든 문자열은 `textContent`로만 출력, URL은 `https://`만, 숫자는 범위로 클램핑.
- 실패(오프라인·404·타임아웃·깨진 JSON·`schema` 불일치) 시 **내장 기본값 + `localStorage` 마지막 성공 캐시**로 이전과 똑같이 동작합니다.
- 안드로이드 `.aab` 번들(`window.RayAndroid`)에서는 결제/외부 링크 교체를 하지 않습니다(Play 결제 정책).
- 사용법·스키마·예시: **[`LIVE-CONFIG.md`](LIVE-CONFIG.md)**

---

## 💰 광고 계단 입점 구조 / Ad Stair Sponsorship

계단의 각 층이 광고판입니다. 플레이어가 그 층을 밟고 오를 때마다 광고가 노출됩니다.
광고주는 자기 층(또는 랜드마크)의 문구·태그·컬러를 넣을 수 있고, 게임 안 "광고판 보드(Ads)"에서 입점 현황을 확인할 수 있습니다.

| 티어 / Tier | 위치 / Placement | 가격 (KRW) | Price (USD) | 비고 |
| --- | --- | --- | --- | --- |
| 스타터 · Starter | 1~49F 일반 계단 | **9,900원/월** | **$9/mo** | 입문 광고, 빈 칸 다수 |
| 10F 랜드마크 · Landmark | 10층 네온 마키 | 50,000원/월 | $39/mo | 레용이 응원존 구간 |
| 20F 랜드마크 · Landmark | 20층 네온 마키 | 50,000원/월 | $39/mo | 노을 하늘 구간 |
| 30F 랜드마크 · Landmark | 30층 네온 마키 | 70,000원/월 | $59/mo | 황혼 도시 구간 |
| 50F VIP | 50층 왕관 광고판 | 100,000원/월 | $89/mo | 별밤·오로라 구간 랜드마크 |
| 100F 왕관 · Crown | 100층 정상 자리 | 200,000원/월 | $149/mo | 최상단 스팟 |
| 내 광고 체험 · My Ad (Demo) | 원하는 층 | 무료 체험 | Free demo | 플레이어가 직접 문구 입력 |

> 게임 내 KR/EN 가격 표시는 위 기준을 따릅니다 (`priceTiers`).

---

## 🚀 GitHub Pages 배포 방법 (3줄) / Deploy in 3 steps

1. 이 폴더(`projects/ray-ad-stairs-web/`)를 GitHub 저장소에 그대로 올린다 — 예: `git init && git add . && git commit -m "deploy Ray's Ad Stairs" && git branch -M main && git remote add origin https://github.com/<USER>/ray-ad-stairs-web.git && git push -u origin main`
2. GitHub 저장소 → **Settings → Pages** → *Build and deployment* 에서 **Source: Deploy from a branch**, **Branch: `main` / `/ (root)`** 선택 → Save
3. 1~2분 뒤 `https://<USER>.github.io/ray-ad-stairs-web/` 에서 공개된다. (`.nojekyll` 이 포함되어 있어 그대로 정적 서빙됨)

**배포 후 한 줄 권장:** 카카오톡·X·페이스북 등 일부 스크래퍼는 `og:image` 상대경로(`./og-image.png`)를 해석하지 않으므로, 배포된 URL이 정해지면 `<head>`의 `og:image` / `twitter:image` 를 `https://<USER>.github.io/ray-ad-stairs-web/og-image.png` 절대 URL로 바꿔 주면 미리보기 썸네일이 100% 노출됩니다.

**English:** 1) Push this folder to a GitHub repo → 2) Settings → Pages → Deploy from branch `main` /root → 3) Open `https://<USER>.github.io/<repo>/`. After the URL is known, switch `og:image` / `twitter:image` to the absolute URL for full link-preview support.

---

## ✅ 검증 체크리스트 / Verification

- [x] `og-image.png` 1200×630 생성, 텍스트 잘림·깨짐 없음 (Jua + Noto Sans KR 폰트, 2x 슈퍼샘플링)
- [x] SEO/OG/Twitter 메타태그 삽입, `theme-color` = `#3898ff`
- [x] JS 로직·`localStorage` 키·KR/EN 전환 변경 없음 (원본 `mini-apps/ray-ad-stairs/index.html` 대비 `<head>` 메타 영역만 변경)
- [x] 외부 네트워크 로드 0건 (모든 자원 로컬 상대경로)
- [x] `.nojekyll` 생성

© 달려라레이 (Run Ray) · Ray's Ad Stairs v4.2.0 (웹 = 안드로이드 `.aab` 4.2.0과 동일 빌드)
