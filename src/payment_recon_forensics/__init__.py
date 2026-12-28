"""Deterministic multi-rail payment reconciliation forensics package.

Exposes the core models, policy loader, SQLite reconciliation runner,
six-class fault classifier, prevalence/resolution-floor calculator, and
offline Oracle/SQL Server SQL dialect wire adapter.
"""

from payment_recon_forensics.config import ReconPolicy, load_policy
from payment_recon_forensics.engine import run_forensics_audit
from payment_recon_forensics.models import AuditReport, FaultClass, FaultFinding

__all__ = [
    "AuditReport",
    "FaultClass",
    "FaultFinding",
    "ReconPolicy",
    "load_policy",
    "run_forensics_audit",
]
__version__ = "1.0.0"
