import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { evaluate } from './api.js'
import IndustrySelect from './IndustrySelect.jsx'
import { Grade } from './Result.jsx'

const MAX = 3

const same = (a, b) => a.industry === b.industry

function Scenario({ label, request, data, onRemove }) {
  return (
    <li className="scenario">
      <div className="scenario-head">
        <small>{label}</small>
        {onRemove && <button type="button" className="link" onClick={onRemove}>지우기</button>}
      </div>
      <h4>{request.industry}</h4>
      <Grade data={data} />
      <dl>
        {data.sample_count != null && <><dt>근거 표본</dt><dd>{data.sample_count}곳</dd></>}
        {data.industry_trend && <><dt>업종 자체의 폐업 경향</dt><dd>{data.industry_trend}</dd></>}
        {data.nearby && <><dt>300m 안 같은 업종</dt><dd>{data.nearby.open}곳</dd></>}
      </dl>
      {data.reasons.length > 0 && (
        <ul>
          {data.reasons.map((r) => (
            <li key={r.key}>
              {r.title}: <b className={`compare ${r.compare}`}>{r.label || r.text}</b>
            </li>
          ))}
        </ul>
      )}
      {data.notes.map((n) => <p className="note muted" key={n}>{n}</p>)}
    </li>
  )
}

/** 같은 위치에서 업종·면적만 바꿔 다시 계산해 나란히 보여 준다. */
export default function Compare({ industries, base, data }) {
  const [industry, setIndustry] = useState(base.industry)
  const [scenarios, setScenarios] = useState([])
  const run = useMutation({
    mutationFn: evaluate,
    onSuccess: (result, request) =>
      setScenarios((list) => [...list, { id: Date.now(), request, data: result }]),
  })

  const next = { ...base, industry }
  const duplicate = [base, ...scenarios.map((s) => s.request)].some((r) => same(r, next))
  const full = scenarios.length >= MAX

  return (
    <div className="card">
      <h3>만약 이렇게 하면?</h3>
      <p className="muted">같은 위치에서 업종을 바꿔 비교해 보세요.</p>
      <form className="whatif" onSubmit={(e) => { e.preventDefault(); run.mutate(next) }}>
        <label>
          바꿀 업종
          <IndustrySelect list={industries} value={industry} onChange={setIndustry} />
        </label>
        <button disabled={run.isPending || duplicate || full}>{run.isPending ? '확인하는 중…' : '비교에 추가'}</button>
      </form>
      {full && <p className="muted">비교는 {MAX}개까지예요. 하나를 지우면 더 추가할 수 있어요.</p>}
      {!full && duplicate && <p className="muted">업종을 바꾸면 추가할 수 있어요.</p>}
      {run.isError && <p className="note">{run.error.message}</p>}
      {scenarios.length > 0 && (
        <>
          <ul className="scenarios" aria-live="polite">
            <Scenario label="지금 조건" request={base} data={data} />
            {scenarios.map((s, i) => (
              <Scenario key={s.id} label={`바꾼 조건 ${i + 1}`} request={s.request} data={s.data}
                onRemove={() => setScenarios((list) => list.filter((x) => x.id !== s.id))} />
            ))}
          </ul>
          <p className="muted">
            등급이 같아도 세부 차이는 있을 수 있어요. 과거 이력을 비교한 참고 자료이며, 어느 업종을 권하는 것은 아니에요.
          </p>
        </>
      )}
    </div>
  )
}
