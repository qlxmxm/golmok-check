import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { deleteItem, listItems, saveItem } from './account.js'

const placeText = (item) => item.label || item.place.address || `지도 위치 ${Number(item.place.lat).toFixed(4)}, ${Number(item.place.lon).toFixed(4)}`
const placeOf = ({ place }) => place.address ? { address: place.address } : { lat: Number(place.lat), lon: Number(place.lon) }
const date = (at) => new Date(at * 1000).toLocaleDateString('ko-KR')

function Memo({ item, onSave }) {
  const [memo, setMemo] = useState(item.memo)
  return (
    <input aria-label="메모" value={memo} maxLength={500} placeholder="메모 (예: 월세 확인 필요)"
      onChange={(e) => setMemo(e.target.value)} onBlur={() => memo !== item.memo && onSave({ ...item, memo })} />
  )
}

export default function Saved({ onOpen }) {
  const client = useQueryClient()
  const items = useQuery({ queryKey: ['saved'], queryFn: listItems, retry: false })
  const refresh = () => client.invalidateQueries({ queryKey: ['saved'] })
  const save = useMutation({ mutationFn: saveItem, onSuccess: refresh })
  const remove = useMutation({ mutationFn: deleteItem, onSuccess: refresh })
  if (items.isPending) return <p className="muted">불러오는 중…</p>
  if (items.isError) return <p className="note">{items.error.message}</p>

  const favorites = items.data.filter((i) => i.kind === 'fav').sort((a, b) => b.at - a.at)
  const history = items.data.filter((i) => i.kind === 'his').sort((a, b) => b.at - a.at)
  const table = (rows, memo) => (
    <table className="saved">
      <thead><tr><th>업종</th><th>위치</th><th>등급</th>{memo && <th>메모</th>}<th>날짜</th><th /></tr></thead>
      <tbody>
        {rows.map((i) => (
          <tr key={i.id}>
            <td>{i.industry}</td><td>{placeText(i)}</td><td>{i.grade}</td>
            {memo && <td><Memo item={i} onSave={save.mutate} /></td>}
            <td>{date(i.at)}</td>
            <td className="actions">
              <button type="button" onClick={() => onOpen(i.industry, placeOf(i))}>다시 평가</button>
              <button type="button" onClick={() => remove.mutate(i)}>삭제</button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
  return (
    <div className="card">
      {(save.isError || remove.isError) && <p className="note">저장한 정보를 처리하지 못했어요.</p>}
      <h3>즐겨찾기 (후보지 비교)</h3>
      {favorites.length ? table(favorites, true) : <p className="muted">평가 결과에서 ‘즐겨찾기에 추가’를 눌러 보세요.</p>}
      <h3>최근 평가 기록</h3>
      {history.length ? table(history, false) : <p className="muted">아직 기록이 없어요.</p>}
    </div>
  )
}
