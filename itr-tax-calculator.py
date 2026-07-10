"""
╔══════════════════════════════════════════════════════════════════╗
║           ITR TAX CALCULATOR — FY 2024-25 (AY 2025-26)           ║
║                    Author: Raj Vardhan Misra                     ║
║                      Finance & AI Analyst                        ║
╚══════════════════════════════════════════════════════════════════╝

Features:
   Old Regime vs New Regime comparison
   Major deductions (80C, 80D, 80E, 80G, HRA, NPS etc.)
   Surcharge & Health + Education Cess calculation
   TDS credit & net payable / refund calculation
   Regime recommendation with reasoning
   Saves detailed PDF-style text report

Usage:
  python itr_tax_calculator.py
"""

# ─────────────────────────────────────────────────────────────────────────────
# IMPORTS
# ─────────────────────────────────────────────────────────────────────────────
import os
import json
from datetime import datetime

# ─────────────────────────────────────────────────────────────────────────────
# TAX SLABS — FY 2024-25
# ─────────────────────────────────────────────────────────────────────────────

OLD_REGIME_SLABS = [
    # (up_to, rate)  — progressive slabs
    (250_000,  0.00),
    (500_000,  0.05),
    (1_000_000, 0.20),
    (float("inf"), 0.30),
]

NEW_REGIME_SLABS = [
    (300_000,  0.00),
    (600_000,  0.05),
    (900_000,  0.10),
    (1_200_000, 0.15),
    (1_500_000, 0.20),
    (float("inf"), 0.30),
]

CESS_RATE        = 0.04   # Health & Education Cess
REBATE_87A_LIMIT_OLD = 500_000   # Taxable income limit for 87A rebate (Old)
REBATE_87A_LIMIT_NEW = 700_000   # Taxable income limit for 87A rebate (New)
REBATE_87A_MAX       = 12_500    # Max rebate amount (Old); New regime: full tax


# ─────────────────────────────────────────────────────────────────────────────
# DEDUCTION LIMITS
# ─────────────────────────────────────────────────────────────────────────────

DEDUCTION_LIMITS = {
    "80C"  : {"max": 150_000, "desc": "PPF / LIC / ELSS / EPF / Tuition Fees"},
    "80CCD": {"max": 50_000,  "desc": "NPS contribution (additional ₹50,000)"},
    "80D"  : {"max": 25_000,  "desc": "Health Insurance Premium (self + family)"},
    "80D_parents": {"max": 25_000, "desc": "Health Insurance for Parents"},
    "80E"  : {"max": None,    "desc": "Education Loan Interest (no upper limit)"},
    "80G"  : {"max": None,    "desc": "Donations to approved funds"},
    "80TTA": {"max": 10_000,  "desc": "Savings Account Interest"},
    "HRA"  : {"max": None,    "desc": "House Rent Allowance exemption"},
    "standard_deduction": {"max": 50_000, "desc": "Standard Deduction (salaried)"},
}


# ─────────────────────────────────────────────────────────────────────────────
# CORE CALCULATION FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def calculate_tax_on_slabs(taxable_income, slabs):
    """
    Calculates income tax using progressive slab rates.
    Returns: (total_tax, slab_breakdown list)
    """
    tax            = 0
    prev_limit     = 0
    slab_breakdown = []

    for (limit, rate) in slabs:
        if taxable_income <= prev_limit:
            break
        slab_income = min(taxable_income, limit) - prev_limit
        slab_tax    = slab_income * rate
        tax        += slab_tax

        if slab_income > 0:
            slab_breakdown.append({
                "slab"        : f"₹{prev_limit:,} – ₹{limit:,}" if limit != float('inf') else f"Above ₹{prev_limit:,}",
                "income"      : slab_income,
                "rate"        : f"{int(rate*100)}%",
                "tax"         : slab_tax,
            })
        prev_limit = limit

    return round(tax, 2), slab_breakdown


def calculate_surcharge(income, tax):
    """
    Calculates surcharge based on total income.
    """
    if income <= 5_000_000:
        rate = 0.00
    elif income <= 10_000_000:
        rate = 0.10
    elif income <= 20_000_000:
        rate = 0.15
    elif income <= 50_000_000:
        rate = 0.25
    else:
        rate = 0.37

    surcharge = round(tax * rate, 2)
    return surcharge, rate


