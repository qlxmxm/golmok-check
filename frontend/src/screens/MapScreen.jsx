import { useState } from 'react'
import Evaluation from '../Evaluation.jsx'
import Heatmap from '../Heatmap.jsx'
import Overview from '../Overview.jsx'
import { Header } from '../ui.jsx'

export default function MapScreen({ active, industries, account }) {
  const [mode, setMode] = useState('overview')
  // 방식마다 고른 곳을 따로 기억한다. 결과는 페이지를 옮기지 않고 아래에 펼친다
  const [picked, setPicked] = useState({})
  const pick = (industry, place) => setPicked((all) => ({ ...all, [mode]: { industry, ...place } }))
  return (
    <>
      <Header title="지도" />
      <div className="screen">
        <div className="segment" role="group" aria-label="지도 종류">
          <button type="button" aria-pressed={mode === 'overview'} onClick={() => setMode('overview')}>위치로 업종 보기</button>
          <button type="button" aria-pressed={mode === 'heat'} onClick={() => setMode('heat')}>등급 지도</button>
        </div>
        <div hidden={mode !== 'overview'}>
          {/* 숨겨진 동안에는 지도를 그리지 않는다 */}
          <Overview active={active && mode === 'overview'} onDetail={pick} />
        </div>
        {active && mode === 'heat' && <Heatmap industries={industries} onPick={pick} />}
        {active && picked[mode] && (
          <Evaluation request={picked[mode]} industries={industries} account={account} />
        )}
      </div>
    </>
  )
}
