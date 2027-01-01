"""The refund rules. Plain code, no AI, so every decision can be explained and tested."""
import time

from . import config

DAY = 86400


def rupees(n: int) -> str:
    """Indian grouping: 1,23,456."""
    s = str(n)
    if len(s) > 3:
        head, s = s[:-3], s[-3:]
        while head:
            head, s = head[:-2], head[-2:] + "," + s
    return "₹" + s


def day(t: float) -> str:
    d = time.localtime(t)
    return f"{d.tm_mday} {time.strftime('%b', d)}"


def evidence(reason: str, o, photo: bool) -> dict:
    """Compare two records about the order. proof is yes, no or unclear."""
    if reason == "wrong_size":
        wrong = o.size != o.packed_size
        return {
            "title": "What was ordered and what was packed",
            "pair": [["Ordered", o.size, f"Order page, {day(o.ordered_at)}"], ["Packed", o.packed_size, f"Warehouse scan, {day(o.packed_at)}"]],
            "proof": "yes" if wrong else "no",
            "text": f"The warehouse scan shows size {o.packed_size} was packed for an order of size {o.size}." if wrong
            else f"The warehouse scan shows size {o.packed_size} was packed, the same size that was ordered.",
        }
    if reason == "damaged":
        return {
            "title": "Before and after delivery",
            "pair": [["Packing check", "No damage", day(o.packed_at)], ["Customer", "Damaged", "Photo sent" if photo else "No photo yet"]],
            "proof": "yes" if photo else "unclear",
            "text": "The customer sent a photo of the damage. Look at it before you approve." if photo
            else "The customer has not sent a photo, so the damage is not proven yet.",
        }
    if reason == "not_as_shown":
        return {
            "title": "What was sold and what came",
            "pair": [["Shop page", o.item, "What was ordered"], ["Customer", "Not as shown", "Photo sent" if photo else "No photo yet"]],
            "proof": "unclear",
            "text": "Compare the customer's photo with the shop page before you decide." if photo
            else "Our records cannot show quality or colour. Ask for a photo of what came.",
        }
    if reason == "not_arrived":
        far = o.delivery_gap_m > 500
        gap = f"{o.delivery_gap_m / 1000:.1f} km" if o.delivery_gap_m >= 1000 else f"{o.delivery_gap_m} m"
        return {
            "title": "What the courier says",
            "pair": [["Courier", "Delivered", day(o.delivered_at)], ["Distance", gap, "From the customer's address"]],
            "proof": "unclear",
            "text": f"The courier marked it delivered {gap} away from the address. Ask them before paying." if far
            else f"The courier marked it delivered {gap} from the address, but the customer says it did not come.",
        }
    if reason == "charged_twice":
        twice = o.payments > 1
        return {
            "title": "Payments for this order",
            "pair": [["Expected", "1", "Payment"], ["Received", str(o.payments), "Payments in our records"]],
            "proof": "yes" if twice else "no",
            "text": "Our records show two payments for this order." if twice else "Our records show only one payment for this order.",
        }
    return {"title": "", "pair": [], "proof": "unclear", "text": "There is nothing in our records to confirm this. Read the message and decide."}


def check(req, o, ev: dict, rules, refunded_before: bool, now: float | None = None) -> tuple[list, dict, bool]:
    """Returns the checklist, the advice for a manager, and whether it can go ahead alone."""
    days = max(0, int(((now or time.time()) - o.delivered_at) // DAY))
    late = req.reason not in ("not_arrived", "charged_twice") and days > rules.return_days
    # The message and the customer's own choice are two separate clues. If they agree, that is enough.
    read = req.reading or {}
    found, sure = read.get("reason", req.reason), read.get("sure", 1) >= config.SURE
    settled = bool(read.get("corrected")) or req.picked_reason == found
    clash = not settled and sure and "other" not in (req.picked_reason, found)
    unsure = not settled and not sure
    over = req.amount - rules.auto_limit
    checks = [
        {"label": f"Within {rules.return_days} days", "value": f"Day {days}", "ok": not late},
        {"label": "Our records agree", "value": {"yes": "Yes", "no": "No", "unclear": "Not sure"}[ev["proof"]], "ok": ev["proof"] == "yes"},
        {"label": "Message matches choice", "value": "No" if clash else "Not sure" if unsure else "Yes", "ok": not (clash or unsure)},
        {"label": "Not refunded before", "value": "Already paid" if refunded_before else "Correct", "ok": not refunded_before},
    ]
    if req.wants == "refund":
        checks.append({"label": f"Up to {rupees(rules.auto_limit)}", "value": f"{rupees(over)} over" if over > 0 else "Yes", "ok": over <= 0})

    why = []
    if refunded_before:
        why.append("this order was already refunded")
    if late:
        why.append(f"it is day {days} and the limit is {rules.return_days}")
    if ev["proof"] != "yes":
        why.append("our records do not prove it")
    if clash:
        why.append("the message and the chosen reason differ")
    if unsure:
        why.append("KaamFlow is not sure it understood the message")
    if req.wants == "refund" and over > 0:
        why.append(f"it is {rupees(over)} above the {rupees(rules.auto_limit)} automatic limit")
    if req.wants == "person":
        why.append("the customer asked for a person")

    if refunded_before or late or ev["proof"] == "no":
        call, title = "reject", "We suggest rejecting"
    elif ev["proof"] == "unclear" or clash or unsure or req.wants == "person":
        call, title = "check", "Check this before you pay"
    else:
        call, title = "approve", "We suggest approving"
    need = "Needs you because " + (", and ".join([", ".join(why[:-1]), why[-1]]) if len(why) > 1 else why[0]) + "." if why else ""
    return checks, {"call": call, "title": title, "text": ev["text"], "need": need}, not why
