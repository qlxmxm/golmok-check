import { Link } from 'react-router'
import { login, logout } from '../account.js'
import { Header } from '../ui.jsx'

export default function More({ account }) {
  return (
    <>
      <Header title="내 정보" />
      <div className="screen">
        {account?.config && (
          <div className="card">
            <p>{account.user ? '로그인되어 있어요.' : '로그인하면 후보지를 저장할 수 있어요.'}</p>
            <button type="button" className="primary" onClick={() => (account.user ? logout : login)(account.config)}>
              {account.user ? '로그아웃' : '로그인'}
            </button>
          </div>
        )}
        <Link className="card row" to="/overview"><span><b>위치로 업종 보기</b><small>한 위치의 업종별 상황</small></span>›</Link>
        <Link className="card row" to="/batch"><span><b>파일로 여러 곳</b><small>CSV·엑셀로 최대 50곳</small></span>›</Link>
        <div className="card">
          <b>데이터 안내</b>
          <p className="muted">서울 열린데이터광장의 인허가·상권분석 정보를 사용해요. 과거 이력에 바탕한 참고 자료이며 결과를 보장하지 않아요.</p>
        </div>
      </div>
    </>
  )
}
