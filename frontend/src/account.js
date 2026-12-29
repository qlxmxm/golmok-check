// Cognito 로그인(PKCE)과 저장 API. /account/config 가 없으면 계정 기능 전체가 꺼진다.
const TOKEN = 'golmok.token'
const VERIFIER = 'golmok.verifier'

export async function getConfig() {
  try {
    const res = await fetch('/account/config')
    if (!res.ok) return null
    const config = await res.json()
    return config.clientId && config.loginUrl ? config : null
  } catch {
    return null
  }
}

const base64url = (bytes) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const redirectUri = () => `${location.origin}/`

export async function login(config) {
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)))
  sessionStorage.setItem(VERIFIER, verifier)
  sessionStorage.setItem('golmok.return', location.hash.slice(1))
  const challenge = base64url(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))))
  location.assign(`${config.loginUrl}/oauth2/authorize?${new URLSearchParams({
    response_type: 'code', client_id: config.clientId, redirect_uri: redirectUri(), scope: 'openid email',
    code_challenge: challenge, code_challenge_method: 'S256', lang: 'ko',
  })}`)
}

/** 로그인 화면에서 돌아왔으면 코드를 토큰으로 바꾼다. */
export async function finishLogin(config) {
  const code = new URLSearchParams(location.search).get('code')
  const verifier = sessionStorage.getItem(VERIFIER)
  if (!code || !verifier) return
  sessionStorage.removeItem(VERIFIER)
  history.replaceState(null, '', location.pathname)
  const res = await fetch(`${config.loginUrl}/oauth2/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'authorization_code', client_id: config.clientId, code,
      redirect_uri: redirectUri(), code_verifier: verifier }),
  })
  if (res.ok) sessionStorage.setItem(TOKEN, (await res.json()).id_token)
}

export const signedIn = () => !!sessionStorage.getItem(TOKEN)

export function logout(config) {
  sessionStorage.removeItem(TOKEN)
  location.assign(`${config.loginUrl}/logout?${new URLSearchParams({ client_id: config.clientId, logout_uri: redirectUri() })}`)
}

async function request(path, options = {}) {
  const res = await fetch(`/account/items${path}`, {
    ...options, headers: { Authorization: `Bearer ${sessionStorage.getItem(TOKEN)}`, 'Content-Type': 'application/json' },
  })
  if (res.status === 401) {
    sessionStorage.removeItem(TOKEN)
    window.dispatchEvent(new Event('golmok:expired'))
    throw new Error('로그인이 만료됐어요. 다시 로그인해 주세요.')
  }
  if (!res.ok) throw new Error('저장한 정보를 처리하지 못했어요.')
  return res.json()
}

export const listItems = async () => (await request('')).items
export const saveItem = (item) => request('', { method: 'PUT', body: JSON.stringify(item) })
export const deleteItem = ({ kind, id }) => request(`/${kind}/${id}`, { method: 'DELETE' })

/** 같은 업종·위치는 같은 id 가 되어 중복 저장되지 않는다. */
export async function itemId(industry, place) {
  const key = JSON.stringify([industry, place.address ?? [Number(place.lat).toFixed(5), Number(place.lon).toFixed(5)]])
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(key))
  return base64url(new Uint8Array(hash)).slice(0, 22)
}
