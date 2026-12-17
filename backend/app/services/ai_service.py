import calendar
import json
import re
from datetime import date
from typing import Any

import httpx
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import Allocation, Bed, Building, Floor, HiringPlan, Resident, Room
from app.services.allocation_service import _dates_overlap

WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
}


def _call_gemini_text(prompt: str) -> str | None:
    """Optionally call Gemini API if GEMINI_API_KEY is configured; returns None otherwise."""
    settings = get_settings()
    api_key = (settings.gemini_api_key or "").strip()
    if not api_key:
        return None

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    return parts[0].get("text", "").strip()
    except Exception:
        return None
    return None


def recommend_beds_for_resident(
    db: Session,
    resident: Resident,
    start_date: date,
    end_date: date | None,
    limit: int = 5,
) -> dict[str, Any]:
    """Score and rank eligible vacant beds for a resident using hard rules + weighted preferences."""
    effective_end = end_date or resident.contract_end

    beds = (
        db.query(Bed)
        .options(
            joinedload(Bed.room).joinedload(Room.floor).joinedload(Floor.building),
            joinedload(Bed.room).joinedload(Room.beds).joinedload(Bed.allocations).joinedload(Allocation.resident),
            joinedload(Bed.allocations),
        )
        .all()
    )

    scored_candidates: list[dict[str, Any]] = []

    for bed in beds:
        room = bed.room
        building = room.floor.building

        # Hard constraints
        if room.status == "Under Maintenance" or bed.status == "Under Maintenance":
            continue
        if building.gender_policy in ("Male", "Female") and resident.gender != building.gender_policy:
            continue
        if room.gender_policy in ("Male", "Female") and resident.gender != room.gender_policy:
            continue
        if any(
            a.status != "Cancelled" and _dates_overlap(start_date, effective_end, a.start_date, a.end_date)
            for a in bed.allocations
        ):
            continue

        # Inspect overlapping roommates in the same room and same building
        roommates: list[Resident] = []
        for sibling_bed in room.beds:
            if sibling_bed.id == bed.id:
                continue
            for alloc in sibling_bed.allocations:
                if alloc.status in ("Checked In", "Reserved") and _dates_overlap(
                    start_date, effective_end, alloc.start_date, alloc.end_date
                ):
                    roommates.append(alloc.resident)

        building_residents: list[Resident] = []
        for fl in building.floors:
            for rm in fl.rooms:
                for b in rm.beds:
                    for alloc in b.allocations:
                        if alloc.status in ("Checked In", "Reserved") and _dates_overlap(
                            start_date, effective_end, alloc.start_date, alloc.end_date
                        ):
                            building_residents.append(alloc.resident)

        score = 0.0
        reasons: list[str] = []

        # 1. Department / teammate affinity (up to 35 pts)
        same_dept_room = sum(1 for rm_res in roommates if rm_res.department.lower() == resident.department.lower())
        same_dept_bld = sum(1 for b_res in building_residents if b_res.department.lower() == resident.department.lower())
        if same_dept_room > 0:
            score += 35.0
            reasons.append(f"Roommate(s) from same department ({resident.department})")
        elif same_dept_bld > 0:
            score += 18.0
            reasons.append(f"{same_dept_bld} teammate(s) from {resident.department} in {building.code}")
        else:
            score += 5.0

        # 2. Shift timing compatibility (up to 25 pts)
        if not roommates:
            score += 25.0
            reasons.append("Quiet/unoccupied room — zero shift conflict")
        else:
            same_shift = sum(1 for r in roommates if r.shift_timing == resident.shift_timing)
            if same_shift == len(roommates):
                score += 25.0
                reasons.append(f"All roommates share {resident.shift_timing} shift")
            elif same_shift > 0:
                score += 14.0
                reasons.append(f"Partial {resident.shift_timing} shift match in room")
            else:
                score += 2.0
                reasons.append("Different shift timing from current roommate(s)")

        # 3. Worksite proximity (up to 25 pts)
        worksite_match = building.worksite_name.lower() == resident.preferred_worksite.lower()
        dist_score = max(0.0, 10.0 - building.distance_to_worksite_km)
        if worksite_match:
            score += 15.0 + dist_score
            reasons.append(
                f"Matches preferred worksite ({building.worksite_name}, {building.distance_to_worksite_km} km)"
            )
        else:
            score += dist_score * 0.6
            reasons.append(f"{building.distance_to_worksite_km} km to {building.worksite_name}")

        # 4. Room comfort & rate efficiency (up to 15 pts)
        if room.capacity <= 2:
            score += 12.0
        else:
            score += 8.0
        if len(roommates) == 0:
            score += 3.0

        scored_candidates.append({
            "bed_id": bed.id,
            "bed_code": bed.bed_code,
            "room_id": room.id,
            "room_number": room.room_number,
            "room_type": room.room_type,
            "monthly_rent": room.monthly_rent,
            "building_code": building.code,
            "building_name": building.name,
            "worksite_name": building.worksite_name,
            "distance_to_worksite_km": building.distance_to_worksite_km,
            "score": round(score, 1),
            "reasons": reasons,
        })

    scored_candidates.sort(key=lambda x: (-x["score"], x["distance_to_worksite_km"], x["bed_code"]))
    top = scored_candidates[:limit]

    engine_used = "weighted-heuristic"
    ai_summary = None
    if top:
        best = top[0]
        gemini_note = _call_gemini_text(
            f"In 1 concise sentence, explain why Bed {best['bed_code']} in {best['building_name']} "
            f"(score {best['score']}/100) is recommended for {resident.full_name} "
            f"({resident.department}, {resident.shift_timing} shift, worksite {resident.preferred_worksite}). "
            f"Reasons: {', '.join(best['reasons'])}."
        )
        if gemini_note:
            ai_summary = gemini_note
            engine_used = "weighted-heuristic+gemini"
        else:
            ai_summary = (
                f"Top pick: {best['bed_code']} ({best['building_name']}) scored {best['score']}/100 — "
                + "; ".join(best["reasons"])
                + "."
            )

    return {
        "resident": {
            "id": resident.id,
            "full_name": resident.full_name,
            "department": resident.department,
            "gender": resident.gender,
            "shift_timing": resident.shift_timing,
            "preferred_worksite": resident.preferred_worksite,
        },
        "engine_used": engine_used,
        "summary": ai_summary,
        "recommendations": top,
    }


