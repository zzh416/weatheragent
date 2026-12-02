"""Validated input from the trip planning form."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PlanForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    destination: str = Field(min_length=1)
    origin: str = ""
    start_date: date | None = None
    end_date: date | None = None
    budget: float = Field(default=0, ge=0, allow_inf_nan=False)
    travelers: int = Field(default=1, ge=1, le=20)
    notes: str = ""

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("返程日期不能早于出发日期")
        return self

    @property
    def days(self) -> int:
        if self.start_date and self.end_date:
            return (self.end_date - self.start_date).days + 1
        return 5

    def to_intent(self) -> dict:
        start = self.start_date.isoformat() if self.start_date else ""
        end = self.end_date.isoformat() if self.end_date else ""
        return {
            "destination": self.destination.split("，", 1)[0].strip() or self.destination,
            "destination_label": self.destination,
            "origin": self.origin,
            "dates": f"{start}~{end}" if start and end else "",
            "check_in": start,
            "check_out": end,
            "days": self.days,
            "budget": self.budget,
            "travelers": self.travelers,
            "notes": self.notes,
        }

    def describe(self) -> str:
        intent = self.to_intent()
        start = intent["check_in"] or "待定"
        end = intent["check_out"] or "待定"
        return (
            f"目的地：{self.destination}\n出发地：{self.origin or '待定'}\n"
            f"出发日期：{start}\n返程日期：{end}\n"
            f"人数：{self.travelers}\n预算：{self.budget:g} 元\n备注：{self.notes}"
        )
