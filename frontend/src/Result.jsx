
const GRADES = { 안정: ['●', 'good'], 보통: ['▲', 'warning'], 주의: ['■', 'critical'] }
export const TITLES = {
  stats_only: '이 업종은 등급 없이 통계만 보여 드려요',
  insufficient: '데이터 부족',
  mall: '등급을 내지 않는 위치예요',
  unidentified: '미식별',
}

const SHORT = { stats_only: '등급 없음', insufficient: '데이터 부족', mall: '등급 제외 위치' }

/** 표와 지도에서 쓰는 짧은 결과 표시 */
export function gradeInfo(data) {
  if (data.status !== 'graded') return { icon: '○', tone: 'none', label: SHORT[data.status] }
  const [icon, tone] = GRADES[data.grade]
  return { icon, tone, label: data.grade }
}

export function Grade({ data }) {
  if (data.status !== 'graded') return <h2>{TITLES[data.status]}</h2>
  const [icon, tone] = GRADES[data.grade]
  return <p className={`grade ${tone}`}><span aria-hidden="true">{icon}</span> {data.grade}</p>
}

// AI 가 검색한 자료만 읽고 쓴 설명. 자료마다 출처를 붙인다
export function AiAdvice({ items }) {
  return (
    <section>
      <h3>계약 전에 확인할 점 <span className="ai-tag">AI</span></h3>
      <p className="muted"><small>AI가 관련 자료를 찾아 정리했어요. 틀릴 수 있으니 출처를 확인하세요.</small></p>
      <ul className="checks">
        {items.map((c) => (
          <li key={c.title + c.text}>
            <div>{c.text}</div>
            <small>
              근거: {c.title} · {c.source?.url
                ? <a href={c.source.url} target="_blank" rel="noreferrer">{c.source.name}</a>
                : (c.source?.name ?? '일반 확인 항목')}
            </small>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function Checkpoints({ items }) {
  return (
    <section>
      <h3>계약 전에 확인할 점</h3>
      <ul className="checks">
        {items.map((c) => (
          <li key={c.id}>
            <b>{c.title}</b>
            <div>{c.text}</div>
            <small>
              {!c.source ? '일반 확인 항목' : c.source.url
                ? <>출처: <a href={c.source.url} target="_blank" rel="noreferrer">{c.source.name}</a></>
                : `출처: ${c.source.name}`}
            </small>
          </li>
        ))}
      </ul>
    </section>
  )
}

// 가운데 선이 기준(과거 기록은 서울 업종 전체, 상권은 서울 상권 평균). 숫자(%)는 적지 않는다
export function Diff({ reason }) {
  const { diff, full, label } = reason
  if (diff == null) return null
  const width = Math.max(Math.min(Math.abs(diff) / full, 1), 0.04) * 50
  return (
    <div className="axis" role="img" aria-label={label}>
      <span className={`bar ${diff > 0 ? 'higher' : 'lower'}`} style={{ width: `${width}%` }} />
    </div>
  )
}

// 붐비는 정도. 폐업과는 상관없어 회색으로 그린다
export function Crowd({ reason }) {
  return (
    <div className="crowd" role="img" aria-label={reason.text}>
      <span>적음</span>
      <div className="crowd-track"><i style={{ width: `${Math.max(reason.fill * 100, 4)}%` }} /></div>
      <span>많음</span>
    </div>
  )
}