def _parse_nl_query_offline(query: str, buildings: list[Building]) -> dict[str, Any]:
    q = query.lower()

    # Building extraction
    building_code = None
    m_bld = re.search(r"\b(?:building|block|bld)\s*[-:]?\s*([a-z0-9]+)\b", q)
    if m_bld:
        suffix = m_bld.group(1).upper()
        candidate = f"BLD-{suffix}" if not suffix.startswith("BLD-") else suffix
        for b in buildings:
            if b.code.upper() == candidate or b.code.upper().endswith(f"-{suffix}"):
                building_code = b.code
                break
    if not building_code:
        for b in buildings:
            if b.code.lower() in q or b.name.lower() in q:
                building_code = b.code
                break

    # People / bed count (require explicit headcount/bed context so room numbers like "Room 101" are ignored)
    count = 1
    m_num = re.search(
        r"\b(\d+)\s+(?:(?:single|double|quad|studio|vacant|free|available)\s+)*"
        r"(?:people|persons|staff|beds?|workers|employees|team|members|residents)\b"
        r"|\bfor\s+(\d+)\b",
        q,
    )
    if m_num:
        raw_count = m_num.group(1) or m_num.group(2)
        count = max(1, min(20, int(raw_count)))
    else:
        for word, val in WORD_NUMBERS.items():
            if re.search(rf"\b{word}\b", q):
                count = val
                break

    # Team / same room grouping
    same_team = any(
        kw in q
        for kw in ["same team", "together", "same room", "same group", "same dept", "same department", "co-locate"]
    )

    # Room type
    room_type = None
    for rt in ("single", "double", "quad", "studio"):
        if re.search(rf"\b{rt}\b", q):
            room_type = rt.title()
            break

    # Gender
    gender = None
    if re.search(r"\b(female|women|woman|ladies)\b", q):
        gender = "Female"
    elif re.search(r"\b(male|men|man|boys)\b", q):
        gender = "Male"

    # Worksite
    worksite = None
    for b in buildings:
        if b.worksite_name.lower() in q:
            worksite = b.worksite_name
            break

    # Shift
    shift_timing = None
    for sh in ("day", "evening", "night", "rotating"):
        if re.search(rf"\b{sh}\b", q):
            shift_timing = sh.title()
            break

    return {
        "building_code": building_code,
        "count": count,
        "same_team": same_team,
        "room_type": room_type,
        "gender": gender,
        "worksite": worksite,
        "shift_timing": shift_timing,
    }


