"""
Email Finder — DNS MX + SMTP Verification
==========================================
Completely free. No API keys. Works in three modes:

  1. SMTP-verified  — mail server responds 250 to RCPT TO (high confidence)
  2. Catch-all      — domain accepts any address; returns top HR prefixes as "likely"
  3. Unreachable    — port 25 blocked / connection refused; returns top prefixes as "suggested"

Pipeline:
  company + apply_url
    → extract domain (from URL or company name slug)
    → DNS MX lookup
    → catch-all probe (fake address)
    → SMTP verify each HR prefix (stop at MAX_VALID)
    → return verified + suggested lists
"""

import dns.resolver
import smtplib
import socket
import time
import re
import logging
from dataclasses import dataclass, asdict
from typing import Optional, List
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# ── Tuning ─────────────────────────────────────────────────────────────────
SMTP_TIMEOUT   = 6     # seconds per connection attempt
SMTP_DELAY     = 0.4   # seconds between checks (avoid rate limits)
MAX_VALID      = 3     # stop after this many verified hits
SMTP_HELO      = "smartcv-check.local"
SMTP_FROM      = "noreply@smartcv-check.local"

# ── HR email prefixes — priority-ordered ──────────────────────────────────
# Group A: checked first, highest HR signal
_PREFIXES_A = [
    "hr", "careers", "recruitment", "jobs", "hiring",
    "talent", "people", "recruiter", "apply",
]

# Group B: checked second
_PREFIXES_B = [
    "humanresources", "human.resources", "hr.team",
    "talentacquisition", "ta", "work", "joinus",
    "staffing", "resumes", "cv", "applications",
    "vacancies", "employment",
]

# Group C: generic contact fallback (only tried if A+B yield nothing)
_PREFIXES_C = [
    "info", "contact", "admin", "general",
]

ALL_PREFIXES = _PREFIXES_A + _PREFIXES_B + _PREFIXES_C

# ── Job board domains (skip URL extraction for these) ─────────────────────
_JOB_BOARDS = {
    "linkedin.com", "indeed.com", "glassdoor.com", "greenhouse.io",
    "lever.co", "workable.com", "smartrecruiters.com", "jobvite.com",
    "taleo.net", "icims.com", "myworkdayjobs.com", "jobs.google.com",
    "bayt.com", "naukrigulf.com", "ziprecruiter.com", "monster.com",
    "careers.google.com",
}

# ── Data types ─────────────────────────────────────────────────────────────
@dataclass
class EmailResult:
    email:      str
    status:     str   # "verified" | "likely" | "suggested"
    confidence: str   # "high" | "medium" | "low"


# ── Domain extraction ──────────────────────────────────────────────────────

def extract_domain(company: str, apply_url: str = "") -> str:
    """
    Return the best-guess company email domain.
    Prefers the apply URL hostname if it's not a job board.
    Falls back to slugifying the company name.
    """
    if apply_url:
        try:
            host = urlparse(apply_url).netloc.lower().lstrip("www.").split(":")[0]
            # strip subdomain patterns like "careers.neom.com" → keep as-is (it IS the company)
            base = ".".join(host.split(".")[-2:]) if host.count(".") >= 2 else host
            root = ".".join(host.split(".")[-3:]) if host.endswith(".com.sa") or host.endswith(".co.uk") else base
            if root and root not in _JOB_BOARDS and "." in root:
                return host  # keep full host (e.g. careers.neom.com → may still deliver)
        except Exception:
            pass

    slug = re.sub(r"[^a-z0-9]", "", company.lower())
    return f"{slug}.com"


# ── DNS MX lookup ──────────────────────────────────────────────────────────

def _get_mx(domain: str) -> Optional[str]:
    """Return the primary MX hostname, or the domain itself if no MX record."""
    try:
        recs = dns.resolver.resolve(domain, "MX")
        return str(sorted(recs, key=lambda r: r.preference)[0].exchange).rstrip(".")
    except dns.resolver.NoAnswer:
        # No MX → mail handled by A record
        try:
            dns.resolver.resolve(domain, "A")
            return domain
        except Exception:
            return None
    except Exception:
        return None


# ── SMTP single-email check ────────────────────────────────────────────────

def _smtp_check(email: str, mx: str) -> Optional[int]:
    """
    Returns SMTP response code from RCPT TO, or None on connection failure.
    250 = accepted, 550/551 = rejected, 452 = temp-reject, None = unreachable.
    """
    try:
        s = smtplib.SMTP(timeout=SMTP_TIMEOUT)
        s.connect(mx, 25)
        s.helo(SMTP_HELO)
        s.mail(SMTP_FROM)
        code, _ = s.rcpt(email)
        try:
            s.quit()
        except Exception:
            pass
        return code
    except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected,
            socket.timeout, ConnectionRefusedError, OSError):
        return None
    except Exception:
        return None


def _is_catch_all(mx: str, domain: str) -> bool:
    """Probe with a guaranteed-fake address to detect catch-all domains."""
    fake = f"zzz.no.such.user.99887766@{domain}"
    code = _smtp_check(fake, mx)
    return code == 250


