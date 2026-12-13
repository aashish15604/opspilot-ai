from typing import Literal

from pydantic import BaseModel, Field, model_validator

# Mirrors the cap in the remediation tool. The tool enforces it again at execution time.
MAX_POOL_SIZE = 40


class Diagnosis(BaseModel):
    root_cause: str = Field(min_length=10)
    evidence: list[str] = Field(min_length=1)
    citations: list[str] = Field(min_length=1)  # each as "Document > Section"
    proposed_action: Literal["increase_pool_size", "escalate_to_human"]
    new_pool_size: int | None = None
    risks: str = Field(min_length=5)
    confidence: Literal["low", "medium", "high"]

    @model_validator(mode="after")
    def _check_action(self):
        if self.proposed_action == "increase_pool_size":
            if self.new_pool_size is None:
                raise ValueError("new_pool_size is required when proposing increase_pool_size")
        elif self.new_pool_size is not None:
            raise ValueError("new_pool_size must be omitted when escalating")
        return self