#!/usr/bin/env python3
"""
run_aegis.py
M1: Foundation & Core Prototype ("Offline Brain")

Usage:
    python run_aegis.py --input data.json
"""

import argparse
import json
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Tuple, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

# -------------------------
# Configuration / Constants
# -------------------------
API_510_MAX_INTERVAL_YEARS = 10.0  # example max allowed interval by API 510 (prototype)
DAYS_PER_YEAR = 365.0

# -------------------------
# Utility dataclasses
# -------------------------
@dataclass
class InspectionRecord:
    date: datetime
    thickness: float

@dataclass
class RULResult:
    corrosion_rate_mm_per_year: float
    corrosion_rate_mm_per_day: float
    last_thickness_mm: float
    predicted_thickness_at_requested_date_mm: Optional[float]
    rul_days: Optional[float]
    rul_years: Optional[float]
    model_intercept: float
    model_slope: float

# -------------------------
# Module A: Integrity Assessment
# -------------------------
def parse_inspection_history(history: List[Dict[str, Any]]) -> List[InspectionRecord]:
    records = []
    for rec in history:
        # Accept date strings in ISO format YYYY-MM-DD
        d = datetime.fromisoformat(rec['date'])
        t = float(rec['thickness'])
        records.append(InspectionRecord(date=d, thickness=t))
    # sort by date
    records.sort(key=lambda r: r.date)
    return records

def _dates_to_years_since_first(dates: List[datetime]) -> np.ndarray:
    first = dates[0]
    years = np.array([(d - first).days / DAYS_PER_YEAR for d in dates]).reshape(-1, 1)
    return years

def calculate_rul(inspection_history: List[Dict[str, Any]],
                  t_min: float,
                  requested_end_date: str) -> RULResult:
    """
    Use linear regression on (time, thickness) to estimate corrosion rate (mm/year),
    predict thickness at requested_end_date, and compute RUL (days & years).
    """
    records = parse_inspection_history(inspection_history)
    dates = [r.date for r in records]
    thicknesses = np.array([r.thickness for r in records], dtype=float)

    # convert to years since first measurement for regression
    X = _dates_to_years_since_first(dates)  # shape (n_samples, 1)
    y = thicknesses.reshape(-1, 1)

    # fit linear regression: y = intercept + slope * years
    model = LinearRegression()
    model.fit(X, y)
    slope = float(model.coef_[0][0])      # mm per year (could be negative)
    intercept = float(model.intercept_[0])

    # corrosion rate is the loss of thickness per year => if slope negative, CR = -slope
    corrosion_rate_mm_per_year = -slope if slope < 0 else 0.0
    corrosion_rate_mm_per_day = corrosion_rate_mm_per_year / DAYS_PER_YEAR

    last_thickness = float(thicknesses[-1])

    # compute predicted thickness at requested_end_date
    req_date = datetime.fromisoformat(requested_end_date)
    years_from_first_to_req = (req_date - dates[0]).days / DAYS_PER_YEAR
    predicted_thickness_at_req = float(intercept + slope * years_from_first_to_req)

    # compute RUL in days and years relative to last measurement and t_min
    if corrosion_rate_mm_per_day > 0:
        # time from last thickness down to t_min
        rul_days = (last_thickness - t_min) / corrosion_rate_mm_per_day
        rul_years = rul_days / DAYS_PER_YEAR
    else:
        # zero or negative corrosion rate => infinite RUL (no degradation detected)
        rul_days = None
        rul_years = None

    return RULResult(
        corrosion_rate_mm_per_year=corrosion_rate_mm_per_year,
        corrosion_rate_mm_per_day=corrosion_rate_mm_per_day,
        last_thickness_mm=last_thickness,
        predicted_thickness_at_requested_date_mm=predicted_thickness_at_req,
        rul_days=rul_days,
        rul_years=rul_years,
        model_intercept=intercept,
        model_slope=slope
    )

# -------------------------
# Module B: Simplified Risk Analysis
# -------------------------
def _map_level_to_score(level: str) -> int:
    """Map Low/Medium/High to numeric scores 1/2/3"""
    lvl = level.strip().lower()
    if lvl == 'low':
        return 1
    if lvl == 'medium':
        return 2
    if lvl == 'high':
        return 3
    # default to medium if unknown
    return 2

def calculate_risk(pof_level: str, cof_level: str) -> Dict[str, Any]:
    """
    Simple 3x3 risk matrix: combine PoF and CoF.
    Returns:
      - numeric risk_score (1..9)
      - qualitative risk_level ('Low', 'Medium', 'High')
    """
    pof = _map_level_to_score(pof_level)
    cof = _map_level_to_score(cof_level)
    risk_score = pof * cof  # ranges 1..9

    # map numeric to qualitative
    if risk_score <= 2:
        q = 'Low'
    elif risk_score <= 4:
        q = 'Medium'
    elif risk_score <= 6:
        q = 'High'
    else:
        q = 'Very High'

    return {
        "pof_level": pof_level,
        "cof_level": cof_level,
        "risk_score": risk_score,
        "risk_level": q
    }

