import { useId, useState } from 'react'

const LODGING = ['게스트하우스', '여관']

// 등급이 나오는 업종을 맨 위에 모으고, 나머지는 분류별로 둔다
function groupIndustries(list) {
  const rest = { 외식: [], 서비스: [], 소매: [], 숙박업: [] }
  for (const i of list.filter((i) => !i.graded)) rest[LODGING.includes(i.name) ? '숙박업' : i.group].push(i)
  return [
    ['등급이 나오는 업종', list.filter((i) => i.graded)],
    ...Object.entries(rest).map(([group, items]) => [`${group} (등급 없음)`, items]),
  ].filter(([, items]) => items.length)
}

// 일상에서 부르는 이름으로도 찾을 수 있게 한다
const ALIASES = {
  '커피-음료': ['카페', '커피', '까페', '다방'],
  여관: ['모텔'],
  '호프-간이주점': ['술집', '맥주'],
  제과점: ['빵집', '베이커리'],
  미용실: ['헤어', '미장원'],
  PC방: ['피시방', '피씨방'],
  스포츠클럽: ['헬스', '헬스장'],
  '스포츠 강습': ['태권도', '도장'],
}

const squash = (text) => text.replace(/[\s-]/g, '').toLowerCase()
const shown = (name) => (name === '여관' ? '여관(모텔)' : name)

/** 글자를 치면 업종이 걸러지는 선택칸. 값은 목록에서 고른 업종만 바뀐다. */
export default function IndustrySelect({ list, value, onChange }) {
  const id = useId()
  const [query, setQuery] = useState(null) // null 이면 닫힘
  const [active, setActive] = useState(0)
  const open = query !== null
  const q = squash(query ?? '')
  const groups = groupIndustries(list)
    .map(([group, items]) => [group, items.filter((i) => !q || [i.name, ...(ALIASES[i.name] ?? [])].some((n) => squash(n).includes(q)))])
    .filter(([, items]) => items.length)
  const found = groups.flatMap(([, items]) => items)

  const pick = (name, input) => {
    onChange(name)
    setQuery(null)
    input?.blur()
  }
  const onKeyDown = (e) => {
    if (!open || e.nativeEvent.isComposing) return
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const next = Math.min(Math.max(active + (e.key === 'ArrowDown' ? 1 : -1), 0), found.length - 1)
      setActive(next)
      document.getElementById(`${id}-${next}`)?.scrollIntoView({ block: 'nearest' })
    } else if (e.key === 'Enter') {
      e.preventDefault() // 고르는 Enter 가 평가하기를 누르지 않게
      if (found[active]) pick(found[active].name, e.target)
    } else if (e.key === 'Escape') {
      e.target.blur()
    }
  }

  return (
    <div className="combo">
      <input
        role="combobox" aria-expanded={open} aria-controls={id} autoComplete="off"
        value={open ? query : shown(value)}
        placeholder={shown(value)}
        onFocus={() => { setQuery(''); setActive(0) }}
        onClick={() => !open && setQuery('')}
        onBlur={() => setQuery(null)}
        onChange={(e) => { setQuery(e.target.value); setActive(0) }}
        onKeyDown={onKeyDown}
      />
      {open && (
        <ul id={id} role="listbox">
          {groups.map(([group, items]) => (
            <li key={group} role="presentation">
              <b>{group}</b>
              <ul role="group" aria-label={group}>
                {items.map((i) => {
                  const n = found.indexOf(i)
                  return (
                    <li key={i.name} id={`${id}-${n}`} role="option" aria-selected={n === active}
                      onMouseEnter={() => setActive(n)}
                      onMouseDown={(e) => { e.preventDefault(); pick(i.name, e.currentTarget.closest('.combo').querySelector('input')) }}>
                      {shown(i.name)}
                    </li>
                  )
                })}
              </ul>
            </li>
          ))}
          {!found.length && <li className="empty">맞는 업종이 없어요</li>}
        </ul>
      )}
    </div>
  )
}
