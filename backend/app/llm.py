"""IBM watsonx.ai 호출(채팅·임베딩). 키는 환경변수나 .env 에서만 읽고 출력하지 않는다.

LLM_ENABLED=true 이고 키·프로젝트·주소가 모두 있을 때만 켜진다. 아니면 앱은 AI 없이 동작한다.
설정 확인: cd backend && python -m app.llm
"""
import datetime
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "2024-10-17"  # watsonx API 의 version 값
IAM_URL = "https://iam.cloud.ibm.com/identity/token"
CHAT_MODEL = "ibm/granite-4-h-small"
EMBED_MODEL = "ibm/granite-embedding-278m-multilingual"
NAMES = ("LLM_ENABLED", "LLM_DAILY_LIMIT", "WATSONX_API_KEY", "WATSONX_PROJECT_ID", "WATSONX_URL",
         "WATSONX_CHAT_MODEL", "WATSONX_EMBED_MODEL")


def settings(env_file=Path(__file__).resolve().parents[2] / ".env"):
    """환경변수가 먼저이고, 없으면 .env 의 같은 이름을 쓴다."""
    found = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() in NAMES:
                found[name.strip()] = value.strip().strip("\"'")
    found.update({n: os.environ[n] for n in NAMES if os.environ.get(n)})
    return found


class Watsonx:
    def __init__(self, conf):
        self.key, self.project = conf["WATSONX_API_KEY"], conf["WATSONX_PROJECT_ID"]
        self.url = conf["WATSONX_URL"].rstrip("/")
        self.chat_model = conf.get("WATSONX_CHAT_MODEL") or CHAT_MODEL
        self.embed_model = conf.get("WATSONX_EMBED_MODEL") or EMBED_MODEL
        self.daily_limit = int(conf.get("LLM_DAILY_LIMIT") or 50)
        self._token, self._expires = None, 0
        self._day, self._used = None, 0
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls):
        conf = settings()
        ready = all(conf.get(n) for n in ("WATSONX_API_KEY", "WATSONX_PROJECT_ID", "WATSONX_URL"))
        return cls(conf) if ready and conf.get("LLM_ENABLED", "").lower() == "true" else None

    @staticmethod
    def send(request, timeout=20):
        with urllib.request.urlopen(request, timeout=timeout) as res:
            return json.load(res)

    def token(self):
        if time.time() > self._expires:
            body = urllib.parse.urlencode(
                {"grant_type": "urn:ibm:params:oauth:grant-type:apikey", "apikey": self.key}).encode()
            got = self.send(urllib.request.Request(
                IAM_URL, body, {"Content-Type": "application/x-www-form-urlencoded"}))
            self._token, self._expires = got["access_token"], time.time() + got.get("expires_in", 3600) - 300
        return self._token

    def post(self, path, payload):
        request = urllib.request.Request(
            f"{self.url}{path}?version={VERSION}",
            json.dumps({**payload, "project_id": self.project}).encode("utf-8"),
            {"Content-Type": "application/json", "Authorization": f"Bearer {self.token()}"})
        return self.send(request)

    def take(self):
        """하루 사용 상한. 넘으면 False."""
        with self._lock:
            today = datetime.date.today()
            if today != self._day:
                self._day, self._used = today, 0
            if self._used >= self.daily_limit:
                return False
            self._used += 1
            return True

    def embed(self, texts):
        got = self.post("/ml/v1/text/embeddings", {"model_id": self.embed_model, "inputs": list(texts)})
        return [r["embedding"] for r in got["results"]]

    def chat(self, system, user):
        got = self.post("/ml/v1/text/chat", {
            "model_id": self.chat_model, "max_tokens": 500, "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        return got["choices"][0]["message"]["content"]


def check():
    """키가 동작하는지, 어떤 모델을 쓸 수 있는지 확인한다. 비밀값은 출력하지 않는다."""
    conf = settings()
    print("설정된 항목:", ", ".join(n for n in NAMES if conf.get(n)) or "없음")
    client = Watsonx.from_env()
    if not client:
        print("AI 가 꺼져 있어요. .env 에 LLM_ENABLED=true 와 WATSONX_API_KEY, WATSONX_PROJECT_ID, WATSONX_URL 이 필요해요.")
        return
    for kind, name in (("function_text_chat", "채팅"), ("function_embedding", "임베딩")):
        query = urllib.parse.urlencode({"version": VERSION, "filters": kind, "limit": 200})
        got = client.send(urllib.request.Request(f"{client.url}/ml/v1/foundation_model_specs?{query}"))
        print(f"{name} 모델:", ", ".join(m["model_id"] for m in got["resources"]))
    print("임베딩 확인:", len(client.embed(["확인"])[0]), "차원", client.embed_model)
    print("채팅 확인:", client.chat("한 단어로만 답해.", "'확인'이라고 답해.")[:20], client.chat_model)


if __name__ == "__main__":
    check()
