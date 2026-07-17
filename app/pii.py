import re
import logging
from typing import Tuple
from .config import settings

logger = logging.getLogger(__name__)

# Basic mock local regex for PII (emails, fake SSN/national IDs)
EMAIL_REGEX = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
ID_REGEX = r"\b\d{5}-\d{7}-\d\b|\b\d{3}-\d{2}-\d{4}\b"

def _redact_local(text: str) -> Tuple[str, str]:
    """Redacts PII locally using Regex."""
    original_text = text
    text = re.sub(EMAIL_REGEX, "[REDACTED_EMAIL]", text)
    text = re.sub(ID_REGEX, "[REDACTED_ID]", text)
    
    # Simple dictionary for known dummy names to redact
    names_to_redact = ["Amira Khan", "Elena Park", "Sarah Jenkins"]
    for name in names_to_redact:
        text = text.replace(name, "[REDACTED_NAME]")
        
    version = "local_regex_v1"
    return text, version

def _redact_gcp(text: str) -> Tuple[str, str]:
    """Redacts PII using Google Cloud Sensitive Data Protection (DLP)."""
    try:
        from google.cloud import dlp_v2
        
        project = settings.google_cloud_project
        if not project:
            logger.warning("GCP Project not set, falling back to local redaction")
            return _redact_local(text)
            
        dlp = dlp_v2.DlpServiceClient()
        parent = f"projects/{project}/locations/{settings.google_cloud_location}"
        
        # We redact email addresses, person names, and US/generic identifiers
        inspect_config = {
            "info_types": [
                {"name": "EMAIL_ADDRESS"},
                {"name": "PERSON_NAME"},
                {"name": "US_SOCIAL_SECURITY_NUMBER"},
                {"name": "IP_ADDRESS"},
            ],
            "min_likelihood": dlp_v2.Likelihood.LIKELIHOOD_UNSPECIFIED,
            "limits": {"max_findings_per_request": 0},
        }
        
        deidentify_config = {
            "info_type_transformations": {
                "transformations": [
                    {
                        "primitive_transformation": {
                            "replace_with_info_type_config": {}
                        }
                    }
                ]
            }
        }
        
        item = {"value": text}
        
        response = dlp.deidentify_content(
            request={
                "parent": parent,
                "deidentify_config": deidentify_config,
                "inspect_config": inspect_config,
                "item": item,
            }
        )
        return response.item.value, "gcp_dlp_v1"
        
    except Exception as e:
        logger.error(f"GCP DLP failed: {e}. Falling back to local redaction.")
        return _redact_local(text)

def redact_text(text: str) -> Tuple[str, str]:
    """
    Returns (redacted_text, redaction_version).
    """
    if settings.pii_provider == "gcp_dlp":
        return _redact_gcp(text)
    return _redact_local(text)
