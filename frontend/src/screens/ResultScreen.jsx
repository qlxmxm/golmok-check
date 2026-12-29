import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Navigate, useSearchParams } from 'react-router'
import { getAiGuide } from '../api.js'
import { login } from '../account.js'
import Compare from '../Compare.jsx'
import { toItem, useEvaluation, useSaved, useSaveMutations } from '../hooks.js'
import { addRecent, fromSearch, placeText, toPath } from '../request.js'
import { AiAdvice, Checkpoints, Crowd, Diff, Grade, gradeInfo } from '../Result.jsx'
import TradeArea from '../TradeArea.jsx'
import { Header, Icon, Skeleton } from '../ui.jsx'

export default function ResultScreen({ industries, account }) {
  const [params] = useSearchParams()
  const request = fromSearch(params)
  const result = useEvaluation(request)
  if (!request) return <Navigate to="/" replace />
  const data = result.data
  const title = `${data?.location?.gu ?? ''} ${request.industry}`.trim()
  return (
    <>
      <Header title={title} back
        action={data && data.status !== 'unidentified'
          ? <Favorite key={toPath(request)} request={request} data={data} account={account} />
          : null} />
      {result.isPending && <Skeleton />}
      {result.isError && (
        <div className="screen">
          <p className="note">{result.error.message}</p>
          <button type="button" className="primary" onClick={() => result.refetch()}>다시 시도</button>
        </div>
      )}
      {data && <Detail key={toPath(request)} data={data} request={request} industries={industries} account={account} />}
    </>
  )
}

function Favorite({ request, data, account }) {
  const saved = useSaved(!!account?.user)
  const { save, remove } = useSaveMutations()
  const item = useQuery({ queryKey: ['item', request], staleTime: Infinity,
    queryFn: () => toItem('fav', request, data.location?.gu, gradeInfo(data).label) }).data
  if (!account?.config) return null
  const current = saved.data?.find((i) => i.kind === 'fav' && i.id === item?.id)
  const toggle = () => {
    if (!account.user) return login(account.config)
    if (current) return remove.mutate(current)
    save.mutate(item)
  }
  return (
    <button type="button" className={`icon-button ${current ? 'on' : ''}`} aria-pressed={!!current}
      aria-label={current ? '즐겨찾기 해제' : '즐겨찾기에 추가'} disabled={account.user && (!item || saved.isPending)}
      onClick={toggle}><Icon name="star" /></button>
  )
}

const Fold = ({ title, children, open }) => (
  <details className="card fold" open={open}>
    <summary>{title}</summary>
    {children}
  </details>
)

function Detail({ data, request, industries, account }) {
  // 결과를 먼저 보여 주고, AI 설명은 도착하면 바꿔 넣는다. 실패하면 기본 문장 그대로
  const ai = useQuery({ queryKey: ['guide', request], queryFn: () => getAiGuide(request),
    enabled: data.status === 'graded', staleTime: Infinity, retry: false }).data?.ai
  const { save } = useSaveMutations()

  // 본 곳은 이 기기에 남기고, 로그인한 사용자는 평가 기록에도 남긴다
  useEffect(() => {
    if (data.status === 'unidentified') return
    addRecent(request, gradeInfo(data), data.location?.gu)
    if (account?.user) toItem('his', request, data.location?.gu, gradeInfo(data).label).then(save.mutate)
  }, [data, account?.user])

  const reasonLines = data.guide?.reasons
  return (
    <div className="screen" aria-live="polite">
      <div className="card hero">
        <p className="muted">{placeText(request, data.location && `${data.location.gu ?? ''} (${data.location.accuracy})`)}</p>
        <Grade data={data} />
        {data.guide && data.status === 'graded' && (
          <p className="summary">{ai ? ai.summary : data.guide.summary}{ai && <span className="ai-tag">AI 요약</span>}</p>
        )}
        <p className="muted">데이터 기준일 {data.data_as_of}</p>
      </div>

      {data.notes.map((n) => <p className="card note" key={n}>{n}</p>)}

      {data.reasons.map((r, i) => (
        <section className="card" key={r.key}>
          <div className="card-title">
            <h3>{r.key === 'open' ? '300m 안 같은 업종' : r.title}</h3>
            <b className={`compare ${r.compare}`}>{r.key === 'open' ? (data.nearby ? `${data.nearby.open}곳` : '') : r.diff == null ? '' : r.diff > 0 ? '많음' : '적음'}</b>
          </div>
          {r.key === 'open' ? <Crowd reason={r} /> : <Diff reason={r} />}
          <small>{reasonLines?.[i] ?? r.text} <b className={`compare ${r.compare}`}>{r.label}</b></small>
        </section>
      ))}

      {(data.sample_count != null || data.industry_trend || data.nearby) && (
        <Fold title="자세한 근거" open={data.status !== 'graded'}>
          {data.sample_count != null && (
            <p>반경 1km에서 2015~2023년에 문을 연 같은 업종 <b>{data.sample_count}곳</b>
              <br /><small className="muted">문 연 지 3년이 지나야 결과를 알 수 있어서 2023년에 연 가게까지만 세요.</small></p>
          )}
          {data.industry_trend && <p>업종 자체의 폐업 경향: <b>{data.industry_trend}</b></p>}
          {data.status !== 'graded' && data.industry_record && (
            <p className="muted">이 위치가 아니라 서울 전체 기록이에요. 2015~2023년에 문을 연 {data.industry}{' '}
              {data.industry_record.count.toLocaleString()}곳 중 {data.industry_record.closed.toLocaleString()}곳이 3년 안에 폐업했어요.</p>
          )}
          {data.nearby && (
            <>
              <p>반경 {data.nearby.radius_m}m의 같은 업종</p>
              <dl className="tiles">
                <div><dt>영업 중</dt><dd>{data.nearby.open}</dd></div>
                <div><dt>최근 1년 개업</dt><dd>{data.nearby.opened_1y}</dd></div>
                <div><dt>최근 1년 폐업</dt><dd>{data.nearby.closed_1y}</dd></div>
              </dl>
            </>
          )}
          {data.reasons.length > 0 && (
            <ul className="muted how">
              <li>막대 가운데가 서울 기준이에요. 왼쪽 파랑은 폐업이 적고, 오른쪽 빨강은 많아요.</li>
              <li>300m 막대는 같은 업종이 많은지 적은지예요. 많다고 폐업이 많다는 뜻은 아니에요.</li>
              <li>막대는 참고 기록이에요. 등급은 따로 계산해서 막대와 다를 수 있어요.</li>
            </ul>
          )}
        </Fold>
      )}
      {data.trade_area && (
        <Fold title="상권 통계와 연도별 추이" open={data.status === 'stats_only'}>
          <TradeArea area={data.trade_area} tableOnly={data.status === 'graded'} />
        </Fold>
      )}
      {(ai || data.guide?.checkpoints.length > 0) && (
        <Fold title={<>계약 전에 확인할 점{ai && <span className="ai-tag">AI</span>}</>}>
          {ai ? <AiAdvice items={ai.advice} /> : <Checkpoints items={data.guide.checkpoints} />}
        </Fold>
      )}
      {!['unidentified', 'mall'].includes(data.status) && (
        <Fold title="다른 업종과 비교하기">
          <Compare industries={industries} base={request} data={data} />
        </Fold>
      )}
      <p className="muted">{data.disclaimer}</p>
      <p className="muted">출처: 서울 열린데이터광장 인허가·상권분석 정보</p>
    </div>
  )
}
