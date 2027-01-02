"""CPU, dynamic memory and chassis readings from the FastIron 08.0.95 CLI."""

import re

COMMANDS = ("show cpu", "show memory", "show chassis")


def _readings(text, heading, row):
    """One reading per core or stack unit, or one without a heading. Don't aggregate partial or repeated reports."""
    name, found = None, {}
    for line in text.splitlines():
        line = line.strip()
        if m := re.fullmatch(heading, line, re.I):
            name = m[1]
            if name in found or None in found:
                return ()
            found[name] = None
        elif m := re.match(row, line, re.I):
            if found.get(name) is not None:
                return ()
            found[name] = m.groups()
    return () if None in found.values() else found.values()


def _memory(text):
    """Sum dynamic memory across the stack. Total DRAM isn't necessarily the size of the dynamic pool."""
    total = used = 0
    for size, free in _readings(text, r"Stack unit (\d+):",
                                r"Dynamic memory:\s+(\d{1,12}) bytes total,\s+(\d{1,12}) bytes free(?:,|$)"):
        size, free = int(size), int(free)
        if not size or free > size:
            return {}
        total += size
        used += size - free
    return {"mem_total": total, "mem_used": used} if total else {}


def _chassis(text):
    """Hottest current sensor. A warning level belongs to its component or the preceding set of slots, not the stack."""
    env, hottest, local = {}, None, None
    for line in text.splitlines():
        line = line.strip()
        if re.match(r"The stack unit |.* Temperature Readings:", line, re.I):
            local = None
        elif re.match(r"Fan +\d+ +(ok|failed|fanless mode)\b", line, re.I):
            env["has_fan"] = True  # speed steps, not a percentage
        elif m := re.match(r"(Slot +\d+ +)?Current temperature *: *(.*)", line, re.I):
            if not m[1]:
                local = None
            for sensor in m[2].split(","):
                value = re.fullmatch(r"(-?\d{1,3}(?:\.\d+)?) +deg-C(?: +\(Sensor +\d+\))?", sensor.strip(), re.I)
                if value and -40 <= (temp := float(value[1])) <= 150:
                    local = temp if local is None else max(local, temp)
                    hottest = temp if hottest is None else max(hottest, temp)
        elif m := re.fullmatch(r"Warning level\.* *: *(\d{1,3}(?:\.\d+)?) +deg-C", line, re.I):
            if local is not None and 0 < (warning := float(m[1])) <= 150:
                env["overheating"] = env.get("overheating", False) or local >= warning
            local = None
    if hottest is not None:
        env.update(has_temperature=True, general_temperature=round(hottest))
    return env


def health(answers):
    """(system, environment) for the inform, omitting readings the switch didn't give us."""
    system = _memory(answers.get("show memory", ""))
    cores = _readings(answers.get("show cpu", ""), r"cpu(\d+):", r"5\s+sec avg:\s+(\d{1,3}) percent busy$")
    busy = [int(n) for n, in cores]
    if busy and max(busy) <= 100:
        system["cpu"] = f"{sum(busy) / len(busy):g}"
    return system, _chassis(answers.get("show chassis", ""))