# -------------------------
# Module C: Compliance Verification
# -------------------------
def check_compliance(t_min: float,
                     predicted_thickness_at_end: float,
                     current_due_date: str,
                     requested_end_date: str) -> Tuple[str, List[str]]:
    """
    Simple compliance checks:
      - If predicted thickness at requested end date <= t_min => reject
      - If requested interval > API_510_MAX_INTERVAL_YEARS => reject
    Returns (status, reasons[])
      status in {'PASS', 'REJECT'}
    """
    reasons = []

    # T-min breach check
    if predicted_thickness_at_end <= t_min:
        reasons.append(f"Predicted thickness at requested date ({predicted_thickness_at_end:.2f} mm) "
                       f"<= Tmin ({t_min:.2f} mm). Breach of Tmin.")
        return "REJECT", reasons

    # interval check
    cur = datetime.fromisoformat(current_due_date)
    req = datetime.fromisoformat(requested_end_date)
    interval_years = (req - cur).days / DAYS_PER_YEAR
    if interval_years > API_510_MAX_INTERVAL_YEARS:
        reasons.append(f"Requested deferral interval ({interval_years:.2f} years) exceeds "
                       f"API 510 maximum of {API_510_MAX_INTERVAL_YEARS:.1f} years.")
        return "REJECT", reasons

    # if no reason to reject
    reasons.append("No compliance rule breached.")
    return "PASS", reasons

# -------------------------
# Final Wrapper
# -------------------------
def aegis_prototype(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Main orchestration: given the JSON-loaded data, run the three modules and
    generate a final decision dictionary.
    """
    # Extract inputs
    asset_tag = data.get('asset_tag')
    t_min = float(data.get('t_min'))
    inspection_history = data.get('inspection_history', [])
    def_req = data.get('deferral_request', {})
    current_due_date = def_req.get('current_due_date')
    requested_end_date = def_req.get('requested_end_date')

    # Basic sanity checks
    if not inspection_history or not current_due_date or not requested_end_date:
        return {
            "error": "Missing required fields (inspection_history/current_due_date/requested_end_date)."
        }

    # Module A: Integrity / RUL
    rul_res = calculate_rul(inspection_history, t_min, requested_end_date)

    # For the prototype, we set PoF and CoF via simple heuristics:
    # Map damage mechanism to PoF rough level, and process fluid to CoF rough level.
    damage_mechanism = data.get('damage_mechanism', '').lower()
    pid_service = data.get('pid_service', '')  # optional field

    # heuristic PoF based on damage mechanism
    if 'hic' in damage_mechanism or 'cracking' in damage_mechanism:
        pof_guess = 'High'
    elif 'corrosion' in damage_mechanism or 'sour' in damage_mechanism:
        pof_guess = 'Medium'
    else:
        pof_guess = 'Low'

    # heuristic CoF based on service
    if 'toxic' in pid_service.lower() or 'sour' in pid_service.lower() or 'gas' in pid_service.lower():
        cof_guess = 'High'
    else:
        cof_guess = 'Medium'  # default

    # Module B: Risk
    risk_res = calculate_risk(pof_guess, cof_guess)

    # Module C: Compliance
    comp_status, comp_reasons = check_compliance(
        t_min,
        rul_res.predicted_thickness_at_requested_date_mm,
        current_due_date,
        requested_end_date
    )

    # Final decision logic (simple weighted fusion for prototype)
    # We'll convert qualitative module outputs into a numeric "score"
    # Integrity: if RUL exists and > 0 => good, else negative
    integrity_score = 100 if (rul_res.rul_days is None or (rul_res.rul_days and rul_res.rul_days > 0)) else -100

    # Risk score mapping: lower numeric means worse (we invert so higher is better)
    risk_score_norm = max(0, 100 - (risk_res['risk_score'] - 1) * 25)  # maps 1..9 -> 100..0 roughly

    # Compliance: PASS -> 100, REJECT -> -100
    compliance_score = 100 if comp_status == "PASS" else -100

    # Weighted final score (weights chosen for prototype)
    final_score = 0.5 * integrity_score + 0.3 * risk_score_norm + 0.2 * compliance_score

    # Recommendation
    recommendation = "ACCEPT" if final_score >= 50 and comp_status == "PASS" else "REJECT"

    # Build output
    output = {
        "asset_tag": asset_tag,
        "t_min_mm": t_min,
        "rul": {
            "corrosion_rate_mm_per_year": round(rul_res.corrosion_rate_mm_per_year, 4),
            "corrosion_rate_mm_per_day": round(rul_res.corrosion_rate_mm_per_day, 6),
            "last_thickness_mm": round(rul_res.last_thickness_mm, 3),
            "predicted_thickness_at_requested_date_mm": round(rul_res.predicted_thickness_at_requested_date_mm, 3),
            "rul_days": None if rul_res.rul_days is None else int(rul_res.rul_days),
            "rul_years": None if rul_res.rul_years is None else round(rul_res.rul_years, 3),
            "regression_intercept": round(rul_res.model_intercept, 4),
            "regression_slope_mm_per_year": round(rul_res.model_slope, 6)
        },
        "risk": risk_res,
        "compliance": {
            "status": comp_status,
            "reasons": comp_reasons
        },
        "fusion": {
            "integrity_score": integrity_score,
            "risk_score_norm": risk_score_norm,
            "compliance_score": compliance_score,
            "final_score": round(final_score, 3)
        },
        "recommendation": recommendation
    }

    return output

# -------------------------
# CLI Runner
# -------------------------
def main():
    parser = argparse.ArgumentParser(description="Run AEGIS prototype (M1).")
    parser.add_argument("--input", "-i", required=True, help="Path to input JSON file")
    args = parser.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)

    result = aegis_prototype(data)

    # print JSON result nicely
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
