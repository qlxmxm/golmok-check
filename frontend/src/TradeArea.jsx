/** 상권 통계(과거 집계). 등급이 아니라는 점을 함께 보여 준다. */
const rate = (v) => (v == null ? '-' : `${v}%`)

export function AreaTitle({ area }) {
  return (
    <>
      <h3>상권 통계: {area.name}</h3>
      <p className="muted">
        {area.gu} · {area.type} · {area.period} 기준
        {area.distance_m > 0 && ` · 상권 밖이라 가장 가까운 상권(약 ${area.distance_m}m)을 보여 드려요`}
      </p>
    </>
  )
}

export default function TradeArea({ area, tableOnly }) {
  // 등급 결과에서는 '이 상권의 최근 1년' 항목이 이미 있어 연도별 표만 보여 준다
  if (area.problem && tableOnly) {
    return (
      <section>
        <h3>상권의 연도별 추이</h3>
        <p className="note">표가 없어요. {area.problem}</p>
      </section>
    )
  }
  if (area.problem) return <section><h3>상권 통계</h3><p className="note">{area.problem}</p></section>
  const row = area.industry
  // 전부 0인 표는 1km 숫자와 어긋나 보이기만 해서 한 줄로 알린다
  if (area.history.every((h) => !h.stores && !h.opened && !h.closed)) {
    return (
      <section>
        <h3>상권 통계: {area.name}</h3>
        <p className="note">
          이 상권 구역 안에는 {area.history[0].year}~{area.history.at(-1).year}년 {row.industry} 기록이 없어요. 상권 구역만 센
          것이라 1km 안의 숫자와는 달라요.
        </p>
      </section>
    )
  }
  const max = Math.max(...area.history.map((h) => h.stores), 1)
  return (
    <section>
      {tableOnly ? <h3>상권의 연도별 추이: {area.name}</h3> : <AreaTitle area={area} />}
      {!tableOnly && <>
      <dl className="tiles">
        <div><dt>점포 수</dt><dd>{row.stores}</dd></div>
        <div><dt>최근 1년 개업</dt><dd>{row.opened_1y}</dd></div>
        <div><dt>최근 1년 폐업</dt><dd>{row.closed_1y}</dd></div>
      </dl>
      <p>
        {row.close_rate == null
          ? <>점포가 5곳 미만이라 폐업 비율은 내지 않아요.</>
          : <>이 상권의 최근 1년 폐업 비율 <b>{row.close_rate}%</b> (서울 상권 전체의 같은 업종 {rate(row.seoul_close_rate)})</>}
      </p>
      </>}
      <div className="scroll">
        <table>
          <thead><tr><th>연도</th><th>점포 수 (연말)</th><th>개업</th><th>폐업</th></tr></thead>
          <tbody>
            {area.history.map((h) => (
              <tr key={h.year}>
                <td>{h.year}{h.quarters < 4 && ` (${h.quarters}분기까지)`}</td>
                <td className="trend">
                  <span className="track" aria-hidden="true"><span style={{ width: `${(h.stores / max) * 100}%` }} /></span>
                  {h.stores}곳
                </td>
                <td>{h.opened}곳</td>
                <td>{h.closed}곳</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">출처: 서울시 상권분석서비스. 지나간 집계이며 이 가게의 전망이 아니에요.</p>
    </section>
  )
}
