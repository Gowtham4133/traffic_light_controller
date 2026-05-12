"""
Controls:
    SPACE    → Toggle adaptive timing ON/OFF
    1-4      → Manually add vehicles to lanes N/S/E/W
    P        → Trigger pedestrian crossing request
    R        → Reset simulation
    Q/ESC    → Quit
"""

import cv2
import numpy as np
import time
import random

WIN = "🚦 Smart Traffic Light Controller | ECE Project"
W, H = 1100, 700

# ─── Colours ──────────────────────────────────────────────────────────────
RED     = (50,  50, 220)
YELLOW  = (0,  200, 220)
GREEN   = (50, 200,  50)
OFF_R   = (30,  20,  80)
OFF_Y   = (30,  70,  80)
OFF_G   = (20,  60,  20)
C_BG    = (20,  22,  30)
C_ROAD  = (55,  58,  65)
C_LANE  = (200,200, 200)
C_WHITE = (255,255,255)
C_GRAY  = (130,130,150)
C_PANEL = (28,  30,  42)
C_ACNT  = (0,  210, 255)
C_DARK  = (18,  20,  28)

# ─── FSM States ───────────────────────────────────────────────────────────
ST_NS_GREEN  = 0
ST_NS_YELLOW = 1
ST_EW_GREEN  = 2
ST_EW_YELLOW = 3
ST_ALL_RED   = 4
ST_PED       = 5

STATE_NAMES = ["N-S GREEN", "N-S YELLOW", "E-W GREEN", "E-W YELLOW",
               "ALL RED", "PEDESTRIAN"]

BASE_TIMES = {
    ST_NS_GREEN:  8,
    ST_NS_YELLOW: 3,
    ST_EW_GREEN:  8,
    ST_EW_YELLOW: 3,
    ST_ALL_RED:   2,
    ST_PED:       6,
}

CX, CY = 420, 330   # intersection center