def calculate_hra_exemption(basic_salary, hra_received, rent_paid, is_metro):
    """
    Calculates HRA exemption — minimum of three conditions.
    Only applicable in Old Regime.
    """
    if rent_paid == 0 or hra_received == 0:
        return 0

    condition1 = hra_received
    condition2 = rent_paid - (0.10 * basic_salary)
    condition3 = basic_salary * (0.50 if is_metro else 0.40)

    exemption = max(0, min(condition1, condition2, condition3))
    return round(exemption, 2)


def apply_rebate_87a(tax, taxable_income, regime):
    """
    Applies Section 87A rebate if eligible.
    New regime FY24-25: full tax rebated if income ≤ ₹7L.
    Old regime: rebate up to ₹12,500 if income ≤ ₹5L.
    """
    if regime == "new":
        if taxable_income <= REBATE_87A_LIMIT_NEW:
            return 0, tax   # full rebate
    else:
        if taxable_income <= REBATE_87A_LIMIT_OLD:
            rebate = min(tax, REBATE_87A_MAX)
            return round(tax - rebate, 2), rebate

    return tax, 0


# ─────────────────────────────────────────────────────────────────────────────
# OLD REGIME CALCULATOR
# ─────────────────────────────────────────────────────────────────────────────

def calculate_old_regime(income_data, deductions):
    """
    Full Old Regime tax calculation with all deductions.
    """
    gross_income = income_data["gross_salary"] + income_data.get("other_income", 0) + income_data.get("interest_income", 0)

    # HRA exemption
    hra_exempt = 0
    if income_data.get("hra_received", 0) > 0:
        hra_exempt = calculate_hra_exemption(
            basic_salary = income_data.get("basic_salary", 0),
            hra_received = income_data.get("hra_received", 0),
            rent_paid    = income_data.get("rent_paid", 0),
            is_metro     = income_data.get("is_metro", False)
        )

    # Standard deduction
    std_deduction = min(DEDUCTION_LIMITS["standard_deduction"]["max"], income_data["gross_salary"])

    # Chapter VI-A deductions
    d80c   = min(deductions.get("80C", 0),   DEDUCTION_LIMITS["80C"]["max"])
    d80ccd = min(deductions.get("80CCD", 0), DEDUCTION_LIMITS["80CCD"]["max"])
    d80d   = min(deductions.get("80D", 0),   DEDUCTION_LIMITS["80D"]["max"])
    d80d_p = min(deductions.get("80D_parents", 0), DEDUCTION_LIMITS["80D_parents"]["max"])
    d80e   = deductions.get("80E", 0)        # no cap
    d80g   = deductions.get("80G", 0)        # no cap (subject to 50%/100% — simplified here)
    d80tta = min(deductions.get("80TTA", 0), DEDUCTION_LIMITS["80TTA"]["max"])

    total_deductions = std_deduction + hra_exempt + d80c + d80ccd + d80d + d80d_p + d80e + d80g + d80tta
    taxable_income   = max(0, gross_income - total_deductions)

    # Tax on slabs
    base_tax, slab_breakdown = calculate_tax_on_slabs(taxable_income, OLD_REGIME_SLABS)

    # Surcharge
    surcharge, surcharge_rate = calculate_surcharge(gross_income, base_tax)

    # Tax before cess
    tax_before_cess = base_tax + surcharge

    # 87A rebate
    tax_after_rebate, rebate_amt = apply_rebate_87a(tax_before_cess, taxable_income, "old")

    # Cess
    cess = round(tax_after_rebate * CESS_RATE, 2)

    # Final tax
    total_tax = round(tax_after_rebate + cess, 2)

    # Net payable / refund after TDS
    tds_paid  = income_data.get("tds_paid", 0)
    net       = round(total_tax - tds_paid, 2)

    return {
        "regime"           : "Old Regime",
        "gross_income"     : gross_income,
        "hra_exemption"    : hra_exempt,
        "standard_ded"     : std_deduction,
        "chapter_via_ded"  : d80c + d80ccd + d80d + d80d_p + d80e + d80g + d80tta,
        "total_deductions" : total_deductions,
        "taxable_income"   : taxable_income,
        "slab_breakdown"   : slab_breakdown,
        "base_tax"         : base_tax,
        "surcharge"        : surcharge,
        "surcharge_rate"   : f"{int(surcharge_rate*100)}%",
        "rebate_87a"       : rebate_amt,
        "tax_before_cess"  : tax_after_rebate,
        "cess"             : cess,
        "total_tax"        : total_tax,
        "tds_paid"         : tds_paid,
        "net_payable"      : max(0, net),
        "refund"           : abs(min(0, net)),
    }


