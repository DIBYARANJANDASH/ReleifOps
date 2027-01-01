from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.domain.enums import Provenance


class Contract(BaseModel):
    """Base for all contracts. Unknown fields are rejected, so malformed input fails loudly."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class GeoPoint(Contract):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class SourceRef(Contract):
    """Where a value came from."""

    source_type: str = Field(min_length=1)  # report, evidence, incident, resource
    source_id: str = Field(min_length=1)
    provenance: Provenance
    recorded_at: AwareDatetime
