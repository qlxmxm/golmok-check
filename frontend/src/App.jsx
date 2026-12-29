import { lazy, Suspense, useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router'
import { getIndustries } from './api.js'
import { useAccount } from './hooks.js'
import { ErrorBoundary, Header, Skeleton, TabBar } from './ui.jsx'
import { toPath } from './request.js'
import Home from './screens/Home.jsx'
import More from './screens/More.jsx'
import SavedScreen from './screens/Saved.jsx'

// 지도 라이브러리가 들어가는 화면은 처음 열 때 받는다
const ResultScreen = lazy(() => import('./screens/ResultScreen.jsx'))
const MapScreen = lazy(() => import('./screens/MapScreen.jsx'))
const Overview = lazy(() => import('./Overview.jsx'))
const Batch = lazy(() => import('./Batch.jsx'))

export default function App() {
  const industries = useQuery({ queryKey: ['industries'], queryFn: getIndustries, staleTime: Infinity })
  const account = useAccount()
  const client = useQueryClient()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const list = industries.data ?? []

  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  // 로그인 화면에 다녀오면 보던 화면으로 돌려보낸다
  useEffect(() => {
    if (!account) return
    const back = sessionStorage.getItem('golmok.return')
    sessionStorage.removeItem('golmok.return')
    if (back && account.user) navigate(back, { replace: true })
  }, [account, navigate])

  // 로그인이 만료되면 로그아웃 상태로 되돌린다
  useEffect(() => {
    const expired = () => { client.removeQueries({ queryKey: ['saved'] }); client.invalidateQueries({ queryKey: ['account'] }) }
    window.addEventListener('golmok:expired', expired)
    return () => window.removeEventListener('golmok:expired', expired)
  }, [client])

  // 업종별 보기와 파일 평가는 결과를 보고 돌아와도 남아 있도록 한 번 열면 숨기기만 한다
  const keep = useVisited(pathname)

  return (
    <div className="app">
      {industries.isError && <p className="note banner">서버에 연결하지 못했어요. 잠시 뒤에 다시 시도해 주세요.</p>}
      <ErrorBoundary key={pathname}>
        <Suspense fallback={<Skeleton />}>
          <Routes>
            <Route path="/" element={<Home industries={list} />} />
            <Route path="/result" element={<ResultScreen industries={list} account={account} />} />
            <Route path="/map" element={<MapScreen industries={list} />} />
            <Route path="/saved" element={<SavedScreen account={account} />} />
            <Route path="/more" element={<More account={account} />} />
            <Route path="/overview" element={null} />
            <Route path="/batch" element={null} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          {keep.has('/overview') && (
            <div hidden={pathname !== '/overview'}>
              <Header title="위치로 업종 보기" back />
              <div className="screen">
                <Overview active={pathname === '/overview'}
                  onDetail={(industry, place) => navigate(toPath({ industry, ...place }))} />
              </div>
            </div>
          )}
          {keep.has('/batch') && (
            <div hidden={pathname !== '/batch'}>
              <Header title="파일로 여러 곳" back />
              <div className="screen"><Batch industries={list} /></div>
            </div>
          )}
        </Suspense>
      </ErrorBoundary>
      <TabBar />
    </div>
  )
}

const visited = new Set()
function useVisited(pathname) {
  visited.add(pathname)
  return visited
}
