import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { evaluateFile } from './api.js'
import IndustrySelect from './IndustrySelect.jsx'
import BatchMap from './BatchMap.jsx'
import { gradeInfo } from './Result.jsx'

const SAMPLE = [
  '이름,주소,위도,경도,업종',
  '후보 1,성동구 성수동2가 302-4,,,커피-음료',
  '후보 2,마포구 서교동 1,,,한식음식점',
  '후보 3,,37.5446,127.0560,미용실',
].join('\r\n')

// 엑셀에서 한글이 깨지지 않도록 BOM 을 붙인다
const SAMPLE_URL = `data:text/csv;charset=utf-8,${encodeURIComponent('\ufeff' + SAMPLE)}`

function Verdict({ row }) {
  if (row.row_status === '미식별') return <span className="muted">{row.reason}</span>
  const { icon, tone, label } = gradeInfo(row)
  return (
    <>
      <span className={`mark ${tone}`} aria-hidden="true">{icon}</span> <b>{label}</b>
      {(row.reasons.length > 0 || row.notes.length > 0) && (
        <details>
          <summary>이유 보기</summary>
          <ul>
            {row.reasons.map((r) => <li key={r.key}>{r.title}: {r.text} {r.label}</li>)}
            {row.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </details>
      )}
    </>
  )
}

function Table({ data }) {
  return (
    <div className="card" aria-live="polite">
      <h2>총 {data.total}건 중 평가 {data.evaluated}건, 미식별 {data.unidentified}건</h2>
      <p className="muted">평가한 곳 중 등급이 나온 곳은 {data.graded}건이에요.</p>
      <p>{data.summary}</p>
      {data.evaluated > 0 && <BatchMap rows={data.rows} />}
      <div className="scroll">
        <table>
          <thead>
            <tr><th>번호</th><th>이름</th><th>입력 원문</th><th>해석한 위치</th><th>업종</th><th>위치 정확도</th><th>결과</th><th>근거 표본</th></tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={row.no}>
                <td>{row.no}</td>
                <td>{row.name}</td>
                <td>{row.input}</td>
                <td>{row.interpreted ?? '-'}</td>
                <td>{row.industry}</td>
                <td>{row.row_status === '미식별' ? '미식별' : row.accuracy}</td>
                <td><Verdict row={row} /></td>
                <td>{row.sample_count != null ? `${row.sample_count}곳` : '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="disclaimer">{data.disclaimer}</p>
      <p className="muted">데이터 기준일 {data.data_as_of} · 출처: 서울 열린데이터광장 인허가·상권분석 정보</p>
    </div>
  )
}

export default function Batch({ industries }) {
  const run = useMutation({ mutationFn: evaluateFile })
  const [file, setFile] = useState(null)
  const [industry, setIndustry] = useState('커피-음료')

  return (
    <div className="batch">
      <form onSubmit={(e) => { e.preventDefault(); run.mutate({ file, industry }) }}>
        <label>
          CSV 또는 엑셀(xlsx) 파일
          <input type="file" accept=".csv,.xlsx" onChange={(e) => { setFile(e.target.files[0] ?? null); run.reset() }} />
        </label>
        <label>
          업종이 비어 있는 행에 쓸 업종
          <IndustrySelect list={industries} value={industry} onChange={(v) => { setIndustry(v); run.reset() }} />
        </label>
        <p className="muted">
          열 이름: 이름, 주소(지번·도로명) 또는 위도·경도, 업종. 최대 50행.{' '}
          <a href={SAMPLE_URL} download="골목길잡이_예시.csv">예시 파일 받기</a>
        </p>
        <p className="muted">올린 파일은 저장하지 않고, 평가한 뒤 바로 버려요.</p>
        <button disabled={!file || run.isPending}>{run.isPending ? '확인하는 중…' : '한 번에 평가하기'}</button>
        {run.isError && <p className="note">{run.error.message}</p>}
      </form>
      {run.data && <Table data={run.data} />}
    </div>
  )
}
