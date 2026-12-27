"""실행: uvicorn app.main:app --app-dir backend --port 8010"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, model_validator

from .areas import Areas
from .batch import MAX_BYTES, BatchError, evaluate_file
from .guide import batch_summary, make_guide
from .heatmap import STEP_LAT, STEP_LON, heatmap
from .llm import Watsonx
from .rag import Advisor
from .service import DISCLAIMER, ROOT, Evaluator

AREAS = ROOT / "models" / "areas.npz"


class LocationRequest(BaseModel):
    address: str | None = Field(None, max_length=200)
    lat: float | None = Field(None, ge=33, le=39)
    lon: float | None = Field(None, ge=124, le=132)

    @model_validator(mode="after")
    def need_location(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat 과 lon 은 함께 보내야 해요")
        if not self.address and self.lat is None:
            raise ValueError("address 또는 lat/lon 중 하나가 필요해요")
        return self


class EvaluateRequest(LocationRequest):
    industry: str
    area: float | None = Field(None, gt=0, le=10000, description="면적(㎡), 선택")


def create_app(load=Evaluator, ai=Watsonx.from_env):
    @asynccontextmanager
    async def lifespan(app):
        app.state.evaluator = load()
        app.state.areas = Areas(AREAS) if AREAS.exists() else None  # 없으면 상권 통계만 빠진다
        app.state.evaluator.areas = app.state.areas
        client = ai()
        app.state.advisor = Advisor(client) if client else None
        yield

    app = FastAPI(title="골목체크 API", lifespan=lifespan)

    @app.get("/health")
    def health(request: Request):
        return {"ok": True, "data_as_of": request.app.state.evaluator.as_of.date().isoformat()}

    @app.get("/industries")
    def industries(request: Request):
        ev = request.app.state.evaluator
        return [{"name": n, "group": r["group"], "graded": n in ev.meta["graded_industries"]}
                for n, r in ev.industries.items()]

    @app.post("/evaluate")
    def evaluate(body: EvaluateRequest, request: Request):
        ev = request.app.state.evaluator
        if body.industry not in ev.industries:
            raise HTTPException(404, "알 수 없는 업종이에요")
        result = ev.evaluate(**body.model_dump())
        areas = request.app.state.areas
        # 상권 통계. 등급 결과의 화면은 연도별 표만 보여 준다 (등급 옆에 다른 비율이 있으면 헷갈린다)
        trade = None
        if areas and result["status"] in ("graded", "stats_only", "insufficient"):
            trade = areas.report(result["location"], body.industry)
        return {**result, "guide": make_guide(result), "trade_area": trade}

    # AI 설명은 따로 부른다. 결과는 먼저 보여 주고, 서버가 다시 계산한 값만 AI 에 보낸다.
    @app.post("/guide")
    def guide(body: EvaluateRequest, request: Request):
        ev, advisor = request.app.state.evaluator, request.app.state.advisor
        if body.industry not in ev.industries:
            raise HTTPException(404, "알 수 없는 업종이에요")
        answer = advisor.explain(ev, ev.evaluate(**body.model_dump())) if advisor else None
        return {"ai": answer}

    @app.post("/address")
    def address(body: LocationRequest, request: Request):
        if body.lat is None:
            raise HTTPException(422, "lat 과 lon 이 필요해요")
        return request.app.state.evaluator.nearest_address(body.lat, body.lon)

    # 위치만으로 모든 업종의 상황. 순위를 매기지 않고 업종 설정 순서 그대로 준다.
    @app.post("/overview")
    def overview(body: LocationRequest, request: Request):
        ev = request.app.state.evaluator
        found, problem = ev.locate(body.address, body.lat, body.lon)
        out = {"location": None, "rows": [], "notes": [], "data_as_of": ev.as_of.date().isoformat(),
               "disclaimer": DISCLAIMER}
        if found is None:
            return {**out, "notes": [problem]}
        for name, info in ev.industries.items():
            r = ev.evaluate(name, **body.model_dump())
            out["location"] = r["location"]
            out["rows"].append({"industry": name, "group": info["group"], "status": r["status"], "grade": r["grade"],
                                "sample_count": r["sample_count"], "industry_trend": r["industry_trend"],
                                "nearby_open": r["nearby"] and r["nearby"]["open"]})
        if out["location"]["accuracy"] == "동 단위":
            out["notes"].append("위치 정확도: 동 단위. 번지를 확인할 수 없어 동의 가운데 지점으로 계산했어요.")
        areas = request.app.state.areas
        out["trade_area"] = areas.report(out["location"]) if areas else None
        return out

    @app.get("/heatmap")
    def heat(industry: str, request: Request):
        ev = request.app.state.evaluator
        if industry not in ev.meta["graded_industries"]:
            raise HTTPException(404, "등급을 내는 업종만 지도로 볼 수 있어요")
        if industry not in ev.heatmaps:
            ev.heatmaps[industry] = heatmap(ev, industry)
        flat = industry in ev.meta["flat_industries"]
        return {"industry": industry, "step": [STEP_LAT, STEP_LON], "cells": ev.heatmaps[industry],
                "notes": ["이 업종은 위치에 따른 차이를 구분하기 어려워요."] if flat else [],
                "data_as_of": ev.as_of.date().isoformat(), "disclaimer": DISCLAIMER}

    # 파일은 요청 본문 그대로 받는다. multipart 업로드와 달리 임시 파일이 생기지 않는다.
    @app.post("/batch")
    async def batch(request: Request, industry: str):
        ev = request.app.state.evaluator
        if industry not in ev.industries:
            raise HTTPException(404, "알 수 없는 업종이에요")
        content = bytearray()
        async for chunk in request.stream():
            content += chunk
            if len(content) > MAX_BYTES:
                raise HTTPException(413, "파일이 너무 커요. 1MB 이하로 올려 주세요.")
        try:
            result = await run_in_threadpool(evaluate_file, ev, bytes(content), industry)
        except BatchError as e:
            raise HTTPException(422, str(e))
        return {**result, "summary": batch_summary(result["rows"]),
                "data_as_of": ev.as_of.date().isoformat(), "disclaimer": DISCLAIMER}

    return app


app = create_app()
