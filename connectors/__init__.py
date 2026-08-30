"""Jurisdiction-specific official-guidance connectors."""

from connectors.base import ConnectorAnswer
from connectors.canada_health import CanadaHealthConnector
from connectors.us_fda import USFDAConnector


def connector_for_country(
    requested_country: str,
    patient_search_country: str,
):
    """Return the requested connector while preserving the patient's country."""

    normalized = requested_country.strip().casefold()
    if normalized in {"united states", "united states of america", "us", "usa"}:
        return USFDAConnector(patient_search_country)
    if normalized == "canada":
        return CanadaHealthConnector(patient_search_country)
    raise ValueError(f"No guidance connector is implemented for {requested_country!r}")


__all__ = [
    "CanadaHealthConnector",
    "ConnectorAnswer",
    "USFDAConnector",
    "connector_for_country",
]

