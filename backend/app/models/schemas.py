from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    address: str = Field(..., description="Ethereum wallet address (0x...) or 'demo'")
    mode: Literal["demo_synthetic", "etherscan"] = Field(
        default="demo_synthetic",
        description="Use 'demo_synthetic' for clearly labelled made-up demo case or 'etherscan' for live API.",
    )
    max_hops: int = Field(default=3, ge=1, le=4, description="Hop depth for fund tracing (1-4).")
    api_key: Optional[str] = Field(default=None, description="Optional Etherscan API key override.")
    title: Optional[str] = Field(default=None, description="Optional investigation case title.")


class FlagDispositionRequest(BaseModel):
    disposition: Literal["worth_investigating", "confirmed", "false_alarm"]
    actor: str = Field(default="Lead Investigator", max_length=128)


class CaseNoteRequest(BaseModel):
    note_text: str = Field(..., min_length=2, max_length=4000)
    author: str = Field(default="Lead Investigator", max_length=128)


class TraceFundsRequest(BaseModel):
    source_address: Optional[str] = None
    max_hops: int = Field(default=4, ge=1, le=4)
    min_eth: float = Field(default=0.0, ge=0.0)


class AISummaryRequest(BaseModel):
    actor: str = Field(default="Lead Investigator", max_length=128)
