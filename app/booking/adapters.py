import requests, re
from dateutil import parser as dtparse
def parse_ics(text: str):
    events = []; blocks = re.split(r'\nBEGIN:VEVENT\n', text, flags=re.IGNORECASE)
    for blk in blocks[1:]:
        ev = {}; blk = blk.split('\nEND:VEVENT', 1)[0]
        for line in blk.splitlines():
            if line.startswith("UID:"): ev["uid"] = line[4:].strip()
            elif line.startswith("DTSTART"): ev["dtstart"] = dtparse.parse(line.split(":",1)[1].strip()).date()
            elif line.startswith("DTEND"): ev["dtend"] = dtparse.parse(line.split(":",1)[1].strip()).date()
            elif line.startswith("SUMMARY:"): ev["summary"] = line[8:].strip()
            elif line.startswith("DESCRIPTION:"): ev["description"] = line[12:].strip()
        if "uid" in ev and "dtstart" in ev and "dtend" in ev: events.append(ev)
    return events
def fetch_ics(url: str): r = requests.get(url, timeout=20); r.raise_for_status(); return parse_ics(r.text)
def ics_to_records(url: str, apartment_name: str):
    recs = []
    for ev in fetch_ics(url):
        ci = ev["dtstart"]; co = ev["dtend"]; days = max(1, (co - ci).days)
        recs.append({"source":"booking_ics","external_uid":ev["uid"],"apartment":apartment_name,"days":days,"amount_uah":0.0,"checkin":ci,"checkout":co,"guest_name":ev.get("summary"),"status":"confirmed","note":"ICS import"})
    return recs
