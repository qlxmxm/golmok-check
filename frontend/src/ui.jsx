import { Component, useRef } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router'

const ICONS = {
  search: <path d="M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zm5 12 4 4" />,
  map: <path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zm0 0v14m6-12v14" />,
  star: <path d="m12 4 2.5 5 5.5.8-4 3.9 1 5.5-5-2.6-5 2.6 1-5.5-4-3.9 5.5-.8z" />,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21c1-5 15-5 16 0" /></>,
}
export const Icon = ({ name }) => <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>

const TABS = [['/', 'search', '평가'], ['/map', 'map', '지도'], ['/saved', 'star', '저장'], ['/more', 'user', '내 정보']]

export function TabBar() {
  const { pathname, search } = useLocation()
  // 다른 탭에 다녀와도 보던 평가 결과로 돌아간다. 평가 탭에서 한 번 더 누르면 처음 화면이 된다
  const last = useRef('')
  if (pathname === '/') last.current = search
  return (
    <nav className="tabbar">
      {TABS.map(([to, icon, label]) => (
        <NavLink key={to} to={to === '/' && pathname !== '/' ? `/${last.current}` : to} end={to === '/'}><Icon name={icon} />{label}</NavLink>
      ))}
    </nav>
  )
}

export function Header({ title, back, action }) {
  const navigate = useNavigate()
  return (
    <header className="bar-top">
      {back ? (
        // 주소를 바로 열어 돌아갈 곳이 없으면 첫 화면으로 간다
        <button type="button" className="icon-button" aria-label="뒤로" onClick={() => (window.history.state?.idx ? navigate(-1) : navigate('/'))}>‹</button>
      ) : <span />}
      <h1>{title}</h1>
      {action ?? <span />}
    </header>
  )
}

export const Skeleton = () => (
  <div className="screen" role="status" aria-label="확인하는 중">
    {[120, 90, 90, 90].map((height, i) => <div key={i} className="card skeleton" style={{ height }} />)}
  </div>
)

export class ErrorBoundary extends Component {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="screen">
        <p className="note">화면을 불러오지 못했어요.</p>
        <button type="button" onClick={() => window.location.reload()}>다시 불러오기</button>
      </div>
    )
  }
}
