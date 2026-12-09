"""S5-02：供本地练习与后续 RAG 流程调用的检索接口。"""

from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from app.lesson13 import EmbeddingConfigurationError
from app.lesson14 import (
    DEFAULT_CANDIDATE_K,
    DEFAULT_TOP_N,
    IndexLoadError,
    RetrievalServiceError,
    SearchResult,
    run_search,
)


app = FastAPI(title="Database Agent - S5-02")


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    candidate_k: int = Field(default=DEFAULT_CANDIDATE_K, gt=0, strict=True)
    top_n: int = Field(default=DEFAULT_TOP_N, gt=0, strict=True)
    rerank: bool = True


@app.post("/retrieval/search", response_model=SearchResult, response_model_exclude_none=True)
def search(body: SearchRequest) -> SearchResult:
    try:
        return run_search(
            body.query,
            candidate_k=body.candidate_k,
            top_n=body.top_n,
            rerank=body.rerank,
        )
    except (IndexLoadError, EmbeddingConfigurationError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except RetrievalServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
