// 평가 조건을 주소(URL)에 담는다. 새로고침·뒤로 가기·공유가 그대로 동작한다.
export const toPath = (request) => `/result?${new URLSearchParams(request)}`

export function fromSearch(params) {
  const industry = params.get('industry')
  const address = params.get('address')
  const lat = Number(params.get('lat'))
  const lon = Number(params.get('lon'))
  if (!industry) return null
  if (address) return { industry, address }
  return lat && lon ? { industry, lat, lon } : null
}

export const placeText = (place, label) =>
  label || place.address || `지도 위치 ${Number(place.lat).toFixed(4)}, ${Number(place.lon).toFixed(4)}`
export const placeOf = ({ place }) =>
  place.address ? { address: place.address } : { lat: Number(place.lat), lon: Number(place.lon) }

const RECENT = 'golmok.recent'
export function recentPlaces() {
  try {
    return JSON.parse(localStorage.getItem(RECENT)) ?? []
  } catch {
    return []
  }
}
export function addRecent(request, grade, label) {
  const key = toPath(request)
  const rest = recentPlaces().filter((r) => toPath(r.request) !== key)
  try {
    localStorage.setItem(RECENT, JSON.stringify([{ request, grade, label }, ...rest].slice(0, 3)))
  } catch {
    // 저장 공간을 못 쓰면 최근 목록만 생략한다
  }
}
