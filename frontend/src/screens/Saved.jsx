import { useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import { Link } from 'react-router'
import { evaluate } from '../api.js'
import { login } from '../account.js'
import { useSaved, useSaveMutations } from '../hooks.js'
import { placeOf, placeText, toPath } from '../request.js'
import { Crowd, Diff, Grade } from '../Result.jsx'
import { Header, Skeleton } from '../ui.jsx'

const requestOf = (item) => ({ industry: item.industry, ...placeOf(item) })
const date = (at) => new Date(at * 1000).toLocaleDateString('ko-KR')

function Memo({ item, onSave }) {
  const [memo, setMemo] = useState(item.memo)
  return (
    <input className="memo" aria-label="메모" value={memo} maxLength={500} placeholder="메모 (예: 월세 확인 필요)"
      onChange={(e) => setMemo(e.target.value)} onBlur={() => memo !== item.memo && onSave({ ...item, memo })} />
  )
}

export default function Saved({ account }) {
  return (
    <>
      <Header title="저장한 곳" />
      {!account ? <Skeleton />
        : account.user ? <List />
        : (
          <div className="screen">
            {account.config ? (
              <>
                <p className="muted center">로그인하면 후보지를 저장하고 비교할 수 있어요.</p>
                <button type="button" className="primary" onClick={() => login(account.config)}>로그인</button>
              </>
            ) : <p className="muted center">이 주소에서는 저장 기능을 쓸 수 없어요.</p>}
          </div>
        )}
    </>
  )
}

function List() {
  const items = useSaved(true)
  const { save, remove } = useSaveMutations()
  const [kind, setKind] = useState('fav')
  const [picked, setPicked] = useState(null) // null 이면 비교 중이 아니다
  if (items.isPending) return <Skeleton />
  if (items.isError) return <div className="screen"><p className="note">{items.error.message}</p></div>

  const of = (k) => items.data.filter((i) => i.kind === k).sort((a, b) => b.at - a.at)
  const rows = of(kind)
  const chosen = (picked ?? []).map((id) => rows.find((i) => i.id === id)).filter(Boolean)
  const toggle = (id) => setPicked((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id].slice(-2)))
  return (
    <div className="screen">
      <div className="segment" role="group" aria-label="목록 종류">
        {[['fav', '즐겨찾기'], ['his', '평가 기록']].map(([key, label]) => (
          <button key={key} type="button" aria-pressed={kind === key} onClick={() => { setKind(key); setPicked(null) }}>
            {label} {of(key).length}
          </button>
        ))}
      </div>
      {(save.isError || remove.isError) && <p className="note">저장한 정보를 처리하지 못했어요.</p>}
      {!rows.length && (
        <p className="muted center">{kind === 'fav' ? '평가 결과의 ☆ 를 눌러 담아 보세요.' : '아직 기록이 없어요.'}</p>
      )}
      {chosen.length === 2 && <Versus items={chosen} />}
      {rows.map((i) => (
        <article className="card" key={i.id}>
          <div className="card-title">
            <Link to={toPath(requestOf(i))}>
              <b>{placeText(i.place, i.label)}</b><small>{i.industry} · {date(i.at)}</small>
            </Link>
            <em className="tag">{i.grade}</em>
          </div>
          {kind === 'fav' && <Memo item={i} onSave={save.mutate} />}
          <div className="card-actions">
            {picked && (
              <label><input type="checkbox" checked={picked.includes(i.id)} onChange={() => toggle(i.id)} /> 비교에 담기</label>
            )}
            <button type="button" className="link" onClick={() => remove.mutate(i)}>삭제</button>
          </div>
        </article>
      ))}
      {kind === 'fav' && rows.length > 1 && (
        <button type="button" className="secondary" onClick={() => setPicked(picked ? null : [])}>
          {picked ? '비교 끝내기' : '두 곳 비교하기'}
        </button>
      )}
      {picked && chosen.length < 2 && <p className="muted center">비교할 곳을 두 곳 골라 주세요.</p>}
    </div>
  )
}

function Versus({ items }) {
  const results = useQueries({ queries: items.map((i) => ({ queryKey: ['evaluate', requestOf(i)],
    queryFn: () => evaluate(requestOf(i)), staleTime: 5 * 60_000 })) })
  return (
    <div className="versus" aria-live="polite">
      {items.map((item, n) => {
        const { data, isError } = results[n]
        return (
          <section className="card" key={item.id}>
            <b>{placeText(item.place, item.label)}</b><small>{item.industry}</small>
            {isError && <p className="note">불러오지 못했어요.</p>}
            {!data && !isError && <p className="muted">확인 중…</p>}
            {data && <Grade data={data} />}
            {data?.reasons.map((r) => (
              <div key={r.key}>
                <small>{r.title}</small>
                {r.key === 'open' ? <Crowd reason={r} /> : <Diff reason={r} />}
              </div>
            ))}
          </section>
        )
      })}
    </div>
  )
}
