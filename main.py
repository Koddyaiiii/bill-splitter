import json
import os
from collections import defaultdict

PEOPLE_FILE = "people.json"
BILLS_FILE = "bills.json"
SETTLEMENTS_FILE = "settlements.json"
OUTPUT_FILE = "output.json"


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"  ✔  Saved → {path}")


def pick(prompt: str, options: list[str]) -> str:
    """Let user pick one item from a numbered list."""
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        print("  ✗  Invalid choice, try again.")


def pick_many(prompt: str, options: list[str]) -> list[str]:
    """Let user pick multiple items (comma-separated numbers or 'all')."""
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        raw = input(prompt + " (numbers separated by commas, or 'all'): ").strip()
        if raw.lower() == "all":
            return list(options)
        parts = [p.strip() for p in raw.split(",")]
        if all(p.isdigit() and 1 <= int(p) <= len(options) for p in parts):
            return [options[int(p) - 1] for p in parts]
        print("  ✗  Invalid choice, try again.")


def separator(title: str) -> None:
    print("\n" + "═" * 50)
    print(f"  {title}")
    print("═" * 50)


# ─────────────────────────────────────────────
# Step 1 — Input people
# ─────────────────────────────────────────────
def step1_input_people() -> None:
    separator("STEP 1 — Input People")
    people: list[str] = load_json(PEOPLE_FILE, [])

    if people:
        print(f"  Existing people: {', '.join(people)}")
        if input("  Add more? (y/n): ").strip().lower() != "y":
            return

    print("  Enter names one by one. Leave blank to finish.")
    while True:
        name = input("  Name: ").strip()
        if not name:
            break
        if name in people:
            print(f"  ✗  '{name}' already exists.")
        else:
            people.append(name)
            print(f"  ✔  Added '{name}'")

    if not people:
        print("  ✗  No people added.")
        return

    save_json(PEOPLE_FILE, people)
    print(f"\n  People list: {', '.join(people)}")


# ─────────────────────────────────────────────
# Step 2 — Define bills
# ─────────────────────────────────────────────

def step2_define_bills() -> None:
    separator("STEP 2 — Define Bills")
    people: list[str] = load_json(PEOPLE_FILE, [])
    if not people:
        print("  ✗  No people found. Run Step 1 first.")
        return

    bills: list[dict] = load_json(BILLS_FILE, [])

    print("  Add bills one by one. Leave bill name blank to finish.\n")
    while True:
        name = input("  Bill name: ").strip()
        if not name:
            break

        # Amount
        while True:
            raw = input("  Amount: ").strip()
            try:
                amount = float(raw)
                break
            except ValueError:
                print("  ✗  Please enter a valid number.")

        # Payer
        print("  Who paid?")
        payer = pick("  Choose payer: ", people)

        # Sharers
        print("  Who shares this bill?")
        sharers = pick_many("  Choose sharers", people)

        bill = {
            "name": name,
            "amount": round(amount, 2),
            "payer": payer,
            "sharers": sharers,
        }
        bills.append(bill)
        print(f"  ✔  Bill '{name}' added  (฿{amount:.2f}, paid by {payer}, shared by {', '.join(sharers)})\n")

    if not bills:
        print("  ✗  No bills defined.")
        return

    save_json(BILLS_FILE, bills)

# Deduce debts
def deduce_debts(settlements: list[dict]) -> list[dict]:
    # Step 1 — sum up total between each pair
    totals = {}
    for s in settlements:
        key = (s["from"], s["to"])
        totals[key] = round(totals.get(key, 0) + s["amount"], 2)

    # Step 2 — cancel out mutual debts
    result = {}
    for (frm, to), amt in totals.items():
        reverse = (to, frm)
        if reverse in result:
            if amt > result[reverse]:
                # frm still owes after cancellation
                result[(frm, to)] = round(amt - result[reverse], 2)
                del result[reverse]
            elif amt < result[reverse]:
                # reverse still owes the difference
                result[reverse] = round(result[reverse] - amt, 2)
            else:
                # exactly equal — fully cancel out
                del result[reverse]
        else:
            result[(frm, to)] = amt

    # Step 3 — convert back to list
    return [
        {"from": frm, "to": to, "amount": amt}
        for (frm, to), amt in result.items()
    ]


# ─────────────────────────────────────────────
# Step 3 — Divide bills
# ─────────────────────────────────────────────
def step3_divide_bills() -> None:
    separator("STEP 3 — Divide Bills")
    bills: list[dict] = load_json(BILLS_FILE, [])
    if not bills:
        print("  ✗  No bills found. Run Step 2 first.")
        return

    breakdown = []
    settlements = []

    for bill in bills:
        payer    = bill["payer"]
        sharers  = bill["sharers"]
        amount   = bill["amount"]
        share    = round(amount / len(sharers), 2)

        entries = []
        for person in sharers:
            if person != payer:
                # each sharer pays the payer directly for this bill
                settlements.append({
                    "from":   person,
                    "to":     payer,
                    "amount": share
                })
            entries.append({"person": person, "share": share})

        breakdown.append({
            "bill":             bill["name"],
            "total":            amount,
            "payer":            payer,
            "per_person_share": share,
            "entries":          entries,
        })

    settlements = deduce_debts(settlements)   # ← added here

    result = {
        "breakdown":   breakdown,
        "settlements": settlements,
    }
    save_json(SETTLEMENTS_FILE, result)

    print(f"\n  Processed {len(bills)} bill(s) → {len(settlements)} direct payment(s).")