# ── Main pipeline ──────────────────────────────────────────────────────────

def find_hr_emails(company: str, apply_url: str = "") -> dict:
    """
    Full pipeline:
      extract domain → MX lookup → catch-all probe → SMTP verify prefixes

    Returns:
      {
        "domain":           str,
        "mx_host":          str | None,
        "is_catch_all":     bool,
        "unreachable":      bool,
        "verified_emails":  [{"email", "status", "confidence"}],
        "suggested_emails": [{"email", "status", "confidence"}],
      }
    """
    domain = extract_domain(company, apply_url)

    result = {
        "domain":           domain,
        "mx_host":          None,
        "is_catch_all":     False,
        "unreachable":      False,
        "verified_emails":  [],
        "suggested_emails": [],
    }

    # ── Step 1: MX lookup ─────────────────────────────────────────────────
    mx = _get_mx(domain)
    if not mx:
        result["unreachable"] = True
        result["suggested_emails"] = [
            asdict(EmailResult(f"{p}@{domain}", "suggested", "low"))
            for p in _PREFIXES_A
        ]
        return result

    result["mx_host"] = mx

    # ── Step 2: Catch-all probe ───────────────────────────────────────────
    if _is_catch_all(mx, domain):
        result["is_catch_all"] = True
        result["suggested_emails"] = [
            asdict(EmailResult(f"{p}@{domain}", "likely", "medium"))
            for p in _PREFIXES_A
        ]
        return result

    # ── Step 3: SMTP verify each prefix ──────────────────────────────────
    unreachable_count = 0
    for prefix in ALL_PREFIXES:
        if len(result["verified_emails"]) >= MAX_VALID:
            break

        email = f"{prefix}@{domain}"
        time.sleep(SMTP_DELAY)
        code = _smtp_check(email, mx)

        if code is None:
            unreachable_count += 1
            if unreachable_count >= 3:
                # Server is not responding — switch to suggested mode
                result["unreachable"] = True
                result["suggested_emails"] = [
                    asdict(EmailResult(f"{p}@{domain}", "suggested", "low"))
                    for p in _PREFIXES_A
                    if {"email": f"{p}@{domain}"} not in [
                        {"email": v["email"]} for v in result["verified_emails"]
                    ]
                ]
                break
        elif code == 250:
            result["verified_emails"].append(
                asdict(EmailResult(email, "verified", "high"))
            )
        # 550/551 = definitively invalid → skip silently

    # If SMTP worked but found nothing, still suggest top prefixes
    if not result["verified_emails"] and not result["suggested_emails"]:
        result["suggested_emails"] = [
            asdict(EmailResult(f"{p}@{domain}", "suggested", "low"))
            for p in _PREFIXES_A[:5]
        ]

    return result


# ── Saudi .com.sa domain variant ──────────────────────────────────────────

def find_hr_emails_with_sa_variant(company: str, apply_url: str = "") -> dict:
    """
    Run find_hr_emails. If the primary domain yields nothing verified,
    also try the .com.sa variant for Saudi context.
    Merges results, deduplicating by email.
    """
    primary = find_hr_emails(company, apply_url)

    # Only try .com.sa if primary domain ends in .com and yielded no verified emails
    if (not primary["verified_emails"]
            and primary["domain"].endswith(".com")
            and not apply_url):
        sa_domain = primary["domain"][:-4] + ".com.sa"
        sa = find_hr_emails(company + " .com.sa override", "")
        # Manually set domain for sa run
        sa_result = find_hr_emails.__wrapped__(sa_domain) if hasattr(find_hr_emails, "__wrapped__") else None
        if sa_result is None:
            # Just do a direct run with the .com.sa domain slug override
            sa_result = _run_for_domain(sa_domain)
        if sa_result and sa_result["verified_emails"]:
            primary["verified_emails"] = sa_result["verified_emails"]
            primary["domain"] = sa_domain
            primary["mx_host"] = sa_result["mx_host"]

    return primary


def _run_for_domain(domain: str) -> dict:
    """Internal helper — run the pipeline directly for a known domain."""
    result = {
        "domain":           domain,
        "mx_host":          None,
        "is_catch_all":     False,
        "unreachable":      False,
        "verified_emails":  [],
        "suggested_emails": [],
    }
    mx = _get_mx(domain)
    if not mx:
        result["unreachable"] = True
        return result
    result["mx_host"] = mx
    if _is_catch_all(mx, domain):
        result["is_catch_all"] = True
        result["suggested_emails"] = [
            asdict(EmailResult(f"{p}@{domain}", "likely", "medium"))
            for p in _PREFIXES_A
        ]
        return result
    for prefix in _PREFIXES_A:
        if len(result["verified_emails"]) >= MAX_VALID:
            break
        email = f"{prefix}@{domain}"
        time.sleep(SMTP_DELAY)
        code = _smtp_check(email, mx)
        if code == 250:
            result["verified_emails"].append(
                asdict(EmailResult(email, "verified", "high"))
            )
    return result