# ─────────────────────────────────────────────────────────────────────────────
# NEW REGIME CALCULATOR
# ─────────────────────────────────────────────────────────────────────────────

def calculate_new_regime(income_data):
    """
    New Regime — no deductions except standard deduction (₹50,000 from FY24-25).
    """
    gross_income = income_data["gross_salary"] + income_data.get("other_income", 0) + income_data.get("interest_income", 0)

    # Only standard deduction allowed in new regime (from FY 2023-24 onwards)
    std_deduction  = min(DEDUCTION_LIMITS["standard_deduction"]["max"], income_data["gross_salary"])
    taxable_income = max(0, gross_income - std_deduction)

    base_tax, slab_breakdown = calculate_tax_on_slabs(taxable_income, NEW_REGIME_SLABS)

    surcharge, surcharge_rate = calculate_surcharge(gross_income, base_tax)
    tax_before_cess = base_tax + surcharge

    tax_after_rebate, rebate_amt = apply_rebate_87a(tax_before_cess, taxable_income, "new")

    cess      = round(tax_after_rebate * CESS_RATE, 2)
    total_tax = round(tax_after_rebate + cess, 2)

    tds_paid = income_data.get("tds_paid", 0)
    net      = round(total_tax - tds_paid, 2)

    return {
        "regime"           : "New Regime",
        "gross_income"     : gross_income,
        "standard_ded"     : std_deduction,
        "total_deductions" : std_deduction,
        "taxable_income"   : taxable_income,
        "slab_breakdown"   : slab_breakdown,
        "base_tax"         : base_tax,
        "surcharge"        : surcharge,
        "surcharge_rate"   : f"{int(surcharge_rate*100)}%",
        "rebate_87a"       : rebate_amt,
        "tax_before_cess"  : tax_after_rebate,
        "cess"             : cess,
        "total_tax"        : total_tax,
        "tds_paid"         : tds_paid,
        "net_payable"      : max(0, net),
        "refund"           : abs(min(0, net)),
    }


# ─────────────────────────────────────────────────────────────────────────────
# RECOMMENDATION ENGINE
# ─────────────────────────────────────────────────────────────────────────────

def recommend_regime(old, new):
    """
    Compares both regimes and gives a clear recommendation with reasoning.
    """
    saving = old["total_tax"] - new["total_tax"]

    if old["total_tax"] < new["total_tax"]:
        regime  = "Old Regime"
        saving  = abs(saving)
        reasons = [
            "Your deductions (80C, HRA, 80D etc.) are high enough to reduce taxable income significantly.",
            f"You save ₹{saving:,.0f} more by claiming deductions under the Old Regime.",
            "Ideal if you invest in PPF, ELSS, or pay LIC premiums, or if you pay rent.",
        ]
    elif new["total_tax"] < old["total_tax"]:
        regime  = "New Regime"
        saving  = abs(saving)
        reasons = [
            "Your deductions are not large enough to offset the lower slab rates of the New Regime.",
            f"You save ₹{saving:,.0f} more with the New Regime's simplified structure.",
            "Ideal if you have minimal 80C investments or don't claim HRA.",
        ]
    else:
        regime  = "Either (Equal Tax)"
        reasons = ["Both regimes result in the same tax liability for your income profile."]

    return {"recommended": regime, "saving": saving, "reasons": reasons}


# ─────────────────────────────────────────────────────────────────────────────
# REPORT GENERATOR
# ─────────────────────────────────────────────────────────────────────────────

def fmt(val):
    """Format a number as Indian currency string."""
    return f"₹{val:>12,.0f}"

def print_section(title):
    print(f"\n  {'─'*54}")
    print(f"  {title}")
    print(f"  {'─'*54}")

def print_result(label, value, highlight=False):
    marker = "▶" if highlight else " "
    print(f"  {marker} {label:<35} {fmt(value)}")