# ─────────────────────────────────────────────
# Step 4 — Output table
# ─────────────────────────────────────────────

def step4_output_table() -> None:
    separator("STEP 4 — Output Table")
    data = load_json(SETTLEMENTS_FILE, None)
    if not data:
        print("  ✗  No settlement data found. Run Step 3 first.")
        return

    bills = load_json(BILLS_FILE, [])
    settlements = data["settlements"]

    # ── Bill breakdown ──────────────────────────────
    print("\n  📋  BILL BREAKDOWN\n")
    col_w = [24, 10, 14, 12]
    header = f"  {'Bill':<{col_w[0]}} {'Total':>{col_w[1]}} {'Paid by':<{col_w[2]}} {'Per person':>{col_w[3]}}"
    print(header)
    print("  " + "─" * (sum(col_w) + 3 * 3))
    for b in data["breakdown"]:
        sharers_n = len(next(x for x in bills if x["name"] == b["bill"])["sharers"])
        print(f"  {b['bill']:<{col_w[0]}} {b['total']:>{col_w[1]}.2f} "
              f"{b['payer']:<{col_w[2]}} {b['per_person_share']:>{col_w[3]}.2f}"
              f"  (÷{sharers_n})")

    # ── WHO PAYS WHOM matrix ─────────────────────────
    print("\n\n  💸  WHO PAYS WHOM\n")

    cw = 12   # cell width

    # collect all names
    names = list(dict.fromkeys(
        [s["from"] for s in settlements] + [s["to"] for s in settlements]
    ))

    # ✅ build lookup: (from, to) → amount only
    matrix = {}
    for s in settlements:
        key = (s["from"], s["to"])
        matrix[key] = round(matrix.get(key, 0) + s["amount"], 2)

    # top border
    print("  ╔" + "═"*18 + ("╦" + "═"*cw) * len(names) + "╗")
    # header row
    print("  ║" + f"  {'From \\ To':<16}" + "".join(f"║{n:^{cw}}" for n in names) + "║")
    # header separator
    print("  ╠" + "═"*18 + ("╬" + "═"*cw) * len(names) + "╣")
    # data rows
    for row in names:
        cells = []
        for col in names:
            if row == col:
                cells.append(f"{'—':^{cw}}")
            else:
                amt = matrix.get((row, col), 0)
                cells.append(f"{amt:^{cw}.2f}" if amt else f"{'·':^{cw}}")
        print("  ║" + f"  {row:<16}" + "".join(f"║{c}" for c in cells) + "║")
    # bottom border
    print("  ╚" + "═"*18 + ("╩" + "═"*cw) * len(names) + "╝")
    print("\n  Rows = who PAYS  |  Columns = who RECEIVES\n")
    
    output = {
        "bill_breakdown": [
            {
                "bill":             b["bill"],
                "total":            b["total"],
                "payer":            b["payer"],
                "per_person_share": b["per_person_share"],
            }
            for b in data["breakdown"]
        ],
        "who_pays_whom": [
            {"from": s["from"], "to": s["to"], "amount": s["amount"]}
            for s in settlements
        ]
    }
    save_json("output.json", output)


# Reset
def reset_all() -> None:
    separator("RESET — Clear All Data")
    confirm = input("  Are you sure? This will delete all JSON files. (y/n): ").strip().lower()
    if confirm != "y":
        print("  Cancelled.")
        return

    for file in [PEOPLE_FILE, BILLS_FILE, SETTLEMENTS_FILE, OUTPUT_FILE]:
        if os.path.exists(file):
            os.remove(file)
            print(f"  🗑  Deleted {file}")
        else:
            print(f"  ✗  {file} not found, skipping.")

    print("\n  ✔  All data cleared!\n")


    




# ─────────────────────────────────────────────
# Main menu
# ─────────────────────────────────────────────

MENU = [
    ("1", "Input people",   step1_input_people),
    ("2", "Define bills",   step2_define_bills),
    ("3", "Divide bills",   step3_divide_bills),
    ("4", "Output table",   step4_output_table),
    ("5", "Run all steps",  None),
    ("6", "Reset all",      reset_all),
    ("0", "Quit",           None),
]


def main() -> None:
    print("\n╔══════════════════════════════════╗")
    print("║       💸  BILL  SPLITTER  💸      ║")
    print("╚══════════════════════════════════╝")

    while True:
        print("\n  MENU")
        for key, label, _ in MENU:
            print(f"  [{key}] {label}")
        choice = input("\n  Choose: ").strip()

        if choice == "0":
            print("\n  Bye! 👋\n")
            break
        elif choice == "5":
            step1_input_people()
            step2_define_bills()
            step3_divide_bills()
            step4_output_table()
        else:
            for key, _, fn in MENU:
                if choice == key and fn:
                    fn()
                    break
            else:
                print("  ✗  Unknown choice.")


if __name__ == "__main__":
    main()