def _parse_nl_query_with_gemini(query: str, buildings: list[Building]) -> dict[str, Any] | None:
    bld_list = ", ".join(f"{b.code} ({b.name}, worksite={b.worksite_name})" for b in buildings)
    prompt = (
        "Extract structured bed search filters from this staff accommodation search query. "
        f"Available buildings: [{bld_list}]. "
        "Return ONLY valid JSON with keys: building_code (string or null, e.g. 'BLD-B'), "
        "count (integer >= 1), same_team (boolean), room_type ('Single'|'Double'|'Quad'|'Studio'|null), "
        "gender ('Male'|'Female'|null), worksite (string or null), shift_timing ('Day'|'Evening'|'Night'|'Rotating'|null). "
        f"Query: {query!r}"
    )
    raw = _call_gemini_text(prompt)
    if not raw:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE | re.DOTALL)
    try:
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            return None
        return {
            "building_code": parsed.get("building_code"),
            "count": max(1, int(parsed.get("count") or 1)),
            "same_team": bool(parsed.get("same_team", False)),
            "room_type": parsed.get("room_type"),
            "gender": parsed.get("gender"),
            "worksite": parsed.get("worksite"),
            "shift_timing": parsed.get("shift_timing"),
        }
    except Exception:
        return None


def natural_language_bed_search(
    db: Session,
    query: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Parse a natural-language query into structured filters and return matching beds & team room clusters."""
    buildings = db.query(Building).all()
    gemini_intent = _parse_nl_query_with_gemini(query, buildings)
    if gemini_intent is not None:
        intent = gemini_intent
        engine_used = "gemini-llm"
    else:
        intent = _parse_nl_query_offline(query, buildings)
        engine_used = "offline-nlp"

    check_start = start_date or date.today()
    check_end = end_date or check_start

    beds = (
        db.query(Bed)
        .options(
            joinedload(Bed.room).joinedload(Room.floor).joinedload(Floor.building),
            joinedload(Bed.room).joinedload(Room.beds).joinedload(Bed.allocations).joinedload(Allocation.resident),
            joinedload(Bed.allocations),
        )
        .all()
    )

    matching_beds: list[dict[str, Any]] = []
    rooms_map: dict[int, dict[str, Any]] = {}

    for bed in beds:
        room = bed.room
        building = room.floor.building

        if room.status == "Under Maintenance" or bed.status == "Under Maintenance":
            continue
        if intent.get("building_code") and building.code.upper() != str(intent["building_code"]).upper():
            continue
        if intent.get("room_type") and room.room_type.lower() != str(intent["room_type"]).lower():
            continue
        if intent.get("worksite") and building.worksite_name.lower() != str(intent["worksite"]).lower():
            continue
        if intent.get("gender"):
            g = str(intent["gender"]).title()
            if building.gender_policy in ("Male", "Female") and building.gender_policy != g:
                continue
            if room.gender_policy in ("Male", "Female") and room.gender_policy != g:
                continue

        if any(
            a.status != "Cancelled" and _dates_overlap(check_start, check_end, a.start_date, a.end_date)
            for a in bed.allocations
        ):
            continue

        if intent.get("shift_timing"):
            target_shift = str(intent["shift_timing"]).title()
            roommates = [
                alloc.resident
                for sibling_bed in room.beds
                if sibling_bed.id != bed.id
                for alloc in sibling_bed.allocations
                if alloc.status in ("Checked In", "Reserved")
                and _dates_overlap(check_start, check_end, alloc.start_date, alloc.end_date)
            ]
            if any(rm.shift_timing != target_shift for rm in roommates):
                continue

        eff_policy = building.gender_policy if room.gender_policy == "Inherit" else room.gender_policy
        bed_entry = {
            "bed_id": bed.id,
            "bed_code": bed.bed_code,
            "room_id": room.id,
            "room_number": room.room_number,
            "room_type": room.room_type,
            "monthly_rent": room.monthly_rent,
            "effective_gender_policy": eff_policy,
            "floor_number": room.floor.floor_number,
            "building_code": building.code,
            "building_name": building.name,
            "worksite_name": building.worksite_name,
        }
        matching_beds.append(bed_entry)

        if room.id not in rooms_map:
            rooms_map[room.id] = {
                "room_id": room.id,
                "room_number": room.room_number,
                "room_type": room.room_type,
                "floor_number": room.floor.floor_number,
                "building_code": building.code,
                "building_name": building.name,
                "effective_gender_policy": eff_policy,
                "monthly_rent": room.monthly_rent,
                "vacant_beds": [],
            }
        rooms_map[room.id]["vacant_beds"].append({"bed_id": bed.id, "bed_code": bed.bed_code})

    required_count = intent["count"]
    room_clusters = sorted(
        rooms_map.values(),
        key=lambda r: (-len(r["vacant_beds"]), r["building_code"], r["room_number"]),
    )
    exact_team_rooms = [r for r in room_clusters if len(r["vacant_beds"]) >= required_count]

    return {
        "query": query,
        "engine_used": engine_used,
        "parsed_intent": intent,
        "required_beds": required_count,
        "total_matching_beds": len(matching_beds),
        "can_fulfill_total": len(matching_beds) >= required_count,
        "team_room_clusters": exact_team_rooms if intent["same_team"] and exact_team_rooms else room_clusters,
        "matching_beds": matching_beds,
    }


def _month_offset(base: date, offset: int) -> tuple[str, date, date]:
    idx = (base.month - 1) + offset
    year = base.year + idx // 12
    month = (idx % 12) + 1
    dim = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}", date(year, month, 1), date(year, month, dim)


def forecast_occupancy_3_months(db: Session) -> dict[str, Any]:
    """Project occupancy for the current month + next 3 months using contracts & hiring plans."""
    today = date.today()
    buildings = (
        db.query(Building)
        .options(joinedload(Building.floors).joinedload(Floor.rooms).joinedload(Room.beds))
        .order_by(Building.code.asc())
        .all()
    )
    allocations = (
        db.query(Allocation)
        .options(joinedload(Allocation.resident), joinedload(Allocation.bed).joinedload(Bed.room).joinedload(Room.floor))
        .filter(Allocation.status.in_(["Checked In", "Reserved"]))
        .all()
    )
    hiring_plans = db.query(HiringPlan).order_by(HiringPlan.target_month.asc()).all()

    usable_beds_total = 0
    building_capacities: dict[int, int] = {}
    for b in buildings:
        cap = sum(
            1
            for f in b.floors
            for r in f.rooms
            for bed in r.beds
            if r.status != "Under Maintenance" and bed.status != "Under Maintenance"
        )
        building_capacities[b.id] = cap
        usable_beds_total += cap

    months_forecast: list[dict[str, Any]] = []
    cumulative_hires_total = 0
    cumulative_hires_by_bld: dict[int, int] = {b.id: 0 for b in buildings}

    for offset in range(0, 4):
        m_str, m_start, m_end = _month_offset(today, offset)
        mid_date = m_start.replace(day=min(15, m_end.day))

        # Active allocations during that month
        committed_total = 0
        committed_by_bld: dict[int, int] = {b.id: 0 for b in buildings}
        departing_this_month = 0

        for a in allocations:
            eff_end = a.end_date or a.resident.contract_end
            if a.start_date <= m_end and (eff_end is None or eff_end >= mid_date):
                committed_total += 1
                bld_id = a.bed.room.floor.building_id
                committed_by_bld[bld_id] = committed_by_bld.get(bld_id, 0) + 1
            if eff_end is not None and m_start <= eff_end <= m_end:
                departing_this_month += 1

        # New hiring intake scheduled for this month
        month_hires = [hp for hp in hiring_plans if hp.target_month == m_str]
        new_hires_count = sum(hp.headcount for hp in month_hires)
        if offset > 0:
            cumulative_hires_total += new_hires_count
            for hp in month_hires:
                if hp.preferred_building_id and hp.preferred_building_id in cumulative_hires_by_bld:
                    cumulative_hires_by_bld[hp.preferred_building_id] += hp.headcount
                elif buildings:
                    # Spread unassigned hiring plans proportionally or to Mixed building
                    mixed = next((b for b in buildings if b.gender_policy == "Mixed"), buildings[0])
                    cumulative_hires_by_bld[mixed.id] += hp.headcount

        projected_occupied = committed_total + cumulative_hires_total
        projected_pct = round((projected_occupied / usable_beds_total) * 100, 1) if usable_beds_total else 0.0
        available_beds = usable_beds_total - projected_occupied

        bld_breakdown = []
        for b in buildings:
            cap = building_capacities[b.id]
            proj_b = committed_by_bld.get(b.id, 0) + cumulative_hires_by_bld.get(b.id, 0)
            bld_breakdown.append({
                "building_code": b.code,
                "building_name": b.name,
                "usable_beds": cap,
                "projected_occupied": proj_b,
                "projected_occupancy_pct": round((proj_b / cap) * 100, 1) if cap else 0.0,
            })

        months_forecast.append({
            "month": m_str,
            "is_baseline": offset == 0,
            "usable_beds": usable_beds_total,
            "committed_residents": committed_total,
            "scheduled_checkouts": departing_this_month,
            "planned_new_hires": new_hires_count if offset > 0 else 0,
            "cumulative_hiring_demand": cumulative_hires_total,
            "projected_occupied": projected_occupied,
            "projected_vacant": available_beds,
            "projected_occupancy_pct": projected_pct,
            "shortage_risk": available_beds < 0,
            "by_building": bld_breakdown,
        })

    # Narrative summary (Gemini optional + deterministic fallback)
    peak = max(months_forecast[1:], key=lambda m: m["projected_occupancy_pct"], default=months_forecast[0])
    fallback_note = (
        f"Peak projected occupancy is {peak['projected_occupancy_pct']}% in {peak['month']} "
        f"({peak['projected_occupied']}/{peak['usable_beds']} usable beds). "
        + (
            f"Capacity alert: projected deficit of {abs(peak['projected_vacant'])} bed(s)."
            if peak["shortage_risk"]
            else f"{peak['projected_vacant']} bed(s) remain available at peak."
        )
    )
    gemini_summary = _call_gemini_text(
        "Summarize this 3-month staff accommodation occupancy forecast in 2 concise sentences highlighting risks or surpluses: "
        + json.dumps([{k: m[k] for k in ("month", "usable_beds", "committed_residents", "scheduled_checkouts", "planned_new_hires", "projected_occupancy_pct")} for m in months_forecast])
    )

    return {
        "engine_used": "forecast+gemini" if gemini_summary else "deterministic-contract-forecast",
        "summary": gemini_summary or fallback_note,
        "months": months_forecast,
    }