def generate_report(name, old, new, rec):
    """Pretty-prints the full tax report to console and saves to file."""

    lines = []
    def p(text=""):
        print(text)
        lines.append(text)

    border = "═" * 62

    p(f"\n  {border}")
    p(f"  {'ITR TAX CALCULATOR — FY 2024-25 (AY 2025-26)':^60}")
    p(f"  {'Taxpayer: ' + name:^60}")
    p(f"  {'Generated: ' + datetime.now().strftime('%d %b %Y, %I:%M %p'):^60}")
    p(f"  {border}")

    for result in [old, new]:
        is_recommended = result["regime"] == rec["recommended"]
        tag = "  ⭐ RECOMMENDED" if is_recommended else ""

        p(f"\n  ┌{'─'*58}┐")
        p(f"  │  {result['regime'].upper() + tag:<56}│")
        p(f"  └{'─'*58}┘")

        p(f"  {'Gross Total Income':<38} {fmt(result['gross_income'])}")
        p(f"  {'Total Deductions':<38} {fmt(result['total_deductions'])}")
        p(f"  {'──────────────────────────────────────────────────────'}")
        p(f"  {'Taxable Income':<38} {fmt(result['taxable_income'])}")

        # Slab breakdown
        p(f"\n  Slab-wise Tax Breakdown:")
        for s in result["slab_breakdown"]:
            p(f"    {s['slab']:<30} × {s['rate']:<5}  =  {fmt(s['tax'])}")

        p(f"\n  {'Base Tax':<38} {fmt(result['base_tax'])}")
        p(f"  {'Surcharge (' + result['surcharge_rate'] + ')':<38} {fmt(result['surcharge'])}")
        p(f"  {'Rebate u/s 87A':<38} {fmt(-result['rebate_87a'])}")
        p(f"  {'Health & Education Cess (4%)':<38} {fmt(result['cess'])}")
        p(f"  {'──────────────────────────────────────────────────────'}")
        p(f"  {'TOTAL TAX PAYABLE':<38} {fmt(result['total_tax'])}")
        p(f"  {'TDS Already Deducted':<38} {fmt(-result['tds_paid'])}")
        p(f"  {'──────────────────────────────────────────────────────'}")

        if result["net_payable"] > 0:
            p(f"  {'💳 Net Tax Payable':<38} {fmt(result['net_payable'])}")
        else:
            p(f"  {'💰 Refund Due':<38} {fmt(result['refund'])}")

    # Recommendation
    p(f"\n  {border}")
    p(f"  RECOMMENDATION: {rec['recommended']}")
    p(f"  You save ₹{rec['saving']:,.0f} more with this regime")
    p(f"  {border}")
    for reason in rec["reasons"]:
        p(f"  • {reason}")
    p(f"  {border}\n")

    # Save to file
    report_file = "tax_report.txt"
    with open(report_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  ✅ Report saved to: {report_file}\n")


# ─────────────────────────────────────────────────────────────────────────────
# INTERACTIVE INPUT MODE
# ─────────────────────────────────────────────────────────────────────────────

def get_float(prompt, default=0):
    try:
        val = input(f"  {prompt} [default ₹{default:,}]: ").strip()
        return float(val.replace(",", "")) if val else float(default)
    except ValueError:
        print("  ⚠  Invalid input — using ₹0")
        return 0.0

def get_yes_no(prompt):
    val = input(f"  {prompt} (y/n) [n]: ").strip().lower()
    return val == "y"

def interactive_mode():
    """Collects user inputs interactively via terminal."""
    print("\n" + "═"*62)
    print("   ITR TAX CALCULATOR — FY 2024-25")
    print("   Enter your income and investment details below")
    print("═"*62)

    name = input("\n  Your Name: ").strip() or "Taxpayer"

    print("\n── INCOME DETAILS ──────────────────────────────────────────")
    gross_salary   = get_float("Gross Annual Salary (CTC - PF etc.)")
    basic_salary   = get_float("Basic Salary (for HRA calculation)")
    hra_received   = get_float("HRA Received from employer")
    rent_paid      = get_float("Annual Rent Paid")
    is_metro       = get_yes_no("Do you live in a Metro city? (Mumbai/Delhi/Kolkata/Chennai)")
    other_income   = get_float("Other Income (freelance, business etc.)")
    interest_income = get_float("Interest Income (FD / savings)")
    tds_paid       = get_float("TDS Already Deducted")

    print("\n── DEDUCTIONS (Only for Old Regime) ────────────────────────")
    d80c    = get_float("Section 80C investments (PPF/LIC/ELSS/EPF) — max ₹1,50,000")
    d80ccd  = get_float("NPS contribution 80CCD(1B) — max ₹50,000")
    d80d    = get_float("Health insurance premium (self+family) — max ₹25,000")
    d80d_p  = get_float("Health insurance for parents — max ₹25,000")
    d80e    = get_float("Education loan interest (80E) — no limit")
    d80g    = get_float("Donations 80G — no limit")
    d80tta  = get_float("Savings account interest (80TTA) — max ₹10,000")

    income_data = {
        "gross_salary"   : gross_salary,
        "basic_salary"   : basic_salary,
        "hra_received"   : hra_received,
        "rent_paid"      : rent_paid,
        "is_metro"       : is_metro,
        "other_income"   : other_income,
        "interest_income": interest_income,
        "tds_paid"       : tds_paid,
    }
    deductions = {
        "80C": d80c, "80CCD": d80ccd, "80D": d80d,
        "80D_parents": d80d_p, "80E": d80e, "80G": d80g, "80TTA": d80tta,
    }

    return name, income_data, deductions


# ─────────────────────────────────────────────────────────────────────────────
# DEMO MODE — sample cases for GitHub showcase
# ─────────────────────────────────────────────────────────────────────────────

DEMO_CASES = [
    {
        "name": "Ananya Sharma (Salaried, ₹8L CTC)",
        "income": {
            "gross_salary": 800_000, "basic_salary": 320_000,
            "hra_received": 120_000, "rent_paid": 180_000,
            "is_metro": True, "other_income": 0,
            "interest_income": 10_000, "tds_paid": 30_000,
        },
        "deductions": {
            "80C": 150_000, "80CCD": 50_000, "80D": 20_000,
            "80D_parents": 25_000, "80E": 0, "80G": 5_000, "80TTA": 8_000,
        }
    },
    {
        "name": "Vikram Patel (Senior Professional, ₹18L CTC)",
        "income": {
            "gross_salary": 1_800_000, "basic_salary": 720_000,
            "hra_received": 250_000, "rent_paid": 0,
            "is_metro": False, "other_income": 100_000,
            "interest_income": 50_000, "tds_paid": 200_000,
        },
        "deductions": {
            "80C": 150_000, "80CCD": 50_000, "80D": 25_000,
            "80D_parents": 50_000, "80E": 80_000, "80G": 10_000, "80TTA": 10_000,
        }
    },
    {
        "name": "Priya Singh (Fresher, ₹5L CTC)",
        "income": {
            "gross_salary": 500_000, "basic_salary": 200_000,
            "hra_received": 80_000, "rent_paid": 60_000,
            "is_metro": False, "other_income": 0,
            "interest_income": 5_000, "tds_paid": 0,
        },
        "deductions": {
            "80C": 50_000, "80CCD": 0, "80D": 8_000,
            "80D_parents": 0, "80E": 0, "80G": 0, "80TTA": 3_000,
        }
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    print("\n" + "═"*62)
    print("   ITR TAX CALCULATOR — FY 2024-25 (AY 2025-26)")
    print("   Author: Raj Vardhan Misra | CA Intermediate")
    print("═"*62)
    print("\n  Choose mode:")
    print("  1. Enter my own details")
    print("  2. Run demo cases (3 sample taxpayers)")

    choice = input("\n  Enter choice (1 or 2): ").strip()

    if choice == "1":
        name, income_data, deductions = interactive_mode()
        old = calculate_old_regime(income_data, deductions)
        new = calculate_new_regime(income_data)
        rec = recommend_regime(old, new)
        generate_report(name, old, new, rec)

    else:
        print("\n  Running 3 demo taxpayer cases...\n")
        for case in DEMO_CASES:
            old = calculate_old_regime(case["income"], case["deductions"])
            new = calculate_new_regime(case["income"])
            rec = recommend_regime(old, new)
            generate_report(case["name"], old, new, rec)
            input("  Press Enter for next case...")


if __name__ == "__main__":
    main()
