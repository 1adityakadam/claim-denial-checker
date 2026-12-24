"""Fills the blank CMS-1500 form (page 1 + instructions page) once per sample claim.

Usage:  python make_claim_pdfs.py /path/to/cms-1500-P.pdf [out_dir]
Needs:  pip install pymupdf
Each PDF carries the claim as an attached claim.json, so an app can read it back exactly.
All patient, address and clinic details are made up.
"""
import json, os, sys
import pymupdf

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/Downloads/cms-1500-P.pdf")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "claim_pdfs")
CLAIMS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data", "claims.json")))

K = 72 / 110                      # coordinates below are pixels of the form rendered at 110 dpi
INK = (0.05, 0.12, 0.45)          # filled-in text colour


def fill(page, claim):
    def T(x, y, text, size=8.5, color=INK, font="cour"):
        page.insert_text((x * K, (y + 3) * K), str(text), fontsize=size, fontname=font, color=color)

    def X(x, y):                  # tick a check box
        T(x - 3, y + 3, "X", 11, font="cobo")

    year, mon, day = claim["date_of_service"].split("-")
    yy = int(year) - claim["patient_age"]
    dob = ("01", "01", str(yy)[2:])
    name = "SAMPLE, PATIENT " + claim["patient_ref"].split("-")[-1]
    street, city, state, zipc = "100 EXAMPLE STREET", "SAMPLETOWN", "XX", "00000"
    dos = (mon, day, year[2:])

    T(420, 62, "CLAIM ID: " + claim["claim_id"], 12, (0.7, 0.05, 0.05), "hebo")
    X(463, 167)                                                     # group health plan
    T(585, 170, "SYN-" + claim["patient_ref"])                      # 1a insured id
    T(42, 204, name); T(372, 206, dob[0]); T(404, 206, dob[1]); T(434, 206, dob[2])
    T(42, 240, street); T(42, 277, city); T(322, 277, state); T(42, 313, zipc)
    X(394, 241)                                                     # relationship: self
    T(585, 204, name); T(585, 240, street); T(585, 277, city); T(850, 277, state); T(585, 313, zipc)
    T(585, 352, "GRP-SAMPLE")
    T(585, 392, dob[0]); T(622, 392, dob[1]); T(652, 392, dob[2])   # 11a insured dob
    T(585, 458, "SAMPLE HEALTH PLAN")                               # 11c
    X(483, 387); X(483, 423); X(483, 459)                           # 10a-c: no
    X(658, 497)                                                     # 11d: no
    T(100, 572, "SIGNATURE ON FILE"); T(445, 572, "/".join(dos))
    T(642, 572, "SIGNATURE ON FILE")
    if claim.get("notes"):                                          # 19 reserved for local use
        T(42, 677, claim["notes"][:95], 8)

    dx = []                                                         # 21 diagnoses, max 4
    for l in claim["lines"]:
        for d in l.get("diagnosis_codes", []):
            if d not in dx:
                dx.append(d)
    pos = [(72, 721), (72, 752), (372, 721), (372, 752)]            # 1, 2, 3, 4 -> (1,3 top; 2,4 bottom)
    order = [pos[0], pos[2], pos[1], pos[3]]
    for i, d in enumerate(dx[:4]):
        T(*order[i], d, 9)
    if claim.get("prior_auth_number"):
        T(582, 750, claim["prior_auth_number"])                     # 23

    for n, l in enumerate(claim["lines"][:6]):                      # 24 service lines
        y = 826 + 36 * n
        T(44, y, dos[0]); T(78, y, dos[1]); T(118, y, dos[2])
        T(150, y, dos[0]); T(184, y, dos[1]); T(217, y, dos[2])
        T(250, y, "11")
        T(305, y, l["procedure_code"], 8.5)
        ptr = "".join("ABCD"[dx.index(d)] for d in l.get("diagnosis_codes", []) if d in dx[:4])
        T(522, y, ptr or "A")
    T(283, 1046, claim["patient_ref"])                              # 26 account no
    X(448, 1047)                                                    # 27 accept assignment: yes
    T(82, 1138, "SIGNATURE ON FILE", 7)
    T(285, 1096, "SAMPLE CLINIC"); T(285, 1110, "100 EXAMPLE ROAD")
    T(580, 1096, "SAMPLE CLINIC"); T(580, 1110, "100 EXAMPLE ROAD, SAMPLETOWN XX 00000")
    T(40, 1196, "SYNTHETIC SAMPLE - NOT REAL PATIENT DATA", 8, (0.5, 0.5, 0.5), "helv")


os.makedirs(OUT, exist_ok=True)
for c in CLAIMS:
    doc = pymupdf.open(SRC)
    fill(doc[0], c)
    doc.embfile_add("claim.json", json.dumps(c, indent=2).encode(), desc="claim data")
    doc.set_metadata({"title": f"CMS-1500 {c['claim_id']} (synthetic)", "subject": c["claim_id"]})
    path = os.path.join(OUT, c["claim_id"] + ".pdf")
    doc.save(path, deflate=True)
    print("wrote", path)
