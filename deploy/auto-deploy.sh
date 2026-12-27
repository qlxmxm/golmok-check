#!/bin/bash
# 서버에서 2분마다 실행한다. main 에 새 커밋이 있고 GitHub 테스트(ci)를 통과했으면 반영한다.
# 새 버전이 뜨지 않으면 이전 버전으로 되돌린다. GitHub 에 비밀값을 둘 필요가 없다.
set -euo pipefail

REPO=qlxmxm/golmok-check
APP=/home/ubuntu/golmok-check
STATE=/home/ubuntu/.golmok-deploy

# 저장소에서 받은 커밋의 ci 결과: success, failure, waiting
ci_result() {
  curl -fsS -m 20 "https://api.github.com/repos/$REPO/actions/runs?head_sha=$1&event=push&branch=main" |
    python3 -c '
import json, sys
runs = [r for r in json.load(sys.stdin)["workflow_runs"] if r["name"] == "ci"]
if not runs or runs[0]["status"] != "completed":
    print("waiting")
else:
    print("success" if runs[0]["conclusion"] == "success" else "failure")
'
}

start() {
  docker compose up -d --build --wait --wait-timeout 180 &&
    curl -fsS -m 20 --retry 5 --retry-delay 3 --retry-all-errors -o /dev/null http://127.0.0.1/api/health
}

main() {
  mkdir -p "$STATE"
  cd "$APP"
  git fetch -q origin main
  new=$(git rev-parse origin/main)
  old=$(cat "$STATE/deployed" 2>/dev/null || git rev-parse HEAD)
  [ "$new" = "$old" ] && return 0
  [ "$new" = "$(cat "$STATE/failed" 2>/dev/null)" ] && return 0

  case $(ci_result "$new") in
    waiting) return 0 ;;
    failure) echo "$new" > "$STATE/failed"; echo "테스트 실패라 반영하지 않음: $new"; return 0 ;;
  esac

  echo "반영 시작: $old -> $new"
  git checkout -q --detach "$new"
  if start; then
    echo "$new" > "$STATE/deployed"
    docker image prune -f > /dev/null
    echo "반영 완료: $new"
  else
    echo "$new" > "$STATE/failed"
    echo "반영 실패, 되돌림: $old"
    git checkout -q --detach "$old"
    start
    return 1
  fi
}

# 실행 중에 이 파일이 새 버전으로 바뀌어도 안전하도록 한 번에 읽고 끝낸다
main; exit
