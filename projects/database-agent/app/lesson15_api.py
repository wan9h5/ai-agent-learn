"""S5-03：RAG 问答 HTTP 接口。"""

from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.lesson06 import ModelCallError, ModelConfigurationError
from app.lesson13 import EmbeddingConfigurationError
from app.lesson14 import IndexLoadError, RetrievalServiceError
from app.lesson15 import RAGQualityError, RAGResponse, run_rag


app = FastAPI(title="Database Agent - S5-03")


class RAGRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    candidate_k: int = Field(default=8, gt=0)
    top_n: int = Field(default=3, gt=0)
    rerank: bool = True


@app.post("/rag/ask", response_model=RAGResponse)
def ask(body: RAGRequest) -> RAGResponse:
    try:
        return run_rag(
            body.query,
            candidate_k=body.candidate_k,
            top_n=body.top_n,
            rerank=body.rerank,
        )
    except (IndexLoadError, EmbeddingConfigurationError, ModelConfigurationError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except ModelCallError as exc:
        status_code = 504 if exc.category.value == "timeout" else 502
        raise HTTPException(status_code=status_code, detail=exc.public_message) from None
    except (RetrievalServiceError, RAGQualityError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
