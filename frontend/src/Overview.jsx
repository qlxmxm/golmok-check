import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { getOverview } from './api.js'
import MapPicker from './MapPicker.jsx'
import { gradeInfo } from './Result.jsx'
import { AreaTitle } from './TradeArea.jsx'

const GROUPS = ['외식', '서비스', '소매']
// 점포 기록이 있거나 등급 대상인 업종만 표에 넣는다
const hasData = (row) => row.nearby_open != null || row.sample_count != null

function Verdict({ row }) {
  const { icon, tone, label } = gradeInfo(row)
  return <><span className={`mark ${tone}`} aria-hidden="true">{icon}</span> {label}</>
}

// 등급이 나온 업종은 위 표에서 보고, 나머지만 상권 통계로 보여 준다
function AreaRows({ data, onDetail }) {
  const area = data.trade_area
  if (!area) return null
  if (area.problem) return <section><h3>상권 통계</h3><p className="note">{area.problem}</p></section>
  const graded = new Set(data.rows.filter((r) => r.status === 'graded').map((r) => r.industry))
  const rows = area.rows.filter((r) => !graded.has(r.industry))
  const main = rows.filter((r) => r.close_rate != null).sort((a, b) => b.stores - a.stores)
  const few = rows.filter((r) => r.close_rate == null)
  return (
    <section>
      <AreaTitle area={area} />
      <p className="muted">등급이 없는 업종의 지나간 집계예요. 점포가 많은 순서이고 추천이 아니에요.</p>
      {main.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr><th>업종</th><th>점포 수</th><th>1년 개업</th><th>1년 폐업</th><th>폐업 비율</th><th>서울 같은 업종</th></tr>
            </thead>
            <tbody>
              {main.map((r) => (
                <tr key={r.industry}>
                  <td><button type="button" className="link" onClick={() => onDetail(r.industry)}>{r.industry}</button></td>
                  <td>{r.stores}곳</td>
                  <td>{r.opened_1y}곳</td>
                  <td>{r.closed_1y}곳</td>
                  <td>{r.close_rate}%</td>
                  <td>{r.seoul_close_rate}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {few.length > 0 && (
        <details>
          <summary>점포가 5곳 미만인 업종 {few.length}개</summary>
          <p className="muted">{few.map((r) => `${r.industry} ${r.stores}곳`).join(', ')}</p>
        </details>
      )}
    </section>
  )
}

function Rows({ data, onDetail }) {
  const shown = data.rows.filter(hasData)
  const mall = data.rows[0]?.status === 'mall'
  return (
    <div className="card" aria-live="polite">
      <p className="muted">{data.location.gu} ({data.location.accuracy})</p>
      {data.notes.map((n) => <p className="note" key={n}>{n}</p>)}
      {mall ? <p className="note">백화점·마트·몰 입점 위치는 등급을 내지 않아요.</p> : (
        <>
          <p className="muted">
            업종 이름을 누르면 이유를 볼 수 있어요. 순서는 업종 분류이고 순위나 추천이 아니에요.
            '업종 자체의 폐업 경향'은 위치와 상관없는 업종 전체의 흐름이에요.
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr><th>업종</th><th>이 위치</th><th>업종 자체의 폐업 경향</th><th>300m 안 같은 업종</th><th>근거 표본</th></tr>
              </thead>
              {GROUPS.map((group) => (
                <tbody key={group}>
                  <tr><th colSpan="5" className="group">{group}</th></tr>
                  {shown.filter((r) => r.group === group).map((r) => (
                    <tr key={r.industry}>
                      <td><button type="button" className="link" onClick={() => onDetail(r.industry)}>{r.industry}</button></td>
                      <td className="nowrap"><Verdict row={r} /></td>
                      <td>{r.industry_trend ?? '-'}</td>
                      <td>{r.nearby_open != null ? `${r.nearby_open}곳` : '-'}</td>
                      <td>{r.sample_count != null ? `${r.sample_count}곳` : '-'}</td>
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </div>
          <AreaRows data={data} onDetail={onDetail} />
        </>
      )}
      <p className="disclaimer">{data.disclaimer}</p>
      <p className="muted">데이터 기준일 {data.data_as_of} · 출처: 서울 열린데이터광장 인허가·상권분석 정보</p>
    </div>
  )
}

/** 위치만으로 업종별 상황을 본다. active 가 아닐 때는 지도를 그리지 않고 입력과 결과만 남긴다. */
export default function Overview({ active, onDetail }) {
  const run = useMutation({ mutationFn: getOverview })
  const [address, setAddress] = useState('')
  const [point, setPoint] = useState(null)

  const data = run.data
  return (
    <div className="layout">
      <form onSubmit={(e) => { e.preventDefault(); run.mutate(point ?? { address: address.trim() }) }}>
        <label>
          주소 (지번 또는 도로명)
          <input value={address} placeholder="예: 성동구 성수동2가 302-4"
            onChange={(e) => { setAddress(e.target.value); setPoint(null); run.reset() }} />
        </label>
        <p className="muted">{point ? '지도에서 고른 위치로 볼게요.' : '업종은 고르지 않아도 돼요. 주소를 쓰거나 지도를 누르세요.'}</p>
        <button disabled={run.isPending || (!point && !address.trim())}>
          {run.isPending ? '확인하는 중…' : '업종별로 보기'}
        </button>
        {run.isError && <p className="note">{run.error.message}</p>}
        {data && !data.location && data.notes.map((n) => <p className="note" key={n}>{n}</p>)}
      </form>
      {active && (
        <MapPicker point={point} center={data?.location}
          onPick={(p) => { setPoint(p); setAddress(''); run.reset() }} />
      )}
      {data?.location && <Rows data={data} onDetail={(industry) => onDetail(industry, run.variables)} />}
    </div>
  )
}