class TrafficLight:
    def __init__(self, x, y, direction):
        self.x, self.y = x, y
        self.direction  = direction   # 'NS' or 'EW'
        self.state      = "red"       # red/yellow/green

    def draw(self, img):
        bw, bh = 36, 90
        x, y   = self.x - bw//2, self.y - bh//2
        cv2.rectangle(img, (x, y), (x+bw, y+bh), (30, 30, 40), -1)
        cv2.rectangle(img, (x, y), (x+bw, y+bh), C_GRAY, 1)

        def bulb(cx, cy, col_on, col_off, active):
            c = col_on if active else col_off
            cv2.circle(img, (cx, cy), 12, c, -1)
            if active:
                ov = img.copy()
                cv2.circle(ov, (cx, cy), 20, c, -1)
                cv2.addWeighted(ov, 0.25, img, 0.75, 0, img)

        bx = x + bw//2
        bulb(bx, y + 16, RED,    OFF_R, self.state == "red")
        bulb(bx, y + 46, YELLOW, OFF_Y, self.state == "yellow")
        bulb(bx, y + 76, GREEN,  OFF_G, self.state == "green")

        # Label
        cv2.putText(img, self.direction, (x - 2, y + bh + 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, C_GRAY, 1)


def draw_road(img):
    road_w = 80
    # Vertical road (N-S)
    cv2.rectangle(img, (CX - road_w, 0), (CX + road_w, H), C_ROAD, -1)
    # Horizontal road (E-W)
    cv2.rectangle(img, (0, CY - road_w), (W - 280, CY + road_w), C_ROAD, -1)

    # Lane markings
    dash = 30
    for y in range(0, H, dash * 2):
        cv2.rectangle(img, (CX - 3, y), (CX + 3, y + dash), C_LANE, -1)
    for x in range(0, W - 280, dash * 2):
        cv2.rectangle(img, (x, CY - 3), (x + dash, CY + 3), C_LANE, -1)

    # Zebra crossing
    for i in range(6):
        cx_z = CX - road_w + i * (road_w * 2 // 6)
        cv2.rectangle(img, (cx_z, CY + road_w + 2),
                      (cx_z + road_w * 2 // 7, CY + road_w + 22),
                      C_WHITE, -1)
        cv2.rectangle(img, (cx_z, CY - road_w - 22),
                      (cx_z + road_w * 2 // 7, CY - road_w - 2),
                      C_WHITE, -1)

    # Intersection box
    cv2.rectangle(img, (CX - road_w, CY - road_w),
                  (CX + road_w, CY + road_w), (65, 68, 75), -1)


def draw_vehicles(img, counts):
    """Draw car icons per lane proportional to count."""
    positions = {
        "N": [(CX - 50 + (i%2)*30, CY - 100 - (i//2)*30) for i in range(min(counts["N"], 8))],
        "S": [(CX - 50 + (i%2)*30, CY + 100 + (i//2)*30) for i in range(min(counts["S"], 8))],
        "E": [(CX + 100 + (i//2)*30, CY - 25 + (i%2)*30) for i in range(min(counts["E"], 8))],
        "W": [(CX - 100 - (i//2)*30, CY - 25 + (i%2)*30) for i in range(min(counts["W"], 8))],
    }
    for lane, pts in positions.items():
        for (x, y) in pts:
            cv2.rectangle(img, (x, y), (x + 22, y + 12), (80, 130, 200), -1)
            cv2.rectangle(img, (x, y), (x + 22, y + 12), C_WHITE, 1)
            # Windshield
            cv2.rectangle(img, (x+4, y+2), (x+18, y+6), (180, 220, 255), -1)


def draw_panel(img, state, timer, adaptive, log, ped_req, counts):
    px = W - 275
    cv2.rectangle(img, (px, 0), (W, H), C_PANEL, -1)
    cv2.line(img, (px, 0), (px, H), C_ACNT, 2)

    # Title
    cv2.putText(img, "TRAFFIC CONTROLLER", (px+10, 30),
                cv2.FONT_HERSHEY_DUPLEX, 0.65, C_ACNT, 1, cv2.LINE_AA)
    cv2.putText(img, "FSM Simulator | ECE Project", (px+10, 50),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, C_GRAY, 1)

    cv2.line(img, (px+10, 58), (W-10, 58), (50,55,70), 1)

    # State
    state_col = GREEN if "GREEN" in STATE_NAMES[state] else \
                YELLOW if "YELLOW" in STATE_NAMES[state] else RED
    cv2.putText(img, "CURRENT STATE", (px+10, 80),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, C_GRAY, 1)
    cv2.putText(img, STATE_NAMES[state], (px+10, 105),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, state_col, 2, cv2.LINE_AA)

    # Countdown
    cv2.putText(img, "Countdown", (px+10, 130),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, C_GRAY, 1)
    cv2.putText(img, f"{max(0,int(timer))} s", (px+10, 158),
                cv2.FONT_HERSHEY_DUPLEX, 1.4, C_WHITE, 2, cv2.LINE_AA)

    cv2.line(img, (px+10, 168), (W-10, 168), (50,55,70), 1)

    # Vehicle counts
    cv2.putText(img, "VEHICLE DENSITY", (px+10, 188),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, C_ACNT, 1)
    for i, (lane, label) in enumerate([("N","North"),("S","South"),("E","East"),("W","West")]):
        y = 208 + i * 22
        cv2.putText(img, f"{label}:", (px+10, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, C_GRAY, 1)
        bar_w = min(counts[lane], 12) * 13
        cv2.rectangle(img, (px+75, y-10), (px+75+bar_w, y+2),
                      (0, 180, 100), -1)
        cv2.putText(img, str(counts[lane]), (px+75+bar_w+4, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.38, C_WHITE, 1)

    cv2.line(img, (px+10, 300), (W-10, 300), (50,55,70), 1)

    # Adaptive mode
    adp_col = GREEN if adaptive else C_GRAY
    cv2.circle(img, (px+18, 315), 6, adp_col, -1)
    cv2.putText(img, "Adaptive Timing: " + ("ON" if adaptive else "OFF"),
                (px+30, 320), cv2.FONT_HERSHEY_SIMPLEX, 0.43, adp_col, 1)

    ped_col = (0, 180, 255) if ped_req else C_GRAY
    cv2.circle(img, (px+18, 338), 6, ped_col, -1)
    cv2.putText(img, "Pedestrian: " + ("REQUESTED" if ped_req else "CLEAR"),
                (px+30, 343), cv2.FONT_HERSHEY_SIMPLEX, 0.43, ped_col, 1)

    cv2.line(img, (px+10, 355), (W-10, 355), (50,55,70), 1)

    # Event log
    cv2.putText(img, "EVENT LOG", (px+10, 373),
                cv2.FONT_HERSHEY_SIMPLEX, 0.44, C_ACNT, 1)
    for i, entry in enumerate(log[-8:]):
        cv2.putText(img, entry, (px+10, 392 + i*20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.34, C_GRAY, 1)

    # Controls
    cv2.line(img, (px+10, H-105), (W-10, H-105), (50,55,70), 1)
    ctrl = ["SPACE: Adaptive ON/OFF", "1-4: Add vehicles N/S/E/W",
            "P: Pedestrian request", "R: Reset | Q: Quit"]
    for i, c in enumerate(ctrl):
        cv2.putText(img, c, (px+10, H-90+i*20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, C_GRAY, 1)


def main():
    state     = ST_NS_GREEN
    state_dur = BASE_TIMES[state]
    t_start   = time.time()
    adaptive  = True
    ped_req   = False
    log       = ["[INIT] System started", "[INFO] N-S phase active"]

    counts = {"N": random.randint(2,6), "S": random.randint(2,6),
              "E": random.randint(2,6), "W": random.randint(2,6)}

    # Traffic lights (x, y, label)
    lights = {
        "NS_N": TrafficLight(CX - 50, CY - 130, "NS"),
        "NS_S": TrafficLight(CX + 50, CY + 130, "NS"),
        "EW_E": TrafficLight(CX + 130, CY - 50, "EW"),
        "EW_W": TrafficLight(CX - 130, CY + 50, "EW"),
    }

    def apply_state(st):
        ns_sig = {ST_NS_GREEN:"green", ST_NS_YELLOW:"yellow",
                  ST_ALL_RED:"red", ST_PED:"red"}.get(st, "red")
        ew_sig = {ST_EW_GREEN:"green", ST_EW_YELLOW:"yellow",
                  ST_ALL_RED:"red", ST_PED:"red"}.get(st, "red")
        lights["NS_N"].state = lights["NS_S"].state = ns_sig
        lights["EW_E"].state = lights["EW_W"].state = ew_sig

    apply_state(state)

    # Spawn vehicles periodically
    spawn_timer = time.time()

    while True:
        canvas = np.zeros((H, W, 3), dtype=np.uint8)
        canvas[:] = C_BG

        draw_road(canvas)
        draw_vehicles(canvas, counts)

        for lt in lights.values():
            lt.draw(canvas)

        # FSM timer
        elapsed   = time.time() - t_start
        remaining = state_dur - elapsed

        if remaining <= 0:
            # Transition
            next_state_map = {
                ST_NS_GREEN:  ST_NS_YELLOW,
                ST_NS_YELLOW: ST_ALL_RED,
                ST_ALL_RED:   ST_EW_GREEN if not ped_req else ST_PED,
                ST_EW_GREEN:  ST_EW_YELLOW,
                ST_EW_YELLOW: ST_ALL_RED,
                ST_PED:       ST_NS_GREEN,
            }
            # After EW_YELLOW all-red, check ped
            if state == ST_NS_YELLOW:
                next_st = ST_ALL_RED
            elif state == ST_ALL_RED and ped_req:
                next_st = ST_PED
                ped_req = False
            else:
                next_st = next_state_map[state]

            state = next_st
            # Adaptive timing
            if adaptive:
                if state == ST_NS_GREEN:
                    bonus = min((counts["N"] + counts["S"]) * 0.4, 8)
                elif state == ST_EW_GREEN:
                    bonus = min((counts["E"] + counts["W"]) * 0.4, 8)
                else:
                    bonus = 0
                state_dur = BASE_TIMES[state] + bonus
            else:
                state_dur = BASE_TIMES[state]

            t_start = time.time()
            apply_state(state)
            ts = time.strftime("%H:%M:%S")
            log.append(f"[{ts}] → {STATE_NAMES[state]} ({state_dur:.0f}s)")

            # Clear vehicles on green direction
            if state == ST_NS_GREEN:
                counts["N"] = max(0, counts["N"] - random.randint(1,3))
                counts["S"] = max(0, counts["S"] - random.randint(1,3))
            elif state == ST_EW_GREEN:
                counts["E"] = max(0, counts["E"] - random.randint(1,3))
                counts["W"] = max(0, counts["W"] - random.randint(1,3))

        # Spawn vehicles randomly
        if time.time() - spawn_timer > 2:
            lane = random.choice(["N","S","E","W"])
            counts[lane] = min(counts[lane] + random.randint(0,2), 12)
            spawn_timer = time.time()

        draw_panel(canvas, state, remaining, adaptive, log, ped_req, counts)

        cv2.putText(canvas, "SMART TRAFFIC CONTROLLER — ECE PROJECT 3",
                    (20, H-10), cv2.FONT_HERSHEY_SIMPLEX, 0.38, C_GRAY, 1)

        cv2.imshow(WIN, canvas)
        key = cv2.waitKey(50) & 0xFF

        if key in (ord('q'), 27):    break
        elif key == ord(' '):
            adaptive = not adaptive
            log.append(f"[INFO] Adaptive: {'ON' if adaptive else 'OFF'}")
        elif key == ord('p'):
            ped_req = True
            log.append("[REQ] Pedestrian crossing requested")
        elif key == ord('r'):
            counts = {k: random.randint(2,6) for k in counts}
            state = ST_NS_GREEN; t_start = time.time()
            state_dur = BASE_TIMES[state]; apply_state(state)
            log = ["[RESET] System restarted"]
        elif key == ord('1'):  counts["N"] = min(counts["N"] + 2, 12)
        elif key == ord('2'):  counts["S"] = min(counts["S"] + 2, 12)
        elif key == ord('3'):  counts["E"] = min(counts["E"] + 2, 12)
        elif key == ord('4'):  counts["W"] = min(counts["W"] + 2, 12)

    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
