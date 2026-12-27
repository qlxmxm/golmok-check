async function request(path, options) {
  const res = await fetch(`/api${path}`, options)
  if (res.status === 429) throw new Error('요청이 많아요. 잠시 뒤에 다시 시도해 주세요.')
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({}))
    throw new Error(typeof detail === 'string' ? detail : `요청에 실패했어요 (${res.status})`)
  }
  return res.json()
}

export const getIndustries = () => request('/industries')
export const getNearbyAddress = (point) =>
  request('/address', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(point) })
export const getHeatmap = (industry) => request(`/heatmap?industry=${encodeURIComponent(industry)}`)
export const evaluate = (body) =>
  request('/evaluate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const getAiGuide = (body) =>
  request('/guide', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const evaluateFile = ({ file, industry }) =>
  request(`/batch?industry=${encodeURIComponent(industry)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/octet-stream' },
    body: file,
  })

export const getOverview = (body) =>
  request('/overview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
